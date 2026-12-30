CREATE TABLE gantt_baselines (
    project_id INTEGER NOT NULL REFERENCES projects(id),
    revision INTEGER NOT NULL CHECK (revision > 0),
    event_id INTEGER NOT NULL UNIQUE REFERENCES domain_events(id),
    PRIMARY KEY (project_id, revision)
);

CREATE TABLE gantt_items (
    project_id INTEGER NOT NULL,
    revision INTEGER NOT NULL,
    issue_id INTEGER NOT NULL,
    start TEXT NOT NULL,
    finish TEXT NOT NULL CHECK (finish >= start),
    milestone INTEGER NOT NULL CHECK (milestone IN (0,1)),
    critical INTEGER NOT NULL CHECK (critical IN (0,1)),
    PRIMARY KEY (project_id, revision, issue_id),
    FOREIGN KEY (project_id, revision) REFERENCES gantt_baselines(project_id, revision),
    FOREIGN KEY (project_id, issue_id) REFERENCES issues(project_id, id)
);

CREATE TABLE gantt_links (
    project_id INTEGER NOT NULL,
    revision INTEGER NOT NULL,
    predecessor INTEGER NOT NULL,
    successor INTEGER NOT NULL CHECK (successor <> predecessor),
    lag INTEGER NOT NULL CHECK (lag >= 0),
    critical INTEGER NOT NULL CHECK (critical IN (0,1)),
    PRIMARY KEY (project_id, revision, predecessor, successor),
    FOREIGN KEY (project_id, revision, predecessor) REFERENCES gantt_items(project_id, revision, issue_id),
    FOREIGN KEY (project_id, revision, successor) REFERENCES gantt_items(project_id, revision, issue_id)
);
