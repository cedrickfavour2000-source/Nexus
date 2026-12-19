#!/usr/bin/env python3
import argparse, json
from pathlib import Path
from nexus.store import ProfileStore
from nexus.server import serve
from nexus import engine, __version__

def main():
    ap = argparse.ArgumentParser(prog="nexusctl", description="NEXUS Browser profile manager")
    ap.add_argument("--version", action="version", version="nexusctl " + __version__)
    ap.add_argument("--root", default=str(Path.home()/".nexus-browser"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    p = sub.add_parser("serve"); p.add_argument("--port", type=int)
    sub.add_parser("list")
    p = sub.add_parser("create"); p.add_argument("name")
    p = sub.add_parser("delete"); p.add_argument("id")
    p = sub.add_parser("engine", help="show the exact engine launch plan for a profile"); p.add_argument("id")
    p = sub.add_parser("config"); p.add_argument("--show", action="store_true")
    args = ap.parse_args()
    store = ProfileStore(Path(args.root))
    if args.cmd == "init":
        print(f"Initialized NEXUS at {store.root}")
        print(f"Set engine.executable in {store.config_path} (or export NEXUS_ENGINE) to your built obscura binary.")
        print("Default args are verified against Obscura " + engine.PINNED_REF[:12] + "; see docs/ENGINE-FLAGS.md.")
    elif args.cmd == "serve":
        serve(args.root, port=args.port)
    elif args.cmd == "list":
        print(json.dumps(store.list(), indent=2))
    elif args.cmd == "create":
        print(json.dumps(store.create(args.name), indent=2))
    elif args.cmd == "delete":
        store.delete(args.id); print("Deleted.")
    elif args.cmd == "engine":
        p = store.get(args.id)
        argv, env = engine.build_launch(store.config().get("engine", {}), p, store.profile_dir(args.id))
        env = {k: ("***" if k in ("OBSCURA_CDP_TOKEN", "OBSCURA_PROXY") else v) for k, v in env.items()}
        print(json.dumps({"args": argv, "env": env, "settings": engine.settings_report(p)}, indent=2))
    elif args.cmd == "config":
        print(json.dumps(store.config(), indent=2))
if __name__ == "__main__":
    main()
