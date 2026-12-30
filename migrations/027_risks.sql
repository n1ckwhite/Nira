CREATE UNIQUE INDEX membership_identity ON project_members(project_id, joined_event);

CREATE TABLE risks (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES projects(id),
    title TEXT NOT NULL CHECK (length(trim(title)) BETWEEN 1 AND 200),
    probability INTEGER NOT NULL CHECK (typeof(probability)='integer' AND probability BETWEEN 1 AND 5),
    impact INTEGER NOT NULL CHECK (typeof(impact)='integer' AND impact BETWEEN 1 AND 5),
    membership INTEGER NOT NULL,
    strategy TEXT NOT NULL CHECK (strategy IN ('avoid','mitigate','transfer','accept')),
    trigger TEXT NOT NULL CHECK (length(trim(trigger)) BETWEEN 1 AND 1000),
    mitigation TEXT NOT NULL CHECK (length(trim(mitigation)) BETWEEN 1 AND 1000),
    contingency TEXT NOT NULL CHECK (length(trim(contingency)) BETWEEN 1 AND 1000),
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','realised','closed')),
    version INTEGER NOT NULL DEFAULT 1 CHECK (version > 0),
    issue_id INTEGER UNIQUE,
    CHECK ((status='realised') = (issue_id IS NOT NULL)),
    UNIQUE (project_id, id),
    FOREIGN KEY (project_id, membership) REFERENCES project_members(project_id, joined_event),
    FOREIGN KEY (project_id, issue_id) REFERENCES issues(project_id, id)
);
CREATE INDEX risks_members ON risks(project_id, membership);
CREATE TABLE risk_history (
    project_id INTEGER NOT NULL,
    risk_id INTEGER NOT NULL,
    version INTEGER NOT NULL,
    event_id INTEGER NOT NULL UNIQUE,
    status TEXT NOT NULL CHECK (status IN ('open','realised','closed')),
    PRIMARY KEY (project_id, risk_id, version),
    FOREIGN KEY (project_id, risk_id) REFERENCES risks(project_id, id),
    FOREIGN KEY (project_id, event_id) REFERENCES domain_events(project_id, id)
);
