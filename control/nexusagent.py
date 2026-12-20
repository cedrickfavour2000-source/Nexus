#!/usr/bin/env python3
"""nexusagent: one persistent Obscura MCP session for agents, with Shield.

Why: separate `minis-mcp-cli call ...` runs each start a fresh browser, so page
state and snapshot refs vanish between calls. This keeps ONE `obscura mcp
--http` process alive (loopback, bearer token) and sends every call to it, so
multi-step flows (navigate -> snapshot -> click ref -> fill) keep their state.

Shield (see engine/docs/SHIELD.md): after page-changing tools it checks for a
visible CAPTCHA / verification interstitial. If one is found it does NOT try to
solve it. It pauses, saves a screenshot, and returns
{"status": "human_needed", ...}. A human completes the challenge (e.g. through
the dashboard/CDP view or in a real browser with the same profile), then
`nexusagent resume` re-checks and only resumes when the site itself no longer
shows the challenge.

Usage:
  nexusagent start [--port 3000] [--stealth] [--identity NAME] [--slim] [--obscura PATH]
  nexusagent call <tool> ['{"json":"args"}']     e.g. call browser_navigate '{"url":"https://example.com"}'
  nexusagent resume [--reload]
  nexusagent tools | status | shield | stop
Python 3.8+ stdlib only. State: $NEXUS_HOME (default ~/.nexus)/agent/.
"""
import base64, http.client, json, os, secrets, shutil, signal, subprocess, sys, time

HOME = os.path.join(os.environ.get("NEXUS_HOME", os.path.expanduser("~/.nexus")), "agent")
STATE = os.path.join(HOME, "session.json")
SHOTS = os.path.join(HOME, "shield")
PAGE_CHANGING = {
    "browser_navigate", "browser_click", "browser_fill", "browser_type", "browser_press_key",
    "browser_select_option", "browser_back", "browser_forward", "browser_reload",
    "browser_fill_form", "browser_tab_new", "browser_tab_switch",
}

# Tools still allowed while Shield is paused (observe or reload, never act).
PAUSE_ALLOWED = {"browser_snapshot", "browser_screenshot", "browser_markdown", "browser_tab_list",
                 "browser_reload", "browser_wait_for", "browser_wait_for_text"}

# Read-only DOM probe. Reports what is visible; never interacts with the widget.
DETECT_JS = r"""(() => {
  const out = {url: location.href, title: document.title || "", signals: []};
  const add = (provider, how) => out.signals.push({provider, how});
  const frames = Array.from(document.querySelectorAll('iframe')).map(f => f.src || '');
  const fr = [
    [/challenges\.cloudflare\.com/i, 'cloudflare_turnstile'],
    [/hcaptcha\.com/i, 'hcaptcha'],
    [/(google\.com|recaptcha\.net)\/recaptcha/i, 'recaptcha'],
    [/(arkoselabs|funcaptcha)\.com/i, 'arkose'],
    [/captcha-delivery\.com/i, 'datadome'],
    [/(perimeterx|px-cloud|px-captcha)/i, 'perimeterx'],
  ];
  for (const s of frames) for (const [re, p] of fr) if (re.test(s)) add(p, 'iframe');
  const sel = [
    ['.cf-turnstile,#cf-challenge-running,#challenge-form,#challenge-stage', 'cloudflare'],
    ['.g-recaptcha,#recaptcha', 'recaptcha'],
    ['.h-captcha', 'hcaptcha'],
    ['#px-captcha', 'perimeterx'],
  ];
  for (const [q, p] of sel) { try { if (document.querySelector(q)) add(p, 'element'); } catch (e) {} }
  const t = out.title.toLowerCase();
  if (/just a moment|attention required|verify you are human|security check|are you a robot/.test(t)) add('interstitial', 'title');
  const body = ((document.body && document.body.innerText) || '').slice(0, 4000).toLowerCase();
  if (/verify you are human|i'm not a robot|checking your browser|complete the security check|press (&|and) hold/.test(body)) add('interstitial', 'text');
  // Observation for nexus-challenge-engine (detect_all): which registry selectors
  // match, which scripts/resources loaded, and frame URLs. Read-only.
  const needles = __NEEDLES__;
  out.selectors = needles.filter(q => { try { return !!document.querySelector(q); } catch (e) { return false; } });
  const res = new Set(Array.from(document.scripts).map(x => x.src).filter(Boolean));
  try { for (const e of performance.getEntriesByType('resource')) res.add(e.name); } catch (e) {}
  out.resource_urls = Array.from(res).slice(0, 500);
  out.frames = frames.filter(Boolean).slice(0, 100).map(url => ({url}));
  out.origin = location.origin;
  return JSON.stringify(out);
})()"""

