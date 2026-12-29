CREATE TABLE issue_blockers (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL,
    issue_id INTEGER NOT NULL,
    reason TEXT NOT NULL CHECK (length(trim(reason)) BETWEEN 1 AND 500),
    opened_date TEXT NOT NULL,
    resolved_date TEXT CHECK (resolved_date >= opened_date),
    FOREIGN KEY (project_id, issue_id) REFERENCES issues(project_id, id)
);
CREATE INDEX blockers_history ON issue_blockers(project_id, issue_id, opened_date);
CREATE UNIQUE INDEX blockers_open ON issue_blockers(issue_id) WHERE resolved_date IS NULL;
