CREATE TABLE IF NOT EXISTS context_memory.memory_jobs (
    owner_id text NOT NULL, project_id text NOT NULL, job_id text NOT NULL,
    changes jsonb NOT NULL, result jsonb NOT NULL, status text NOT NULL DEFAULT 'pending',
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (owner_id, project_id, job_id)
);
CREATE TABLE IF NOT EXISTS context_memory.call_traces (
    trace_id text PRIMARY KEY, owner_id text NOT NULL, project_id text NOT NULL,
    thread_id text NOT NULL, task_id text NOT NULL, run_id text NOT NULL,
    purpose text NOT NULL, status text NOT NULL, metadata jsonb NOT NULL,
    request jsonb, response jsonb, usage jsonb, latency_ms double precision,
    error_type text, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS call_traces_task ON context_memory.call_traces(owner_id, project_id, thread_id, task_id);
