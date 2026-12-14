"""Explicit account provisioning; never changes an existing account's password."""

import argparse
import getpass
import sys

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select

from app.core.security import PASSWORD_HASH
from db.models import User
from db.session import SessionLocal


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--email", required=True)
    parser.add_argument("--password-stdin", action="store_true")
    args = parser.parse_args()
    try:
        email = str(TypeAdapter(EmailStr).validate_python(args.email)).lower()
    except ValidationError:
        parser.error("Provide a valid email address")
    password = (
        sys.stdin.readline().rstrip("\r\n")
        if args.password_stdin
        else getpass.getpass("New account password: ")
    )
    if len(password) < 12 or len(password) > 256:
        parser.error("Use a password between 12 and 256 characters")
    if not args.password_stdin and password != getpass.getpass("Confirm password: "):
        parser.error("Passwords did not match")
    with SessionLocal.begin() as db:
        if db.scalar(select(User.id).where(User.email == email)):
            raise SystemExit("Account already exists; it was not changed.")
        db.add(User(email=email, password_hash=PASSWORD_HASH.hash(password)))
    print("Account created.")


if __name__ == "__main__":
    main()
