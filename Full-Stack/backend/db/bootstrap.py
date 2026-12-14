import subprocess
import sys

from app.agent.checkpoints import setup_checkpoint_storage
from db.create_demo_user import main as create_demo_user
from db.session import engine


def main() -> None:
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
    setup_checkpoint_storage(engine)
    create_demo_user()


if __name__ == "__main__":
    main()
