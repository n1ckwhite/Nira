-- Author, issue, virtual date and ordering belong to the immutable audit event.
CREATE TABLE issue_comments (
    event_id INTEGER PRIMARY KEY REFERENCES domain_events(id),
    command_id TEXT NOT NULL UNIQUE CHECK (length(command_id) = 32),
    message TEXT NOT NULL CHECK (length(trim(message)) BETWEEN 1 AND 4000)
);
