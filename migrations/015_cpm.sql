CREATE TABLE issue_durations (
    project_id INTEGER NOT NULL,
    issue_id INTEGER NOT NULL,
    days INTEGER NOT NULL CHECK(typeof(days) = 'integer' AND days >= 0),
    PRIMARY KEY(project_id, issue_id),
    FOREIGN KEY(project_id, issue_id) REFERENCES issues(project_id, id)
);

ALTER TABLE issue_dependencies ADD COLUMN kind TEXT NOT NULL DEFAULT 'FS' CHECK(kind = 'FS');
ALTER TABLE issue_dependencies ADD COLUMN lag INTEGER NOT NULL DEFAULT 0 CHECK(typeof(lag) = 'integer' AND lag >= 0);
