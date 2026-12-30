CREATE TABLE budgets (
    project_id INTEGER NOT NULL REFERENCES projects(id),
    version INTEGER NOT NULL CHECK(version >= 2),
    approved INTEGER NOT NULL CHECK(typeof(approved)='integer' AND approved>=0),
    planned INTEGER NOT NULL CHECK(typeof(planned)='integer' AND planned>=0),
    forecast INTEGER CHECK(forecast IS NULL OR (typeof(forecast)='integer' AND forecast>=0)),
    event_id INTEGER NOT NULL UNIQUE,
    PRIMARY KEY(project_id,version),
    FOREIGN KEY(project_id,event_id) REFERENCES domain_events(project_id,id)
);

CREATE TABLE expenses (
    project_id INTEGER NOT NULL REFERENCES projects(id),
    source TEXT NOT NULL CHECK(length(trim(source)) BETWEEN 1 AND 100),
    category TEXT NOT NULL CHECK(category IN ('services','equipment','licenses','other')),
    amount INTEGER NOT NULL CHECK(typeof(amount)='integer' AND amount>0),
    details TEXT NOT NULL CHECK(length(trim(details)) BETWEEN 1 AND 500),
    event_id INTEGER NOT NULL UNIQUE,
    PRIMARY KEY(project_id,source),
    FOREIGN KEY(project_id,event_id) REFERENCES domain_events(project_id,id)
);
