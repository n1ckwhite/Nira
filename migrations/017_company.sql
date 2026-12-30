CREATE TABLE companies (
    workspace_id INTEGER PRIMARY KEY REFERENCES workspaces(id),
    name TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 120),
    version INTEGER NOT NULL CHECK (version > 0)
);

CREATE TABLE employees (
    id INTEGER PRIMARY KEY,
    workspace_id INTEGER NOT NULL REFERENCES companies(workspace_id),
    name TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 120),
    role TEXT NOT NULL CHECK (role IN ('CEO','CTO','Head PM','Mentor','PO','Product Manager','SM','BA','SA',
                                      'Tech Lead','BE','FE','QA','QA Lead','UX','DevOps','Customer','Stakeholder')),
    seniority TEXT NOT NULL CHECK (length(trim(seniority)) BETWEEN 1 AND 60),
    persona TEXT NOT NULL CHECK (length(persona) <= 1000),
    rate_kopecks INTEGER NOT NULL CHECK (typeof(rate_kopecks)='integer' AND rate_kopecks >= 0),
    productivity INTEGER NOT NULL CHECK (typeof(productivity)='integer' AND productivity BETWEEN 60 AND 140),
    morale INTEGER NOT NULL CHECK (typeof(morale)='integer' AND morale BETWEEN 0 AND 100),
    fatigue INTEGER NOT NULL CHECK (typeof(fatigue)='integer' AND fatigue BETWEEN 50 AND 100),
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0,1)),
    UNIQUE (workspace_id, id)
);

CREATE TABLE employee_skills (
    employee_id INTEGER NOT NULL REFERENCES employees(id),
    skill TEXT NOT NULL CHECK (length(trim(skill)) BETWEEN 1 AND 80),
    PRIMARY KEY (employee_id, skill)
);

CREATE UNIQUE INDEX events_project_identity ON domain_events(project_id, id);
CREATE TABLE project_members (
    workspace_id INTEGER NOT NULL,
    project_id INTEGER NOT NULL,
    employee_id INTEGER NOT NULL,
    joined_event INTEGER PRIMARY KEY,
    left_event INTEGER UNIQUE CHECK (left_event > joined_event),
    FOREIGN KEY (workspace_id, project_id) REFERENCES projects(workspace_id, id),
    FOREIGN KEY (workspace_id, employee_id) REFERENCES employees(workspace_id, id),
    FOREIGN KEY (project_id, joined_event) REFERENCES domain_events(project_id, id),
    FOREIGN KEY (project_id, left_event) REFERENCES domain_events(project_id, id)
);
CREATE UNIQUE INDEX current_members ON project_members(project_id, employee_id) WHERE left_event IS NULL;
CREATE INDEX employee_memberships ON project_members(workspace_id, employee_id, joined_event);
