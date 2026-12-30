CREATE TABLE conversations (
    id INTEGER PRIMARY KEY,
    workspace_id INTEGER NOT NULL,
    project_id INTEGER NOT NULL,
    dm_employee_id INTEGER NOT NULL,
    read_through INTEGER NOT NULL DEFAULT 0 CHECK(read_through >= 0),
    UNIQUE(project_id, dm_employee_id),
    UNIQUE(workspace_id, project_id, id),
    FOREIGN KEY(workspace_id, project_id) REFERENCES projects(workspace_id, id),
    FOREIGN KEY(workspace_id, dm_employee_id) REFERENCES employees(workspace_id, id)
);

CREATE TABLE conversation_participants (
    workspace_id INTEGER NOT NULL,
    project_id INTEGER NOT NULL,
    conversation_id INTEGER NOT NULL,
    speaker INTEGER NOT NULL,
    employee_id INTEGER,
    PRIMARY KEY(conversation_id, speaker),
    CHECK((employee_id IS NULL AND speaker=0) OR
          (employee_id IS NOT NULL AND employee_id>0 AND speaker=employee_id)),
    FOREIGN KEY(workspace_id, project_id, conversation_id) REFERENCES conversations(workspace_id, project_id, id),
    FOREIGN KEY(workspace_id, employee_id) REFERENCES employees(workspace_id, id)
);

CREATE TABLE messages (
    event_id INTEGER PRIMARY KEY,
    workspace_id INTEGER NOT NULL,
    project_id INTEGER NOT NULL,
    conversation_id INTEGER NOT NULL,
    seq INTEGER NOT NULL CHECK(seq>0),
    speaker INTEGER NOT NULL,
    body TEXT NOT NULL CHECK(length(trim(body)) BETWEEN 1 AND 4000),
    command_id TEXT NOT NULL CHECK(length(command_id)=32),
    UNIQUE(conversation_id, seq),
    UNIQUE(workspace_id, command_id),
    FOREIGN KEY(workspace_id, project_id, conversation_id) REFERENCES conversations(workspace_id, project_id, id),
    FOREIGN KEY(conversation_id, speaker) REFERENCES conversation_participants(conversation_id, speaker),
    FOREIGN KEY(project_id, event_id) REFERENCES domain_events(project_id, id)
);

CREATE TABLE notification_reads (
    event_id INTEGER PRIMARY KEY REFERENCES simulation_events(event_id),
    read_event INTEGER NOT NULL UNIQUE REFERENCES domain_events(id)
);
