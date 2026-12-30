CREATE TABLE llm_requests (
    workspace_id INTEGER NOT NULL REFERENCES workspaces(id),
    request_id TEXT NOT NULL CHECK(length(request_id)=32 AND request_id NOT GLOB '*[^0-9a-f]*'),
    provider TEXT NOT NULL CHECK(provider IN ('fake','openrouter')),
    context_hash TEXT NOT NULL CHECK(length(context_hash)=64),
    request_json TEXT NOT NULL CHECK(length(CAST(request_json AS BLOB)) BETWEEN 1 AND 32768),
    attempt INTEGER NOT NULL DEFAULT 1 CHECK(attempt>0),
    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','succeeded','failed')),
    result_json TEXT,
    started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    finished_at TEXT,
    PRIMARY KEY(workspace_id,request_id),
    CHECK((status='pending') = (result_json IS NULL)),
    CHECK((status='pending') = (finished_at IS NULL))
);
CREATE INDEX llm_pending ON llm_requests(workspace_id,started_at) WHERE status='pending';
