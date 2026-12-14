from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import PASSWORD_HASH
from db.models import User
from db.session import SessionLocal


def main() -> None:
    settings = get_settings()
    if settings.app_env != "development":
        print("Demo-user bootstrap skipped outside development.")
        return
    with SessionLocal.begin() as db:
        email = settings.demo_email.lower()
        if db.scalar(select(User).where(User.email == email)):
            print("Demo user already exists; password unchanged.")
            return
        db.add(
            User(
                email=email,
                password_hash=PASSWORD_HASH.hash(settings.demo_password.get_secret_value()),
            )
        )
    print("Demo user created. Credentials are in your local .env file.")


if __name__ == "__main__":
    main()
