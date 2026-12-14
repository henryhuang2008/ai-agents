"""Preview scoped retention; set APPLY=True explicitly to execute the displayed policy."""

import json
from context_engineering.contracts import Scope
from context_engineering.storage.runtime import open_persistent_runtime
from context_engineering.storage.lifecycle import LifecycleService

OWNER_ID = "demo_owner"
PROJECT_ID = "checkout_demo"
APPLY = False


def main():
    with open_persistent_runtime() as runtime:
        report = LifecycleService(runtime.persistence, runtime.settings).cleanup(
            Scope(owner_id=OWNER_ID, project_id=PROJECT_ID), apply=APPLY,
        )
        print(json.dumps({"applied": APPLY, **report}, indent=2))


if __name__ == "__main__":
    main()
