"""Small administrative CLI for InfraPilot.

Usage::

    python scripts/manage.py init-db
    python scripts/manage.py create-user alice --role admin
    python scripts/manage.py add-server srv-web-01 --os "Debian 13"
    python scripts/manage.py issue-token srv-web-01
    python scripts/manage.py maintenance
"""

from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from api.database import init_db, session_scope  # noqa: E402
from api.models import Role  # noqa: E402
from api.services import server_service, user_service  # noqa: E402
from api.services.scheduler import run_maintenance_cycle  # noqa: E402


def cmd_init_db(_args) -> int:
    init_db()
    print("Schema created.")
    return 0


def cmd_create_user(args) -> int:
    password = args.password or getpass.getpass("Password: ")
    with session_scope() as db:
        try:
            user = user_service.create_user(
                db,
                username=args.username,
                password=password,
                role=Role(args.role),
                email=args.email,
                commit=False,
            )
        except user_service.UserAlreadyExists as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        print(f"Created {user.username} ({user.role.value}).")
    return 0


def cmd_add_server(args) -> int:
    with session_scope() as db:
        try:
            server = server_service.create_server(
                db,
                {
                    "hostname": args.hostname,
                    "os": args.os,
                    "ip_address": args.ip,
                    "environment": args.environment,
                },
                commit=False,
            )
        except server_service.ServerAlreadyExists as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        print(f"Registered server {server.hostname}.")
    return 0


def cmd_issue_token(args) -> int:
    with session_scope() as db:
        server = server_service.get_server_by_hostname(db, args.hostname)
        if server is None:
            print(f"error: unknown server '{args.hostname}'", file=sys.stderr)
            return 1
        _, plaintext = server_service.issue_agent_token(db, server, args.name, commit=False)
        print("Agent token (shown once, store it safely):")
        print(f"  {plaintext}")
        print("\nOn the monitored machine:")
        print(f"  set INFRAPILOT_AGENT_TOKEN={plaintext}")
    return 0


def cmd_maintenance(_args) -> int:
    with session_scope() as db:
        outcome = run_maintenance_cycle(db)
    for key, value in outcome.items():
        print(f"  {key}: {value}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="manage.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init-db", help="create the database schema").set_defaults(func=cmd_init_db)

    user = sub.add_parser("create-user", help="create a user")
    user.add_argument("username")
    user.add_argument("--role", choices=[role.value for role in Role], default="viewer")
    user.add_argument("--email")
    user.add_argument("--password", help="prompted for when omitted")
    user.set_defaults(func=cmd_create_user)

    server = sub.add_parser("add-server", help="register a server")
    server.add_argument("hostname")
    server.add_argument("--os")
    server.add_argument("--ip")
    server.add_argument("--environment", default="production")
    server.set_defaults(func=cmd_add_server)

    token = sub.add_parser("issue-token", help="issue an agent token for a server")
    token.add_argument("hostname")
    token.add_argument("--name", default="default")
    token.set_defaults(func=cmd_issue_token)

    sub.add_parser("maintenance", help="run one maintenance cycle").set_defaults(
        func=cmd_maintenance
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    init_db()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
