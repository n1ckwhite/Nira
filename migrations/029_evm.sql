CREATE TABLE evm_baselines (
    project_id INTEGER NOT NULL,
    revision INTEGER NOT NULL,
    event_id INTEGER NOT NULL UNIQUE,
    PRIMARY KEY (project_id, revision),
    FOREIGN KEY (project_id, revision) REFERENCES gantt_baselines(project_id, revision),
    FOREIGN KEY (project_id, event_id) REFERENCES domain_events(project_id, id)
);

CREATE TABLE evm_values (
    project_id INTEGER NOT NULL,
    revision INTEGER NOT NULL,
    issue_id INTEGER NOT NULL,
    amount INTEGER NOT NULL CHECK (typeof(amount)='integer' AND amount >= 0),
    PRIMARY KEY (project_id, revision, issue_id),
    FOREIGN KEY (project_id, revision) REFERENCES evm_baselines(project_id, revision),
    FOREIGN KEY (project_id, revision, issue_id) REFERENCES gantt_items(project_id, revision, issue_id)
);
