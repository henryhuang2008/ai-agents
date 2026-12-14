CREATE SCHEMA IF NOT EXISTS context_memory;

CREATE TABLE IF NOT EXISTS context_memory.threads (
    owner_id text NOT NULL, project_id text NOT NULL, thread_id text NOT NULL,
    next_sequence bigint NOT NULL DEFAULT 1,
    PRIMARY KEY (owner_id, project_id, thread_id)
);
CREATE TABLE IF NOT EXISTS context_memory.tasks (
    owner_id text NOT NULL, project_id text NOT NULL, thread_id text NOT NULL, task_id text NOT NULL,
    request jsonb NOT NULL, manifest jsonb NOT NULL, status text NOT NULL DEFAULT 'running',
    created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (owner_id, project_id, thread_id, task_id),
    FOREIGN KEY (owner_id, project_id, thread_id) REFERENCES context_memory.threads
);
CREATE TABLE IF NOT EXISTS context_memory.events (
    owner_id text NOT NULL, project_id text NOT NULL, thread_id text NOT NULL, task_id text NOT NULL,
    event_id text NOT NULL, sequence bigint NOT NULL, payload jsonb NOT NULL,
    PRIMARY KEY (owner_id, project_id, event_id),
    UNIQUE (owner_id, project_id, thread_id, sequence),
    FOREIGN KEY (owner_id, project_id, thread_id, task_id) REFERENCES context_memory.tasks
);
CREATE TABLE IF NOT EXISTS context_memory.operations (
    owner_id text NOT NULL, project_id text NOT NULL, thread_id text NOT NULL, task_id text NOT NULL,
    operation_id text NOT NULL, tool_name text NOT NULL, arguments jsonb NOT NULL, target_id text NOT NULL,
    status text NOT NULL CHECK (status IN ('pending', 'completed', 'needs_reconciliation')),
    intent_event_id text NOT NULL, result_event_id text, artifact_id text,
    reconciliation text, updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (owner_id, project_id, operation_id),
    FOREIGN KEY (owner_id, project_id, thread_id, task_id) REFERENCES context_memory.tasks
);
CREATE TABLE IF NOT EXISTS context_memory.artifacts (
    owner_id text NOT NULL, project_id text NOT NULL, thread_id text NOT NULL, task_id text NOT NULL,
    artifact_id text NOT NULL, metadata jsonb NOT NULL,
    PRIMARY KEY (owner_id, project_id, artifact_id),
    FOREIGN KEY (owner_id, project_id, thread_id, task_id) REFERENCES context_memory.tasks
);
CREATE TABLE IF NOT EXISTS context_memory.runs (
    owner_id text NOT NULL, project_id text NOT NULL, thread_id text NOT NULL, task_id text NOT NULL,
    run_id text NOT NULL, status text NOT NULL, calls jsonb NOT NULL DEFAULT '[]', error_type text,
    started_at timestamptz NOT NULL DEFAULT now(), finished_at timestamptz,
    PRIMARY KEY (owner_id, project_id, run_id),
    FOREIGN KEY (owner_id, project_id, thread_id, task_id) REFERENCES context_memory.tasks
);