# Fallback selector needles if the nexus-challenge binary is absent (mirrors
# crates/nexus-challenge-engine/src/registry.rs; the binary's list wins).
DEFAULT_NEEDLES = [".g-recaptcha", "#recaptcha", ".rc-imageselect", ".rc-audiochallenge",
                   ".grecaptcha-badge", ".cf-turnstile", "#challenge-running", "#challenge-stage",
                   ".h-captcha", "#hcaptcha", ".arkose", "#arkose-container", ".geetest_holder",
                   ".geetest_slider", "#aws-waf-captcha", ".captcha-text", "input[name='captcha']"]


def challenge_bin():
    """Locate nexus-challenge: $NEXUS_CHALLENGE_BIN, next to obscura, or PATH."""
    cand = [os.environ.get("NEXUS_CHALLENGE_BIN")]
    ob = _load().get("obscura") if os.path.exists(STATE) else None
    if ob:
        cand.append(os.path.join(os.path.dirname(os.path.abspath(ob)), "nexus-challenge"))
    cand.append(shutil.which("nexus-challenge"))
    for c in cand:
        if c and os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return None


def engine_needles(binary):
    if binary:
        try:
            r = subprocess.run([binary, "selectors"], capture_output=True, text=True, timeout=10)
            if r.returncode == 0:
                return json.loads(r.stdout)
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    return DEFAULT_NEEDLES


