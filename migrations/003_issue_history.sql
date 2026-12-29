-- A version is the per-issue sequence. Event IDs give the global order.
CREATE UNIQUE INDEX events_issue_identity ON domain_events(issue_id, id, virtual_date);

CREATE TABLE issue_change_history (
    event_id INTEGER PRIMARY KEY,
    issue_id INTEGER NOT NULL,
    virtual_date TEXT NOT NULL,
    sequence INTEGER NOT NULL CHECK (sequence > 0),
    old_status TEXT,
    new_status TEXT NOT NULL,
    old_reason TEXT,
    new_reason TEXT,
    UNIQUE (issue_id, sequence),
    FOREIGN KEY (issue_id, event_id, virtual_date)
        REFERENCES domain_events(issue_id, id, virtual_date)
);

CREATE TABLE issue_status_history (
    event_id INTEGER PRIMARY KEY REFERENCES issue_change_history(event_id),
    issue_id INTEGER NOT NULL,
    virtual_date TEXT NOT NULL,
    sequence INTEGER NOT NULL,
    old_status TEXT,
    new_status TEXT NOT NULL CHECK (new_status IS NOT old_status),
    UNIQUE (issue_id, sequence),
    FOREIGN KEY (issue_id, event_id, virtual_date)
        REFERENCES domain_events(issue_id, id, virtual_date)
);

CREATE TRIGGER record_status AFTER INSERT ON issue_change_history
WHEN NEW.old_status IS NOT NEW.new_status
BEGIN
    INSERT INTO issue_status_history(event_id, issue_id, virtual_date, sequence, old_status, new_status)
    VALUES (NEW.event_id, NEW.issue_id, NEW.virtual_date, NEW.sequence, NEW.old_status, NEW.new_status);
END;

-- The same projection handles upgrades and new writes. A blocker stays open
-- only until the next workflow action (unblock or cancellation).
CREATE VIEW issue_workflow_events AS
SELECT e.id AS event_id, e.issue_id, e.virtual_date,
       CASE WHEN e.event_type='issue.created' THEN 1 ELSE json_extract(e.payload,'$.version') END AS sequence,
       json_extract(e.payload,'$.from') AS old_status,
       coalesce(json_extract(e.payload,'$.to'), json_extract(e.payload,'$.state')) AS new_status,
       (SELECT nullif(json_extract(p.payload,'$.reason'),'') FROM domain_events p
        WHERE p.issue_id=e.issue_id AND p.id<e.id
          AND p.event_type IN ('issue.created','issue.moved','issue.blocked','issue.unblocked')
        ORDER BY p.id DESC LIMIT 1) AS old_reason,
       nullif(json_extract(e.payload,'$.reason'),'') AS new_reason
FROM domain_events e
WHERE e.issue_id IS NOT NULL
  AND e.event_type IN ('issue.created','issue.moved','issue.blocked','issue.unblocked');

INSERT INTO issue_change_history SELECT * FROM issue_workflow_events ORDER BY event_id;

CREATE TRIGGER record_issue_change AFTER INSERT ON domain_events
WHEN NEW.issue_id IS NOT NULL
BEGIN
    INSERT INTO issue_change_history SELECT * FROM issue_workflow_events WHERE event_id=NEW.id;
END;
