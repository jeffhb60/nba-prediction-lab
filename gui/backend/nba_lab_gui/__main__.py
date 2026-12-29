"""Local development launcher; account passwords are prompted, not stored."""
import argparse
import getpass
import os
from datetime import date, datetime
from pathlib import Path

import uvicorn

from .app import create_app
from .auth import Account
from .providers import ET, SyntheticProvider, UnavailableLiveProvider


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8502)
    parser.add_argument("--date", type=date.fromisoformat, default=datetime.now(ET).date())
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--scenario", choices=["normal","stale","unavailable","missing-model","empty"], default="normal")
    parser.add_argument("--viewer", action="store_true", help="Also create a temporary viewer account")
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("Choose an unprivileged port")
    mode = os.environ.get("NBA_LAB_DATA_PROVIDER", "synthetic")
    if mode not in ("synthetic","live"):
        parser.error("NBA_LAB_DATA_PROVIDER must be synthetic or live")
    dist = Path(__file__).resolve().parents[2]/"frontend"/"dist"
    if not (dist/"index.html").is_file():
        parser.error("Frontend not built. Run npm ci and npm run build in gui/frontend.")
    provider = SyntheticProvider(args.date,args.seed,args.scenario) if mode=="synthetic" else UnavailableLiveProvider(args.date)
    accounts = []
    for role in (["admin","viewer"] if args.viewer else ["admin"]):
        password = getpass.getpass(f"Create temporary {role} password (12+ characters): ")
        if password != getpass.getpass("Confirm password: "):
            parser.error("Passwords did not match")
        try:
            accounts.append(Account.create(role,role,password))
        except ValueError as exc:
            parser.error(str(exc))
        del password
    print(f"GUI: http://127.0.0.1:{args.port} | {mode} | temporary accounts only")
    uvicorn.run(create_app(provider,accounts,port=args.port,dist=dist),
                host="127.0.0.1",port=args.port, proxy_headers=False)


if __name__ == "__main__":
    main()
