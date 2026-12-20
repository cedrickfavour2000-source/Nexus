"""Map NEXUS profile settings onto verified Obscura engine flags/env vars.

Every mapping below was checked against the pinned upstream source
(engine/upstream.lock, Obscura d72fb83335a206f74f59b50677bbd98b768c837a).
See docs/ENGINE-FLAGS.md for file/line citations. A setting with no verified
upstream flag or env var is reported as "configured" (stored only), never
"applied".
"""
import os, secrets

PINNED_REF = "d72fb83335a206f74f59b50677bbd98b768c837a"

# Default launch template for `obscura serve` (crates/obscura-cli/src/main.rs,
# Command::Serve). Placeholders are filled per profile by build_launch().
DEFAULT_ENGINE_ARGS = [
    "serve",
    "--host", "127.0.0.1",
    "--port", "{cdp_port}",
    "--storage-dir", "{storage_dir}",
    "--quiet",
]

DEFAULT_ENGINE = {
    "executable": "",          # or set NEXUS_ENGINE; e.g. /usr/local/bin/obscura
    "args": DEFAULT_ENGINE_ARGS,
    "environment": {},
    "pinned_ref": PINNED_REF,
}

CDP_PORT_BASE = 9300

# Settings that have a verified engine mapping, and how they are applied.
APPLIED = {
    "storage":      "--storage-dir (serve)",
    "cdp_port":     "--port (serve)",
    "timezone":     "env OBSCURA_TIMEZONE (also sets TZ before V8 starts)",
    "geolocation":  "env OBSCURA_GEOLOCATION=\"lat,lon\"",
    "seed":         "env OBSCURA_FINGERPRINT_SEED (u32)",
    "identity_index": "env OBSCURA_PROFILE (index into built-in browser profiles)",
    "user_agent":   "--user-agent (serve)",
    "stealth":      "--stealth (global)",
    "platform":     "--platform windows|macos|linux|host (global; stealth builds only)",
    "proxy":        "env OBSCURA_PROXY (keeps credentials off argv)",
    "cdp_token":    "env OBSCURA_CDP_TOKEN (Bearer auth on the profile's CDP port)",
}

# Applied per tab over CDP when the control plane attaches (cdp.emulation_calls).
# Only tabs opened/driven through NEXUS get them; raw external CDP clients must
# send the same Emulation calls themselves.
CDP_APPLIED = {
    "language": "CDP Emulation.setLocaleOverride + Accept-Language (per tab)",
    "languages": "CDP Emulation.setUserAgentOverride acceptLanguage q-list (per tab)",
    "viewport": "CDP Emulation.setDeviceMetricsOverride (per tab)",
    "color_scheme": "CDP Emulation.setEmulatedMedia prefers-color-scheme (per tab)",
    "reduced_motion": "CDP Emulation.setEmulatedMedia prefers-reduced-motion (per tab)",
}

# Stored in the profile but no upstream flag/env var exists at the pinned ref.
CONFIGURED_ONLY = {
    "hardware_concurrency": "no flag or env var upstream",
    "device_memory_gb": "no flag or env var upstream",
}

VALID_PLATFORMS = ("windows", "macos", "linux", "host")


def ensure_profile_runtime(profile, used_ports):
    """Fill engine-runtime fields missing from older (0.5) profiles."""
    changed = False
    if not isinstance(profile.get("cdp_port"), int):
        port = CDP_PORT_BASE
        while port in used_ports:
            port += 1
        profile["cdp_port"] = port
        changed = True
    if not profile.get("cdp_token"):
        profile["cdp_token"] = secrets.token_urlsafe(32)  # >= 32 bytes, upstream minimum
        changed = True
    if "stealth" not in profile:
        profile["stealth"] = False
        changed = True
    return changed


