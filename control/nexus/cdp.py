"""Minimal stdlib CDP discovery client for a running profile.

Obscura's CDP server (crates/obscura-cdp/src/server.rs, discovery routing near
line 1226) answers only these HTTP discovery routes:
  /json, /json/list   -> targets
  /json/version       -> browser info
  /json/protocol      -> protocol description
It does NOT implement /json/new, /json/close or /json/activate. Target.create/
closeTarget exist over the WebSocket, but pages live inside one CDP connection
("each connection runs on its own OS thread with its own V8 isolates"), so a
tab opened by a short-lived control request would close with that request.
NEXUS therefore exposes read-only tab listing; open/close belong to the agent
that holds the CDP WebSocket (Puppeteer/Playwright connectOverCDP).
"""
import json, urllib.request


def _get(port, path, token, timeout=3):
    req = urllib.request.Request(f"http://127.0.0.1:{int(port)}{path}")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8") or "null")


def version(port, token):
    return _get(port, "/json/version", token)


def list_targets(port, token):
    data = _get(port, "/json/list", token)
    return [
        {k: t.get(k) for k in ("id", "type", "title", "url", "webSocketDebuggerUrl")}
        for t in (data or [])
    ]
