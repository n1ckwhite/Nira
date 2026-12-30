ALTER TABLE workspaces ADD COLUMN day_index INTEGER NOT NULL DEFAULT 0 CHECK (day_index >= 0);
CREATE UNIQUE INDEX events_workspace_identity ON domain_events(workspace_id,id);

CREATE TABLE simulation_day_runs (
    id INTEGER PRIMARY KEY,
    workspace_id INTEGER NOT NULL REFERENCES workspaces(id),
    command_id TEXT NOT NULL CHECK (length(command_id) BETWEEN 1 AND 128),
    from_day TEXT NOT NULL CHECK (length(from_day)=10 AND date(from_day,'+0 days') IS from_day),
    to_day TEXT NOT NULL CHECK (length(to_day)=10 AND date(to_day,'+0 days') IS to_day AND to_day>from_day),
    state_version INTEGER NOT NULL CHECK (state_version>0),
    rules_version INTEGER NOT NULL CHECK (rules_version>0),
    event_id INTEGER NOT NULL UNIQUE,
    FOREIGN KEY (workspace_id,event_id) REFERENCES domain_events(workspace_id,id),
    UNIQUE (workspace_id,from_day),
    UNIQUE (workspace_id,command_id)
);

CREATE TABLE simulation_daily_snapshots (
    run_id INTEGER PRIMARY KEY REFERENCES simulation_day_runs(id),
    definition_version INTEGER NOT NULL CHECK (definition_version>0),
    payload TEXT NOT NULL CHECK (json_valid(payload))
);
