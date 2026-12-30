CREATE TABLE scenarios (
    id INTEGER PRIMARY KEY,
    schema_version INTEGER NOT NULL CHECK (schema_version > 0),
    template_json TEXT NOT NULL UNIQUE CHECK (length(template_json) BETWEEN 1 AND 65536)
);

CREATE TABLE scenario_instances (
    id INTEGER PRIMARY KEY,
    workspace_id INTEGER NOT NULL,
    project_id INTEGER NOT NULL UNIQUE,
    scenario_id INTEGER NOT NULL REFERENCES scenarios(id),
    seed INTEGER NOT NULL CHECK (typeof(seed)='integer' AND seed >= 0),
    start_day TEXT NOT NULL CHECK (length(start_day)=10 AND date(start_day,'+0 days') IS start_day),
    event_id INTEGER NOT NULL UNIQUE,
    FOREIGN KEY (workspace_id,project_id) REFERENCES projects(workspace_id,id),
    FOREIGN KEY (project_id,event_id) REFERENCES domain_events(project_id,id)
);
CREATE INDEX instances_by_scenario ON scenario_instances(scenario_id);
