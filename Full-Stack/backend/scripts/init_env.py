"""Create development configuration without overwriting an existing file or printing secrets."""

import argparse
import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / ".env")
    for name, default in [("postgres", 5432), ("redis", 6379), ("api", 8000), ("frontend", 5173)]:
        parser.add_argument(f"--{name}-port", type=int, default=default)
    args = parser.parse_args()
    for port in (args.postgres_port, args.redis_port, args.api_port, args.frontend_port):
        if not 1024 <= port <= 65535:
            parser.error("Development ports must be between 1024 and 65535")
    target = args.output.resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    password = secrets.token_hex(24)
    values = {
        "APP_SECRET_KEY": secrets.token_urlsafe(48),
        "POSTGRES_PASSWORD": password,
        "DATABASE_URL": f"postgresql+psycopg://incident_app:{password}@127.0.0.1:{args.postgres_port}/incident_assistant",
        "REDIS_URL": f"redis://127.0.0.1:{args.redis_port}/0",
        "FRONTEND_ORIGIN": f"http://localhost:{args.frontend_port}",
        "POSTGRES_PORT": str(args.postgres_port),
        "REDIS_PORT": str(args.redis_port),
        "API_PORT": str(args.api_port),
        "FRONTEND_PORT": str(args.frontend_port),
    }
    lines = []
    for line in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines():
        key = line.split("=", 1)[0]
        lines.append(f"{key}={values.pop(key)}" if key in values else line)
    lines.extend(f"{key}={value}" for key, value in values.items())
    try:
        descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        print("Configuration already exists; it was preserved.")
        return
    with os.fdopen(descriptor, "w", encoding="utf-8") as output:
        output.write("\n".join(lines) + "\n")
    print("Development configuration created. Provider keys are blank; tracing is disabled.")


if __name__ == "__main__":
    main()
