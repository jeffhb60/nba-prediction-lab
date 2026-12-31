"""Native/Docker GUI launcher and local administrator commands."""
import argparse
import getpass
import json
import os
import sys
from datetime import date, datetime
from pathlib import Path
import ssl

import uvicorn

from .app import create_app
from .auth import Account
from .provider_factory import build_provider
from .providers import ET
from .state import Settings, StateStore, default_state_dir


def password_prompt(username):
    password = getpass.getpass(f"Password for {username} (12+ characters): ")
    if password != getpass.getpass("Confirm password: "):
        raise ValueError("Passwords did not match.")
    return password


def settings_args(parser):
    parser.add_argument("--provider", choices=["synthetic","live"])
    parser.add_argument("--port", type=int)
    parser.add_argument("--date", type=date.fromisoformat)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--scenario", choices=["normal","stale","unavailable","missing-model","empty"])
    parser.add_argument("--ttl", type=int)


def merge_settings(base, args, *, use_environment=False):
    values=base.model_dump()
    for key in values:
        value=getattr(args,key,None)
        if value is not None:
            values[key]=value
    if use_environment and args.provider is None and "NBA_LAB_DATA_PROVIDER" in os.environ:
        values["provider"]=os.environ["NBA_LAB_DATA_PROVIDER"]
    return Settings.model_validate(values)


def accounts_command(argv):
    parser=argparse.ArgumentParser(prog="nba_lab_gui accounts")
    parser.add_argument("--state-dir",type=Path,default=default_state_dir())
    sub=parser.add_subparsers(dest="action",required=True)
    init=sub.add_parser("init")
    init.add_argument("--viewer",action="store_true")
    sub.add_parser("list")
    add=sub.add_parser("add")
    add.add_argument("username")
    add.add_argument("--role",choices=["admin","viewer"],default="viewer")
    for action in ("reset","disable","enable","role"):
        p=sub.add_parser(action)
        p.add_argument("username")
        if action=="role":
            p.add_argument("role",choices=["admin","viewer"])
    args=parser.parse_args(argv)
    state=StateStore(args.state_dir,create=args.action=="init")
    if args.action=="init":
        ensure_accounts(state,args.viewer,no_prompt=False)
    elif args.action=="list":
        print(json.dumps(state.accounts(),indent=2))
        return
    elif args.action=="add":
        state.add(args.username,args.role,password_prompt(args.username))
    elif args.action=="reset":
        state.change(args.username,password=password_prompt(args.username))
    elif args.action=="role":
        state.change(args.username,role=args.role)
    else:
        state.change(args.username,enabled=args.action=="enable")
    print("Account operation complete.")


def ensure_accounts(state, viewer, no_prompt):
    existing={a["username"] for a in state.accounts()}
    if not state.has_admin():
        if existing or no_prompt:
            raise ValueError("No enabled administrator. Initialize accounts from the local console.")
        state.add("admin","admin",password_prompt("admin"))
    if viewer and "viewer" not in existing:
        if no_prompt:
            raise ValueError("Viewer provisioning requires a local console.")
        state.add("viewer","viewer",password_prompt("viewer"))


def state_command(argv):
    parser=argparse.ArgumentParser(prog="nba_lab_gui state")
    parser.add_argument("--state-dir",type=Path,default=default_state_dir())
    sub=parser.add_subparsers(dest="action",required=True)
    sub.add_parser("show")
    config=sub.add_parser("configure")
    settings_args(config)
    config.add_argument("--clear-date",action="store_true")
    backup=sub.add_parser("backup")
    backup.add_argument("destination",type=Path)
    args=parser.parse_args(argv)
    state=StateStore(args.state_dir)
    if args.action=="configure":
        settings=merge_settings(state.settings(),args)
        if args.clear_date:
            settings=settings.model_copy(update={"date":None})
        state.configure(settings)
    if args.action=="backup":
        print("Verified GUI state backup:",state.backup(args.destination))
    else:
        print(state.settings().model_dump_json(indent=2))


def serve(argv):
    parser=argparse.ArgumentParser(description=__doc__)
    settings_args(parser)
    parser.add_argument("--state-dir",type=Path,default=default_state_dir())
    parser.add_argument("--viewer",action="store_true",help="Provision a viewer if absent")
    parser.add_argument("--ephemeral",action="store_true",help="Use temporary development accounts only")
    parser.add_argument("--no-prompt",action="store_true",help="Require pre-provisioned accounts")
    parser.add_argument("--container",action="store_true",help="Container-only bind; use loopback port publishing")
    parser.add_argument("--tls-cert",type=Path)
    parser.add_argument("--tls-key",type=Path)
    args=parser.parse_args(argv)
    if bool(args.tls_cert)!=bool(args.tls_key):
        raise ValueError("Both TLS certificate and key are required.")
    if args.tls_cert:
        ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(args.tls_cert,args.tls_key)
    if args.container and (os.environ.get("NBA_LAB_CONTAINER")!="1" or args.ephemeral or not args.no_prompt):
        raise ValueError("Container mode requires explicit container configuration and persistent pre-provisioned accounts.")
    if args.ephemeral and args.no_prompt:
        raise ValueError("Ephemeral mode requires interactive credentials.")
    dist=Path(__file__).resolve().parents[2]/"frontend"/"dist"
    if not (dist/"index.html").is_file():
        raise ValueError("Frontend not built. Run npm ci and npm run build in gui/frontend.")
    state=None if args.ephemeral else StateStore(args.state_dir,create=not args.no_prompt)
    settings=merge_settings(state.settings() if state else Settings(),args,use_environment=True)
    if args.container and settings.port!=8502:
        raise ValueError("Container port must be 8502.")
    if state:
        ensure_accounts(state,args.viewer,args.no_prompt)
        accounts=[]
    else:
        accounts=[Account.create(role,role,password_prompt(role)) for role in
                  (["admin","viewer"] if args.viewer else ["admin"])]
    provider=build_provider(settings,settings.date or datetime.now(ET).date())
    scheme="https" if args.tls_cert else "http"
    if state:
        state.audit("service.start","local-console",f"{settings.provider}/{settings.scenario} {scheme}")
    print(f"GUI: {scheme}://127.0.0.1:{settings.port} | {settings.provider} | {'persistent' if state else 'temporary'} accounts")
    uvicorn.run(create_app(provider,accounts,port=settings.port,dist=dist,ttl=settings.ttl,
                           state=state,secure=bool(args.tls_cert)),
                host="0.0.0.0" if args.container else "127.0.0.1",port=settings.port,proxy_headers=False,
                ssl_certfile=str(args.tls_cert) if args.tls_cert else None,
                ssl_keyfile=str(args.tls_key) if args.tls_key else None)


def main():
    try:
        argv=sys.argv[1:]
        if argv and argv[0]=="accounts":
            accounts_command(argv[1:])
        elif argv and argv[0]=="state":
            state_command(argv[1:])
        else:
            serve(argv)
    except (ValueError,OSError) as exc:
        raise SystemExit(f"GUI operation refused: {exc}") from None


if __name__=="__main__":
    main()
