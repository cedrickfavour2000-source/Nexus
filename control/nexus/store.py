import json, os, re, shutil, tempfile, zipfile
from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4
from . import engine

NAME_RE = re.compile(r"^[\w .-]{1,64}$", re.UNICODE)

DEFAULT_FINGERPRINT = {
    "mode": "consistent_privacy",
    "language": "en-US",
    "languages": ["en-US", "en"],
    "timezone": "UTC",
    "geolocation": None,
    "viewport": {"width": 1365, "height": 768, "device_scale_factor": 1.0},
    "color_scheme": "light",
    "reduced_motion": False,
    "hardware_concurrency": None,
    "device_memory_gb": None,
    "user_agent": None,
    "platform": None,
    "seed": None,
    "identity_index": None
}

def secure_dir(path: Path):
    path.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        os.chmod(path, 0o700)

def atomic_json(path: Path, data):
    secure_dir(path.parent)
    fd, tmp = tempfile.mkstemp(prefix=".nexus-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        if os.name == "posix":
            os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

def validate_fingerprint(fp):
    if not isinstance(fp, dict):
        raise ValueError("fingerprint must be an object")
    tz = fp.get("timezone", "UTC")
    if not isinstance(tz, str) or not tz.strip() or len(tz) > 128:
        raise ValueError("invalid timezone")
    geo = fp.get("geolocation")
    if geo is not None:
        lat, lon = float(geo["latitude"]), float(geo["longitude"])
        acc = float(geo.get("accuracy_m", 100))
        if not (-90 <= lat <= 90 and -180 <= lon <= 180 and acc > 0):
            raise ValueError("geolocation is out of range")
    vp = fp.get("viewport", {})
    if vp and (int(vp.get("width", 0)) < 320 or int(vp.get("height", 0)) < 240):
        raise ValueError("viewport dimensions are too small")
    if fp.get("platform") not in (None, "", "windows", "macos", "linux", "host"):
        raise ValueError("platform must be windows, macos, linux or host")
    seed = fp.get("seed")
    if seed is not None and (not isinstance(seed, int) or isinstance(seed, bool) or not 0 <= seed <= 0xFFFFFFFF):
        raise ValueError("fingerprint seed must be an integer 0..4294967295")
    idx = fp.get("identity_index")
    if idx is not None and (not isinstance(idx, int) or isinstance(idx, bool) or idx < 0):
        raise ValueError("identity_index must be a non-negative integer")
    if fp.get("mode", "consistent_privacy") not in ("native", "consistent_privacy", "custom_research"):
        raise ValueError("unsupported fingerprint mode")

class ProfileStore:
    def __init__(self, root: Path):
        self.root = Path(root).expanduser().resolve()
        secure_dir(self.root)
        self.config_path = self.root / "config.json"
        self.profiles = self.root / "profiles"
        secure_dir(self.profiles)
        if not self.config_path.exists():
            atomic_json(self.config_path, {
                "engine": json.loads(json.dumps(engine.DEFAULT_ENGINE)),
                "server": {"host": "127.0.0.1", "port": 8765}
            })

    def config(self):
        return json.loads(self.config_path.read_text("utf-8"))

    def save_config(self, cfg):
        if cfg.get("server", {}).get("host") != "127.0.0.1":
            raise ValueError("NEXUS control plane must bind to 127.0.0.1")
        atomic_json(self.config_path, cfg)

    def profile_dir(self, pid):
        if not re.fullmatch(r"[0-9a-f-]{36}", str(pid)):
            raise ValueError("invalid profile id")
        return self.profiles / str(pid)

    def create(self, name, fingerprint=None, extra=None):
        if not isinstance(name, str) or not NAME_RE.fullmatch(name.strip()):
            raise ValueError("profile name must be 1–64 safe characters")
        fp = dict(DEFAULT_FINGERPRINT)
        if fingerprint:
            fp.update(fingerprint)
        validate_fingerprint(fp)
        pid = str(uuid4())
        d = self.profile_dir(pid)
        secure_dir(d)
        for sub in ("Default", "Cache", "Downloads", "Extensions", "Logs", "Snapshots"):
            secure_dir(d / sub)
        now = datetime.now(timezone.utc).isoformat()
        profile = {
            "id": pid, "name": name.strip(), "created_at": now, "updated_at": now,
            "fingerprint": fp, "proxy": None, "startup_urls": [],
            "engine_args": [], "engine_environment": {},
            "tags": [], "notes": "", "isolated_storage": True, "stealth": False
        }
        engine.ensure_profile_runtime(profile, self._used_ports(exclude=pid))
        if extra:
            for k in ("proxy", "startup_urls", "engine_args", "engine_environment", "tags", "notes", "stealth"):
                if k in extra:
                    profile[k] = extra[k]
        self.save_profile(profile)
        return profile

    def save_profile(self, p):
        d = self.profile_dir(p["id"])
        if not d.exists():
            raise FileNotFoundError("profile does not exist")
        if not NAME_RE.fullmatch(p.get("name", "").strip()):
            raise ValueError("invalid profile name")
        validate_fingerprint(p.get("fingerprint", {}))
        if not isinstance(p.get("engine_args", []), list) or not all(isinstance(x, str) for x in p.get("engine_args", [])):
            raise ValueError("engine_args must be a list of strings")
        if not isinstance(p.get("engine_environment", {}), dict):
            raise ValueError("engine_environment must be an object")
        p["updated_at"] = datetime.now(timezone.utc).isoformat()
        atomic_json(d / "profile.json", p)

    def _used_ports(self, exclude=None):
        ports = set()
        for f in self.profiles.glob("*/profile.json"):
            try:
                p = json.loads(f.read_text("utf-8"))
            except Exception:
                continue
            if p.get("id") != exclude and isinstance(p.get("cdp_port"), int):
                ports.add(p["cdp_port"])
        return ports

    def get(self, pid):
        f = self.profile_dir(pid) / "profile.json"
        if not f.is_file():
            raise FileNotFoundError("profile not found")
        p = json.loads(f.read_text("utf-8"))
        # Migrate 0.5 profiles: give them a CDP port, CDP token and stealth flag.
        if engine.ensure_profile_runtime(p, self._used_ports(exclude=p.get("id"))):
            self.save_profile(p)
        return p

    def list(self):
        out = []
        for f in self.profiles.glob("*/profile.json"):
            try:
                p = self.get(f.parent.name)
                out.append({k:p.get(k) for k in ("id","name","created_at","updated_at","tags","notes",
                                                 "cdp_port","stealth","fingerprint","proxy")})
            except Exception:
                continue
        return sorted(out, key=lambda x: (x.get("name") or "").casefold())

    def delete(self, pid):
        d = self.profile_dir(pid)
        if not (d / "profile.json").is_file():
            raise FileNotFoundError("profile not found")
        shutil.rmtree(d)

    def clone(self, pid, new_name):
        src = self.profile_dir(pid)
        original = self.get(pid)
        clone = self.create(new_name, original["fingerprint"], {
            "proxy": original.get("proxy"),
            "startup_urls": original.get("startup_urls", []),
            "engine_args": original.get("engine_args", []),
            "engine_environment": original.get("engine_environment", {}),
            "tags": original.get("tags", []),
            "notes": original.get("notes", ""),
            "stealth": original.get("stealth", False)
        })
        # Copy persistent browser data, excluding transient logs and cache.
        dst = self.profile_dir(clone["id"])
        for item in src.iterdir():
            if item.name in ("profile.json", "Logs", "Cache"):
                continue
            target = dst / item.name
            if item.is_dir():
                shutil.copytree(item, target, dirs_exist_ok=True)
            elif item.is_file():
                shutil.copy2(item, target)
        return self.get(clone["id"])

    def export_profile(self, pid, output):
        d = self.profile_dir(pid)
        if not (d / "profile.json").is_file():
            raise FileNotFoundError("profile not found")
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as z:
            for f in d.rglob("*"):
                if f.is_file() and "Cache" not in f.parts and "Logs" not in f.parts:
                    if f == d / "profile.json":
                        meta = json.loads(f.read_text("utf-8"))
                        meta.pop("cdp_token", None)  # never export a live secret
                        z.writestr(str(f.relative_to(d.parent)), json.dumps(meta, indent=2))
                    else:
                        z.write(f, f.relative_to(d.parent))

    def import_profile(self, archive, name=None):
        with zipfile.ZipFile(archive) as z:
            names = z.namelist()
            if len(names) > 10000 or sum(i.file_size for i in z.infolist()) > 2_000_000_000:
                raise ValueError("archive exceeds import limits")
            meta = None
            for n in names:
                path = Path(n)
                if path.is_absolute() or ".." in path.parts:
                    raise ValueError("unsafe archive path")
                if path.name == "profile.json":
                    meta = json.loads(z.read(n))
                    break
            if not meta:
                raise ValueError("archive contains no profile metadata")
            old_id = meta.get("id")
            if not old_id:
                raise ValueError("invalid profile metadata")
            new = self.create(name or (meta.get("name", "Imported") + " copy"), meta.get("fingerprint", {}), {
                "proxy": meta.get("proxy"), "startup_urls": meta.get("startup_urls", []),
                "engine_args": meta.get("engine_args", []),
                "engine_environment": meta.get("engine_environment", {}),
                "tags": meta.get("tags", []), "notes": meta.get("notes", ""),
                "stealth": bool(meta.get("stealth", False))
            })
            dest = self.profile_dir(new["id"])
            for info in z.infolist():
                path = Path(info.filename)
                if path.is_absolute() or ".." in path.parts:
                    raise ValueError("unsafe archive path")
                parts = path.parts
                if len(parts) < 2 or parts[0] != old_id:
                    continue
                rel = Path(*parts[1:])
                if rel.parts and rel.parts[0] == "profile.json":
                    continue
                target = dest / rel
                if info.is_dir():
                    secure_dir(target)
                else:
                    secure_dir(target.parent)
                    with z.open(info) as src, target.open("wb") as dst:
                        shutil.copyfileobj(src, dst)
            return self.get(new["id"])
