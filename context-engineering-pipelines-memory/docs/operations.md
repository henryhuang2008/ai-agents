# Running and maintaining the local project

Date: 2026-12-14 (Asia/Shanghai).

## Setup and investigation

The entry point is `scripts/run_investigation.py`. It starts/stops the local checkout service and runs the memory pipeline. Set `SCENARIO="leaky"` or `SCENARIO="healthy"` in that script. Fixed JSON settings are package data under `src/context_engineering/data/incident_scenarios/` and are loaded with `importlib.resources`, independently of the working directory. Root `data/` holds generated files. There is no separate service launcher.

Use Python 3.12 and Docker for the dedicated development PostgreSQL instance. Run from the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev,postgres]"
.\.venv\Scripts\python.exe scripts/setup/start_postgres.py
.\.venv\Scripts\python.exe scripts/setup/validate_foundation.py
.\.venv\Scripts\python.exe scripts/run_investigation.py
```

`DATABASE_URL` belongs in the ignored `.env` or environment. The development URL is `postgresql://context_memory@127.0.0.1:15432/context_memory`; the container uses loopback-only trust authentication. `DEEPSEEK_API_KEY` stays outside prompts/source control. Other than PostgreSQL persistence, the incident itself uses synthetic SQLite-backed pool diagnostics.

The investigation script uses Python settings for `MODE`, request, scenario, session path, and a tools-batch pause. It automatically starts/stops the synthetic service. The PostgreSQL container remains available with its persistent volume. A pause may follow a partial diagnostic batch; resume collects missing evidence but does not automatically replay completed operations.

For recovery, keep the receipt, set `MODE="resume"`, and set `PAUSE_AFTER_DIAGNOSTICS=False`. Resume ignores newly edited request/scenario values, uses the saved logical target and task identity, and never appends the original user request again. To start another task in an existing conversation programmatically, use a new task/request ID with the same owner/project/thread after the previous task completes.

## Verification

```powershell
.\.venv\Scripts\python.exe -m pytest
$env:TEST_DATABASE_URL = "postgresql://context_memory@127.0.0.1:15432/context_memory"
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe scripts/evaluation/run_evaluation.py
```

Without `TEST_DATABASE_URL`, 58 deterministic tests run and 31 PostgreSQL cases skip. With it set to the isolated development database, all 89 run. Automated tests and the default evaluation use fixture models and make no DeepSeek requests. The evaluation script requires the repository's developer fixtures.

`scripts/evaluation/run_live_acceptance.py` is a separate live model check. It writes partial progress to `data/evaluations/live_acceptance.json`, so a later failure does not erase completed case evidence. It is not a scheduled job or monitor.

## Prompt changes and rollback

1. Edit a template and bump its human-readable version when its instructions change.
2. Run loader/unit tests and the representative acceptance cases.
3. Publish with `scripts/maintenance/release_prompts.py`.
4. Set `PROMPT_RELEASE_ID` to the evaluated ID for new tasks. Existing tasks remain pinned.
5. To roll back, select a retained earlier ID. Do not overwrite or delete active bundles.

For a two-release comparison, edit `BASELINE_RELEASE_ID` and `CANDIDATE_RELEASE_ID` in `scripts/evaluation/run_evaluation.py`. Fixture results test application regressions, not the causal effect of prompt wording on model quality. Additional live comparisons can be selected explicitly with `USE_LIVE_MODEL`.

The manifests and retained bundles are both required for release loading. If a bundle is missing, restore it from backup. An archived task also contains source snapshots that can be explicitly republished with `ReleaseRegistry.publish_sources`; verify the resulting ID equals the saved pin before resuming.

## Retention and forgetting

`scripts/maintenance/cleanup_retention.py` previews the configured owner/project policy. It does not apply changes unless its Python `APPLY` constant is explicitly set to `True`. The agent's tool registry cannot invoke cleanup or other administrative mutations.

Memory expiry immediately affects eligibility. Cleanup can physically remove expired records and old traces. Source history/artifacts supporting retained memories are protected. Completed conversations are deleted together only after the longest configured history/task/checkpoint/artifact threshold; a null threshold protects the group. Active or failed/waiting tasks remain protected.

An explicit completed-thread purge invalidates derived memory records, deletes the official checkpoint through the saver API, removes scoped application records, and unlinks known artifact files within the configured root. It does not rewrite unrelated conversations that may have quoted information, or erase exported receipts/backups. A memory-only delete removes recall and referencing trace snapshots; original user-visible history remains a separate record.

There is no background cleanup scheduler. Scope/namespace filters assume trusted application-provided identity; this prototype does not add a multiuser login server.

## Backups and restore

Stop task writers before a consistent project backup. Keep these together:

- A PostgreSQL dump including official saver/Store tables and `context_memory` application tables.
- `ARTIFACT_DIR`, retained prompt bundles, release manifests, and recovery receipts.
- The matching application source/package version and dependency declarations.

For the local container, `pg_dump --format=custom` can run through `docker exec`. Capture binary output with Python `subprocess.run(..., stdout=binary_file, check=True)` rather than a text-transcoding shell pipeline. Copy artifact, bundle, manifest, and receipt directories individually; do not recursively copy `data/` into a backup folder inside itself. Keep credential configuration separately under the operator's secret-management policy.

Restore into a fresh database first, restore corresponding files to their configured roots, then verify a retained release and artifact hashes before resuming a copied receipt. Database-only restore cannot recreate missing evidence files or release bundles. Use the same workflow version or an explicit state migration. Applied application SQL files are checksum tracked; add a new migration rather than editing an applied one. Saver and Store upgrades use their supported setup APIs.

Files and PostgreSQL do not share a transaction. A crash can leave an unreferenced file, and purge interrupted after database deletion can leave a file behind. Automatic orphan-file discovery is not implemented; inspect such files against scoped metadata before manual removal.

## Troubleshooting

| Symptom | Action |
| --- | --- |
| Database unavailable | Start Docker and run the startup script; check `DATABASE_URL` and loopback port 15432 |
| Missing API key | Configure the environment/ignored `.env`; offline tests do not need it |
| Authentication/invalid model request | Correct model/key/settings; permanent provider errors are not retried |
| Missing/corrupt release | Restore the exact bundle and manifest; do not substitute the latest release |
| Artifact integrity failure | Restore the matching file/metadata backup before resume |
| Required context too large | Shorten input or deliberately adjust budgets; optional memories are dropped before critical context |
| Candidate output rejected | Inspect redacted trace validation status; candidates cannot verify themselves |
| Uncertain external outcome | Reconcile the stable operation ID before retrying; the application does not promise exactly-once effects |
| Conversation already running | Wait for the existing execution to release its lock; use a new conversation for independent work |
| Workflow version mismatch | Keep the compatible code or implement/test an explicit migration |

See [Stages 4–7](stages-4-7.md), [Stage 3 recovery](stage-3-persistence.md), and [evaluation results](evaluation-results.md) for evidence and limitations.
