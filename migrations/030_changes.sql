CREATE TABLE stakeholders (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES projects(id),
    name TEXT NOT NULL CHECK(length(trim(name))>0),
    role TEXT NOT NULL CHECK(length(trim(role))>0),
    influence INTEGER NOT NULL CHECK(influence BETWEEN 1 AND 5),
    interest INTEGER NOT NULL CHECK(interest BETWEEN 1 AND 5),
    approval TEXT NOT NULL CHECK(approval IN ('yes','no')),
    channel TEXT NOT NULL CHECK(length(trim(channel))>0),
    cadence TEXT NOT NULL CHECK(length(trim(cadence))>0),
    event_id INTEGER NOT NULL UNIQUE,
    UNIQUE(project_id,id),
    UNIQUE(project_id,name),
    FOREIGN KEY(project_id,event_id) REFERENCES domain_events(project_id,id)
);

CREATE TABLE change_requests (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES projects(id),
    requester INTEGER NOT NULL,
    approver INTEGER NOT NULL,
    title TEXT NOT NULL CHECK(length(trim(title))>0),
    reason TEXT NOT NULL CHECK(length(trim(reason))>0),
    scope TEXT NOT NULL CHECK(length(trim(scope))>0),
    impact TEXT NOT NULL CHECK(length(trim(impact))>0),
    requirement INTEGER,
    revision INTEGER,
    baseline INTEGER,
    event_id INTEGER NOT NULL UNIQUE,
    UNIQUE(project_id,id),
    CHECK((requirement IS NULL) = (revision IS NULL)),
    FOREIGN KEY(project_id,requester) REFERENCES stakeholders(project_id,id),
    FOREIGN KEY(project_id,approver) REFERENCES stakeholders(project_id,id),
    FOREIGN KEY(project_id,requirement,revision) REFERENCES requirement_versions(project_id,number,revision),
    FOREIGN KEY(project_id,baseline) REFERENCES gantt_baselines(project_id,revision),
    FOREIGN KEY(project_id,event_id) REFERENCES domain_events(project_id,id)
);

CREATE TABLE change_decisions (
    project_id INTEGER NOT NULL,
    request_id INTEGER PRIMARY KEY,
    outcome TEXT NOT NULL CHECK(outcome IN ('approved','rejected')),
    rationale TEXT NOT NULL CHECK(length(trim(rationale))>0),
    baseline INTEGER,
    issue_id INTEGER UNIQUE,
    event_id INTEGER NOT NULL UNIQUE,
    CHECK((outcome='approved') = (issue_id IS NOT NULL)),
    FOREIGN KEY(project_id,request_id) REFERENCES change_requests(project_id,id),
    FOREIGN KEY(project_id,issue_id) REFERENCES issues(project_id,id),
    FOREIGN KEY(project_id,baseline) REFERENCES gantt_baselines(project_id,revision),
    FOREIGN KEY(project_id,event_id) REFERENCES domain_events(project_id,id)
);

CREATE TABLE change_contacts (
    project_id INTEGER NOT NULL,
    request_id INTEGER NOT NULL,
    stakeholder INTEGER NOT NULL,
    summary TEXT NOT NULL CHECK(length(trim(summary))>0),
    event_id INTEGER PRIMARY KEY,
    FOREIGN KEY(project_id,request_id) REFERENCES change_requests(project_id,id),
    FOREIGN KEY(project_id,stakeholder) REFERENCES stakeholders(project_id,id),
    FOREIGN KEY(project_id,event_id) REFERENCES domain_events(project_id,id)
);
CREATE INDEX contacts_by_project ON change_contacts(project_id,request_id,event_id);