def engine_detect(binary, probe, session_id="nexusagent", page_id="active"):
    """Run detect_all() via the Rust engine. Returns list of detections, or None if unavailable."""
    if not binary:
        return None
    snap = {"session_id": session_id, "page_id": page_id,
            "origin": probe.get("origin") or "", "url": probe.get("url") or "",
            "title": probe.get("title"), "frames": probe.get("frames") or [],
            "selectors": probe.get("selectors") or [], "resource_urls": probe.get("resource_urls") or [],
            "signals": {"challenge_detected": "true" if probe.get("signals") else "false"}}
    try:
        r = subprocess.run([binary, "detect"], input=json.dumps(snap), capture_output=True,
                           text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode not in (0, 3):
        return None
    try:
        return json.loads(r.stdout).get("detections") or []
    except ValueError:
        return None


def _load():
    try:
        with open(STATE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _save(st):
    os.makedirs(HOME, mode=0o700, exist_ok=True)
    tmp = STATE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(st, f, indent=2)
    os.chmod(tmp, 0o600)
    os.replace(tmp, STATE)


def _alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


class Session:
    def __init__(self, st):
        self.st = st
        self._id = 0

    def rpc(self, method, params=None, timeout=120):
        self._id += 1
        body = json.dumps({"jsonrpc": "2.0", "id": self._id, "method": method, "params": params or {}})
        c = http.client.HTTPConnection("127.0.0.1", self.st["port"], timeout=timeout)
        try:
            c.request("POST", "/mcp", body, {"Content-Type": "application/json",
                                              "Authorization": "Bearer " + self.st["token"]})
            r = c.getresponse()
            data = r.read()
        finally:
            c.close()
        if r.status != 200:
            raise RuntimeError("MCP HTTP %s: %s" % (r.status, data[:300].decode("utf8", "replace")))
        msg = json.loads(data)
        if "error" in msg:
            raise RuntimeError("MCP error: %s" % msg["error"])
        return msg.get("result", {})

    def tool(self, name, args=None, timeout=120):
        res = self.rpc("tools/call", {"name": name, "arguments": args or {}}, timeout)
        return res


def classify(probe):
    """probe: dict from DETECT_JS. Returns (detected, provider_label)."""
    sig = probe.get("signals") or []
    if not sig:
        return False, None
    strong = [s["provider"] for s in sig if s.get("how") in ("iframe", "element")]
    label = strong[0] if strong else sig[0]["provider"]
    return True, label


def _text(res):
    for c in res.get("content", []):
        if c.get("type") == "text":
            return c.get("text", "")
    return ""


def shield_check(sess, save_shot=True):
    binary = challenge_bin()
    js = DETECT_JS.replace("__NEEDLES__", json.dumps(engine_needles(binary)))
    res = sess.tool("browser_evaluate", {"expression": js}, timeout=60)
    if res.get("isError"):
        return {"status": "unknown", "error": _text(res)}
    try:
        probe = json.loads(_text(res))
    except ValueError:
        return {"status": "unknown", "error": "unparseable probe result"}
    found, provider = classify(probe)
    detections = engine_detect(binary, probe)
    if detections:
        best = max(detections, key=lambda d: d.get("confidence", 0))
        if best.get("provider") != "generic" or not found:
            provider = "%s:%s" % (best.get("provider"), best.get("kind"))
        found = True
    if not found:
        return {"status": "ok", "url": probe.get("url"), "engine": bool(binary)}
    out = {"status": "human_needed", "state": "awaiting_human", "provider": provider,
           "url": probe.get("url"), "title": probe.get("title"),
           "signals": probe.get("signals"), "detections": detections or [],
           "engine": "nexus-challenge" if binary else "js-heuristic",
           "next": "A person must complete this check on the site. Then run: nexusagent resume"}
    if save_shot:
        try:
            shot = sess.tool("browser_screenshot", {}, timeout=90)
            for c in shot.get("content", []):
                if c.get("type") == "image":
                    os.makedirs(SHOTS, mode=0o700, exist_ok=True)
                    p = os.path.join(SHOTS, "challenge-%d.png" % int(time.time()))
                    with open(p, "wb") as f:
                        f.write(base64.b64decode(c["data"]))
                    out["screenshot"] = p
        except Exception as e:  # screenshot is best-effort
            out["screenshot_error"] = str(e)
    return out


def _log_transition(st, to, reason):
    ev = st.setdefault("shield_events", [])
    ev.append({"from": st.get("shield_state", "normal"), "to": to, "reason": reason, "t": int(time.time())})
    del ev[:-50]
    st["shield_state"] = to


def cmd_start(argv):
    st = _load()
    if st and _alive(st.get("pid", -1)):
        print(json.dumps({"status": "already_running", "port": st["port"], "pid": st["pid"]}))
        return 0
    port, extra, obscura = 3000, [], os.environ.get("OBSCURA_BIN") or shutil.which("obscura") or "obscura"
    gl = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--port":
            port = int(argv[i + 1]); i += 1
        elif a == "--stealth":
            gl.append("--stealth")
        elif a == "--identity":
            gl += ["--identity", argv[i + 1]]; i += 1
        elif a == "--slim":
            extra.append("--slim")
        elif a == "--obscura":
            obscura = argv[i + 1]; i += 1
        else:
            print("unknown option " + a, file=sys.stderr); return 2
        i += 1
    token = secrets.token_hex(24)
    env = dict(os.environ, OBSCURA_MCP_TOKEN=token)
    os.makedirs(HOME, mode=0o700, exist_ok=True)
    log = open(os.path.join(HOME, "obscura-mcp.log"), "ab")
    cmd = [obscura] + gl + ["mcp", "--http", "--host", "127.0.0.1", "--port", str(port)] + extra
    p = subprocess.Popen(cmd, env=env, stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                         start_new_session=True)
    st = {"pid": p.pid, "port": port, "token": token, "cmd": cmd[:1] + gl + cmd[1 + len(gl):],
          "started": int(time.time()), "shield_state": "normal"}
    sess = Session(st)
    for _ in range(120):
        if p.poll() is not None:
            print(json.dumps({"status": "failed", "exit": p.returncode, "log": os.path.join(HOME, "obscura-mcp.log")}))
            return 1
        try:
            sess.rpc("initialize", {"protocolVersion": "2024-11-05", "capabilities": {},
                                    "clientInfo": {"name": "nexusagent", "version": "0.8"}}, timeout=5)
            break
        except Exception:
            time.sleep(0.5)
    else:
        p.terminate()
        print(json.dumps({"status": "failed", "error": "MCP server did not answer"}))
        return 1
    _save(st)
    print(json.dumps({"status": "started", "pid": p.pid, "port": port}))
    return 0


def _need():
    st = _load()
    if not st or not _alive(st.get("pid", -1)):
        print(json.dumps({"status": "not_running", "hint": "nexusagent start"}))
        sys.exit(1)
    return st


def cmd_call(argv):
    if not argv:
        print("usage: nexusagent call <tool> [json-args]", file=sys.stderr); return 2
    st = _need()
    if st.get("shield_state") == "awaiting_human" and argv[0] not in PAUSE_ALLOWED:
        print(json.dumps({"status": "human_needed", "state": "awaiting_human",
                          "note": "Paused by Shield. Finish the check, then run: nexusagent resume"}))
        return 3
    args = json.loads(argv[1]) if len(argv) > 1 else {}
    sess = Session(st)
    res = sess.tool(argv[0], args)
    out = {"result": res}
    if argv[0] in PAGE_CHANGING and not res.get("isError"):
        sh = shield_check(sess)
        if sh["status"] == "human_needed":
            _log_transition(st, "challenge_detected", sh.get("provider") or "unknown")
            _log_transition(st, "awaiting_human", "handoff")
            _save(st)
            out = dict(sh, result=res)
            print(json.dumps(out, indent=2)); return 3
    for c in res.get("content", []):
        if c.get("type") == "image":  # keep stdout small: write PNG to a file
            os.makedirs(HOME, exist_ok=True)
            p = os.path.join(HOME, "screenshot-%d.png" % int(time.time() * 1000))
            with open(p, "wb") as f:
                f.write(base64.b64decode(c.pop("data")))
            c["path"] = p
    print(json.dumps(out, indent=2))
    return 1 if res.get("isError") else 0


def cmd_shield(_):
    st = _need()
    print(json.dumps(dict(shield_check(Session(st)), shield_state=st.get("shield_state")), indent=2))
    return 0


def cmd_resume(argv):
    st = _need()
    if "--reload" in argv:
        Session(st).tool("browser_reload", {})
    sh = shield_check(Session(st), save_shot=False)
    if sh["status"] == "ok":
        if st.get("shield_state") not in (None, "normal"):
            _log_transition(st, "site_completion_verified", "challenge no longer present")
            _log_transition(st, "resumed", "agent may continue")
            _log_transition(st, "normal", "")
            _save(st)
        print(json.dumps({"status": "resumed", "url": sh.get("url")})); return 0
    print(json.dumps(dict(sh, note="Challenge still visible; not resuming."), indent=2)); return 3


def cmd_tools(_):
    st = _need()
    res = Session(st).rpc("tools/list")
    print("\n".join(t["name"] for t in res.get("tools", [])))
    return 0


def cmd_status(_):
    st = _load()
    up = bool(st and _alive(st.get("pid", -1)))
    print(json.dumps({"running": up, **({k: st[k] for k in ("pid", "port", "shield_state", "started") if k in st} if st else {})}, indent=2))
    return 0


def cmd_stop(_):
    st = _load()
    if st and _alive(st.get("pid", -1)):
        try:
            os.killpg(st["pid"], signal.SIGTERM)
        except OSError:
            os.kill(st["pid"], signal.SIGTERM)
    try:
        os.remove(STATE)
    except OSError:
        pass
    print(json.dumps({"status": "stopped"}))
    return 0


def main(argv):
    cmds = {"start": cmd_start, "call": cmd_call, "shield": cmd_shield, "resume": cmd_resume,
            "tools": cmd_tools, "status": cmd_status, "stop": cmd_stop}
    if not argv or argv[0] not in cmds:
        print(__doc__); return 2
    return cmds[argv[0]](argv[1:])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
