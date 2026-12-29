CREATE TABLE workspaces (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL CHECK (length(trim(name)) > 0),
    virtual_date TEXT,
    state_version INTEGER NOT NULL DEFAULT 1 CHECK (state_version > 0)
);

CREATE TABLE projects (
    id INTEGER PRIMARY KEY,
    workspace_id INTEGER NOT NULL REFERENCES workspaces(id),
    key TEXT NOT NULL COLLATE NOCASE CHECK (length(trim(key)) > 0),
    name TEXT NOT NULL CHECK (length(trim(name)) > 0),
    methodology TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'Draft' CHECK (state IN
        ('Draft', 'Planning', 'Active', 'On Hold', 'Completed', 'Cancelled', 'Archived')),
    goal TEXT NOT NULL DEFAULT '',
    start_date TEXT,
    end_date TEXT,
    version INTEGER NOT NULL DEFAULT 1 CHECK (version > 0),
    CHECK (start_date <= end_date),
    UNIQUE (workspace_id, key),
    UNIQUE (workspace_id, id)
);

-- A NULL project identifies the template. Issues can only use project-owned copies.
CREATE TABLE workflows (
    id INTEGER PRIMARY KEY,
    project_id INTEGER UNIQUE REFERENCES projects(id),
    name TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1 CHECK (version > 0),
    UNIQUE (project_id, id)
);

CREATE TABLE workflow_states (
    id INTEGER PRIMARY KEY,
    workflow_id INTEGER NOT NULL REFERENCES workflows(id),
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('pending', 'active', 'done', 'cancelled')),
    position INTEGER NOT NULL CHECK (position >= 0),
    UNIQUE (workflow_id, code),
    UNIQUE (workflow_id, position),
    UNIQUE (workflow_id, id)
);

CREATE TABLE workflow_transitions (
    id INTEGER PRIMARY KEY,
    workflow_id INTEGER NOT NULL,
    from_state_id INTEGER NOT NULL,
    to_state_id INTEGER NOT NULL,
    CHECK (from_state_id <> to_state_id),
    UNIQUE (workflow_id, from_state_id, to_state_id),
    FOREIGN KEY (workflow_id, from_state_id) REFERENCES workflow_states(workflow_id, id),
    FOREIGN KEY (workflow_id, to_state_id) REFERENCES workflow_states(workflow_id, id)
);

INSERT INTO workflows(id, project_id, name) VALUES (1, NULL, 'Default');
INSERT INTO workflow_states(id, workflow_id, code, name, category, position) VALUES
    (1, 1, 'backlog', 'Backlog', 'pending', 0),
    (2, 1, 'todo', 'To Do', 'pending', 1),
    (3, 1, 'in_progress', 'In Progress', 'active', 2),
    (4, 1, 'code_review', 'Code Review', 'active', 3),
    (5, 1, 'qa', 'QA', 'active', 4),
    (6, 1, 'done', 'Done', 'done', 5),
    (7, 1, 'cancelled', 'Cancelled', 'cancelled', 6);

INSERT INTO workflow_transitions(workflow_id, from_state_id, to_state_id) VALUES
    (1, 1, 2), (1, 2, 3), (1, 3, 4), (1, 4, 5), (1, 5, 6),
    (1, 2, 1), (1, 4, 3), (1, 5, 3), (1, 6, 3),
    (1, 1, 7), (1, 2, 7), (1, 3, 7), (1, 4, 7), (1, 5, 7);

CREATE TABLE issues (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL,
    number INTEGER NOT NULL CHECK (typeof(number) = 'integer' AND number > 0),
    workflow_id INTEGER NOT NULL,
    state_id INTEGER NOT NULL,
    title TEXT NOT NULL CHECK (length(trim(title)) > 0),
    description TEXT NOT NULL DEFAULT '',
    type TEXT NOT NULL CHECK (type IN ('Epic', 'Story', 'Task', 'Subtask', 'Bug', 'Spike')),
    priority TEXT NOT NULL,
    rank INTEGER NOT NULL,
    version INTEGER NOT NULL DEFAULT 1 CHECK (version > 0),
    UNIQUE (project_id, number),
    UNIQUE (project_id, id),
    FOREIGN KEY (project_id, workflow_id) REFERENCES workflows(project_id, id),
    FOREIGN KEY (workflow_id, state_id) REFERENCES workflow_states(workflow_id, id)
);
CREATE INDEX issues_board ON issues(project_id, state_id, rank);

CREATE TABLE domain_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id INTEGER NOT NULL REFERENCES workspaces(id),
    project_id INTEGER,
    issue_id INTEGER,
    actor TEXT NOT NULL,
    event_type TEXT NOT NULL,
    payload TEXT NOT NULL,
    virtual_date TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    CHECK (issue_id IS NULL OR project_id IS NOT NULL),
    FOREIGN KEY (workspace_id, project_id) REFERENCES projects(workspace_id, id),
    FOREIGN KEY (project_id, issue_id) REFERENCES issues(project_id, id)
);
CREATE INDEX events_workspace_day ON domain_events(workspace_id, virtual_date, id);
CREATE INDEX events_issue_sequence ON domain_events(issue_id, id);
