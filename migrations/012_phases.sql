CREATE TABLE phase_plans (
    project_id INTEGER PRIMARY KEY REFERENCES projects(id),
    version INTEGER NOT NULL CHECK (version > 0),
    approved_on TEXT
);

CREATE TABLE project_phases (
    project_id INTEGER NOT NULL REFERENCES phase_plans(project_id),
    position INTEGER NOT NULL CHECK (position > 0),
    name TEXT NOT NULL CHECK (length(trim(name)) > 0),
    milestone TEXT NOT NULL CHECK (length(trim(milestone)) > 0),
    criteria TEXT NOT NULL CHECK (length(trim(criteria)) > 0),
    original_due TEXT NOT NULL,
    due TEXT NOT NULL,
    accepted_on TEXT,
    evidence TEXT,
    PRIMARY KEY (project_id, position),
    CHECK ((accepted_on IS NULL) = (evidence IS NULL))
);

CREATE TABLE phase_changes (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL,
    position INTEGER NOT NULL,
    requested_on TEXT NOT NULL,
    reason TEXT NOT NULL CHECK (length(trim(reason)) > 0),
    previous_due TEXT NOT NULL,
    due TEXT NOT NULL CHECK (due <> previous_due),
    decision TEXT CHECK (decision IN ('approve','reject')),
    decided_on TEXT,
    CHECK ((decision IS NULL) = (decided_on IS NULL)),
    FOREIGN KEY (project_id, position) REFERENCES project_phases(project_id, position)
);
CREATE UNIQUE INDEX phase_pending ON phase_changes(project_id, position) WHERE decision IS NULL;
CREATE INDEX phase_history ON phase_changes(project_id, position, id);