def settings_report(profile):
    """Which settings are applied by the engine vs only stored."""
    fp = profile.get("fingerprint") or {}
    applied, configured = {}, {}
    applied["storage"] = APPLIED["storage"]
    applied["cdp_port"] = APPLIED["cdp_port"]
    applied["cdp_token"] = APPLIED["cdp_token"]
    if fp.get("timezone"):
        applied["timezone"] = APPLIED["timezone"]
    if fp.get("geolocation"):
        applied["geolocation"] = APPLIED["geolocation"]
    if fp.get("seed") is not None:
        applied["seed"] = APPLIED["seed"]
    if fp.get("identity_index") is not None:
        applied["identity_index"] = APPLIED["identity_index"]
    if fp.get("user_agent"):
        applied["user_agent"] = APPLIED["user_agent"]
    if profile.get("stealth"):
        applied["stealth"] = APPLIED["stealth"]
    if fp.get("platform"):
        applied["platform"] = APPLIED["platform"]
    if (profile.get("proxy") or {}).get("enabled"):
        applied["proxy"] = APPLIED["proxy"]
    for key, why in CDP_APPLIED.items():
        if fp.get(key) not in (None, "", [], False):
            applied[key] = why
    for key, why in CONFIGURED_ONLY.items():
        if fp.get(key) not in (None, "", [], False):
            configured[key] = why
    return {"applied": applied, "configured_only": configured, "pinned_ref": PINNED_REF}


def proxy_url(proxy):
    scheme = proxy.get("scheme", "http")
    host = proxy.get("host", "")
    port = int(proxy.get("port", 0))
    if not host or not 1 <= port <= 65535:
        raise ValueError("proxy host and valid port are required")
    user = os.environ.get(proxy["username_env"], "") if proxy.get("username_env") else ""
    password = os.environ.get(proxy["password_env"], "") if proxy.get("password_env") else ""
    auth = (user + ":" + password + "@") if (user or password) else ""
    return f"{scheme}://{auth}{host}:{port}"


def build_launch(engine_cfg, profile, profile_dir):
    """Return (argv_without_executable, env_overrides) for one profile."""
    fp = profile.get("fingerprint") or {}
    storage_dir = str(profile_dir / "Default")
    subs = {
        "{profile_dir}": str(profile_dir),
        "{storage_dir}": storage_dir,
        "{cdp_port}": str(profile["cdp_port"]),
    }
    template = engine_cfg.get("args") or DEFAULT_ENGINE_ARGS
    args = []
    for a in list(template) + list(profile.get("engine_args", [])):
        a = str(a)
        for k, v in subs.items():
            a = a.replace(k, v)
        args.append(a)

    if fp.get("user_agent"):
        args += ["--user-agent", str(fp["user_agent"])]
    if profile.get("stealth"):
        args.append("--stealth")
    if fp.get("platform"):
        if fp["platform"] not in VALID_PLATFORMS:
            raise ValueError("platform must be one of " + ", ".join(VALID_PLATFORMS))
        args += ["--platform", fp["platform"]]

    env = {str(k): str(v) for k, v in engine_cfg.get("environment", {}).items()}
    env.update({str(k): str(v) for k, v in profile.get("engine_environment", {}).items()})
    env["OBSCURA_CDP_TOKEN"] = profile["cdp_token"]
    if fp.get("timezone"):
        env["OBSCURA_TIMEZONE"] = str(fp["timezone"])
    geo = fp.get("geolocation")
    if geo:
        env["OBSCURA_GEOLOCATION"] = f"{float(geo['latitude'])},{float(geo['longitude'])}"
    if fp.get("seed") is not None:
        seed = int(fp["seed"])
        if not 0 <= seed <= 0xFFFFFFFF:
            raise ValueError("fingerprint seed must fit in u32")
        env["OBSCURA_FINGERPRINT_SEED"] = str(seed)
    if fp.get("identity_index") is not None:
        env["OBSCURA_PROFILE"] = str(int(fp["identity_index"]))
    proxy = profile.get("proxy")
    if proxy and proxy.get("enabled"):
        env["OBSCURA_PROXY"] = proxy_url(proxy)
    return args, env
