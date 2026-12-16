"""Account script: creates coach accounts and resets passwords (no sign-up and
no "forgot password" in the app, decided 10 Dec 2026).

Runs inside the backend container with its settings and database role
(kinetune_api: INSERT/UPDATE on app_user, INSERT on user_role):

    docker compose exec backend python -m app.cli.accounts list
    docker compose exec backend python -m app.cli.accounts create --email anna@example.com --name "Anna"
    docker compose exec backend python -m app.cli.accounts reset-password --email anna@example.com
    docker compose exec backend python -m app.cli.accounts deactivate --email anna@example.com
    docker compose exec backend python -m app.cli.accounts activate --email anna@example.com

A password is never a command-line argument (it would stay in the shell
history and the process list): the script asks for it twice on a terminal,
or reads one line from standard input with --password-stdin
(`docker compose exec -T backend ... --password-stdin < file`).
The rules are those of Settings: 10–256 characters, not only spaces.
Resetting a password or deactivating an account logs out its sessions.

Exit codes: 0 = done, 1 = refused (rule, unknown or duplicate e-mail),
2 = wrong usage or the database cannot be reached.
"""

import argparse
import asyncio
import getpass
import logging
import sys
from collections.abc import Callable
from typing import TextIO

from app.core.errors import AppError
from app.repositories.account_repository import AccountRow, SqlAlchemyAccountRepository
from app.services.account_service import AccountService


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.cli.accounts", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="all accounts with their roles")
    create = commands.add_parser("create", help="a new coach account")
    create.add_argument("--email", required=True)
    create.add_argument("--name", required=True, help="display name (1–80 characters)")
    reset = commands.add_parser("reset-password", help="a new password; logs out every session")
    for command in (create, reset):
        command.add_argument("--password-stdin", action="store_true", help="read the password from stdin")
    for name, text in (("deactivate", "refuse login and every session"), ("activate", "allow login again")):
        commands.add_parser(name, help=text).add_argument("--email", required=True)
    reset.add_argument("--email", required=True)
    return parser


def read_password(
    from_stdin: bool, stdin: TextIO | None = None, prompt: Callable[[str], str] = getpass.getpass
) -> str:
    if from_stdin:
        return (stdin or sys.stdin).readline().rstrip("\r\n")
    first = prompt("New password: ")
    if prompt("Repeat the password: ") != first:
        raise SystemExit("The passwords do not match; nothing changed")
    return first


def describe(account: AccountRow) -> str:
    state = "active" if account.is_active else "inactive"
    roles = ",".join(account.roles) or "-"
    last = account.last_login_at.strftime("%Y-%m-%d %H:%M UTC") if account.last_login_at else "never"
    return f"{account.id:>4}  {account.email:<32} {account.display_name:<24} {roles:<12} {state:<8} {last}"


async def run(args: argparse.Namespace, service: AccountService, out: TextIO) -> None:
    if args.command == "list":
        for account in await service.list_accounts():
            print(describe(account), file=out)
        return
    if args.command == "create":
        account = await service.create_coach(args.email, args.name, read_password(args.password_stdin))
        print(f"created  {describe(account)}", file=out)
    elif args.command == "reset-password":
        account = await service.reset_password(args.email, read_password(args.password_stdin))
        print(f"password reset for {account.email}; its sessions are logged out", file=out)
    else:
        account = await service.set_active(args.email, args.command == "activate")
        print(f"{args.command}d {describe(account)}", file=out)


async def _main(args: argparse.Namespace) -> int:
    from app.db.session import get_engine, get_session_factory

    # the script signs no tokens: the development warning about JWT_SECRET is noise here
    logging.getLogger("app.core.config").setLevel(logging.ERROR)
    try:
        async with get_session_factory()() as session:
            await run(args, AccountService(SqlAlchemyAccountRepository(session)), sys.stdout)
        return 0
    except AppError as error:
        detail = "; ".join(f"{d['location']}: {d['message']}" for d in error.details or [])
        print(f"refused: {error.message}{' (' + detail + ')' if detail else ''}", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"the database cannot be reached: {error}", file=sys.stderr)
        return 2
    finally:
        await get_engine().dispose()


def main(argv: list[str] | None = None) -> int:
    return asyncio.run(_main(build_parser().parse_args(argv)))


if __name__ == "__main__":
    sys.exit(main())
