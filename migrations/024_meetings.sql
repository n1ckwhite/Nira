-- A NULL dm_employee_id denotes a group conversation. Preserve DM keys and cursors.
ALTER TABLE conversations RENAME TO old_conversations;
ALTER TABLE conversation_participants RENAME TO old_conversation_participants;
ALTER TABLE messages RENAME TO old_messages;
CREATE TABLE conversations (
    id INTEGER PRIMARY KEY,
    workspace_id INTEGER NOT NULL,
    project_id INTEGER NOT NULL,
    dm_employee_id INTEGER,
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


INSERT INTO conversations SELECT * FROM old_conversations;
INSERT INTO conversation_participants SELECT * FROM old_conversation_participants;
INSERT INTO messages SELECT * FROM old_messages;
DROP TABLE old_messages;
DROP TABLE old_conversation_participants;
DROP TABLE old_conversations;

CREATE TABLE meetings (
    id INTEGER PRIMARY KEY,
    workspace_id INTEGER NOT NULL,
    project_id INTEGER NOT NULL,
    title TEXT NOT NULL CHECK(length(title) BETWEEN 1 AND 160),
    agenda TEXT NOT NULL CHECK(length(agenda) BETWEEN 1 AND 4000),
    day TEXT NOT NULL CHECK(date(day,'+0 days') IS day AND length(day)=10),
    start_minute INTEGER NOT NULL CHECK(start_minute>=0),
    minutes INTEGER NOT NULL CHECK(minutes>0 AND start_minute+minutes<=1440),
    state TEXT NOT NULL DEFAULT 'open' CHECK(state IN ('open','closed','cancelled')),
    minutes_text TEXT NOT NULL DEFAULT '',
    decisions TEXT NOT NULL DEFAULT '',
    version INTEGER NOT NULL DEFAULT 1 CHECK(version>0),
    FOREIGN KEY(workspace_id,project_id,id) REFERENCES conversations(workspace_id,project_id,id),
    CHECK((state='closed') = (length(minutes_text)>0))
);
CREATE INDEX meeting_schedule ON meetings(workspace_id,day,start_minute);
ALTER TABLE capacity_entries ADD COLUMN meeting_id INTEGER REFERENCES meetings(id);
CREATE UNIQUE INDEX meeting_attendance ON capacity_entries(meeting_id,employee_id) WHERE meeting_id IS NOT NULL;

CREATE TABLE action_items (
    id INTEGER PRIMARY KEY,
    meeting_id INTEGER NOT NULL REFERENCES meetings(id),
    summary TEXT NOT NULL CHECK(length(summary) BETWEEN 1 AND 500),
    owner INTEGER NOT NULL,
    due TEXT NOT NULL CHECK(date(due,'+0 days') IS due AND length(due)=10),
    status TEXT NOT NULL DEFAULT 'proposed' CHECK(status IN ('proposed','confirmed','rejected','done')),
    FOREIGN KEY(meeting_id,owner) REFERENCES conversation_participants(conversation_id,speaker)
);
CREATE INDEX meeting_actions ON action_items(meeting_id,id);

CREATE TRIGGER meeting_requires_group BEFORE INSERT ON meetings
WHEN EXISTS (SELECT 1 FROM conversations WHERE id=NEW.id AND dm_employee_id IS NOT NULL)
BEGIN
    SELECT RAISE(ABORT,'Meeting requires a group conversation');
END;

CREATE TRIGGER meeting_slot_scope BEFORE INSERT ON capacity_entries
WHEN NEW.meeting_id IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM meetings m JOIN conversation_participants cp ON cp.conversation_id=m.id
    WHERE m.id=NEW.meeting_id AND m.workspace_id=NEW.workspace_id AND m.project_id=NEW.project_id
      AND m.state='open' AND NEW.kind='meeting' AND cp.employee_id=NEW.employee_id
      AND m.day=NEW.day AND m.start_minute=NEW.start_minute AND m.minutes=NEW.minutes
)
BEGIN
    SELECT RAISE(ABORT,'Invalid meeting reservation');
END;
