CREATE TABLE smart_goals (
    project_id INTEGER NOT NULL REFERENCES projects(id),
    version INTEGER NOT NULL CHECK(version > 0),
    specific TEXT NOT NULL CHECK(length(trim(specific)) > 0),
    measurable TEXT NOT NULL CHECK(length(trim(measurable)) > 0),
    achievable TEXT NOT NULL CHECK(length(trim(achievable)) > 0),
    relevant TEXT NOT NULL CHECK(length(trim(relevant)) > 0),
    due TEXT NOT NULL CHECK(date(due) IS due),
    PRIMARY KEY(project_id, version)
);

CREATE TABLE requirements (
    project_id INTEGER NOT NULL REFERENCES projects(id),
    number INTEGER NOT NULL CHECK(number > 0),
    PRIMARY KEY(project_id, number)
);

CREATE TABLE requirement_versions (
    project_id INTEGER NOT NULL,
    number INTEGER NOT NULL,
    revision INTEGER NOT NULL CHECK(revision > 0),
    kind TEXT NOT NULL CHECK(kind IN ('ФТ','НФТ','Бизнес','User Story')),
    statement TEXT NOT NULL CHECK(length(trim(statement)) > 0),
    criteria TEXT NOT NULL CHECK(length(trim(criteria)) > 0),
    created_on TEXT NOT NULL,
    approved_on TEXT CHECK(approved_on >= created_on),
    PRIMARY KEY(project_id, number, revision),
    FOREIGN KEY(project_id, number) REFERENCES requirements(project_id, number)
);

CREATE TABLE requirement_issue_links (
    project_id INTEGER NOT NULL,
    number INTEGER NOT NULL,
    revision INTEGER NOT NULL,
    issue_id INTEGER NOT NULL,
    PRIMARY KEY(project_id, number, revision, issue_id),
    FOREIGN KEY(project_id, number, revision) REFERENCES requirement_versions(project_id, number, revision),
    FOREIGN KEY(project_id, issue_id) REFERENCES issues(project_id, id)
);
CREATE INDEX requirement_links_issue ON requirement_issue_links(issue_id, project_id);
