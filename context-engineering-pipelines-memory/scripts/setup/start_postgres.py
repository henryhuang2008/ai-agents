"""Start the dedicated loopback development database; never remove its data volume."""

import json
import subprocess
import time

NAME = "context-engineering-memory-postgres"
LABEL = "context-engineering-pipelines-memory"
DATABASE_URL = "postgresql://context_memory@127.0.0.1:15432/context_memory"


def main():
    existing = subprocess.run(["docker", "container", "inspect", NAME], capture_output=True, text=True)
    if existing.returncode == 0:
        details = json.loads(existing.stdout)[0]
        if details["Config"].get("Labels", {}).get("codex.project") != LABEL:
            raise RuntimeError("container name belongs to another project; refusing to change it")
        if not details["State"]["Running"]:
            subprocess.run(["docker", "start", NAME], check=True)
    else:
        subprocess.run([
            "docker", "run", "--detach", "--name", NAME, "--label", f"codex.project={LABEL}",
            "--publish", "127.0.0.1:15432:5432", "--env", "POSTGRES_USER=context_memory",
            "--env", "POSTGRES_DB=context_memory", "--env", "POSTGRES_HOST_AUTH_METHOD=trust",
            "--volume", "context-engineering-memory-pgdata:/var/lib/postgresql/data", "postgres:17-alpine",
        ], check=True)
    for _ in range(30):
        ready = subprocess.run(["docker", "exec", NAME, "pg_isready", "-U", "context_memory", "-d", "context_memory"],
                               capture_output=True)
        if ready.returncode == 0:
            print("Dedicated local development database is ready.")
            print("DATABASE_URL=" + DATABASE_URL)
            print("Loopback-only development trust authentication; use proper credentials for shared deployments.")
            return
        time.sleep(1)
    raise RuntimeError("database did not become ready within 30 seconds")


if __name__ == "__main__":
    main()
