CREATE TABLE simulation_events (
    event_id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES scenario_instances(project_id),
    rule_id TEXT NOT NULL,
    occurrence INTEGER NOT NULL CHECK(occurrence>0),
    day TEXT NOT NULL CHECK(length(day)=10 AND date(day,'+0 days') IS day),
    visibility TEXT NOT NULL CHECK(visibility IN ('visible','hidden')),
    message TEXT NOT NULL,
    issue_id INTEGER,
    resolution TEXT NOT NULL CHECK(resolution IN ('auto','choice','ack','unblock')),
    outcome TEXT,
    resolved_event INTEGER,
    UNIQUE(project_id, rule_id, occurrence),
    UNIQUE(project_id, rule_id, day),
    FOREIGN KEY(project_id,event_id) REFERENCES domain_events(project_id,id),
    FOREIGN KEY(project_id,resolved_event) REFERENCES domain_events(project_id,id),
    FOREIGN KEY(project_id,issue_id) REFERENCES issues(project_id,id),
    CHECK ((resolved_event IS NULL) = (outcome IS NULL)),
    CHECK ((resolution='auto' AND resolved_event IS NOT NULL AND resolved_event=event_id AND outcome='auto')
        OR (resolution!='auto' AND (outcome IS NULL
          OR (resolution='choice' AND outcome IN ('accept','decline'))
          OR (resolution='ack' AND outcome='ack')
          OR (resolution='unblock' AND outcome IN ('unblocked','cancelled')))))
);
CREATE INDEX open_event_blockers ON simulation_events(issue_id)
    WHERE resolution='unblock' AND resolved_event IS NULL;

CREATE TRIGGER resolve_event_blocker AFTER INSERT ON domain_events
WHEN NEW.event_type='issue.unblocked' OR
     (NEW.event_type='issue.moved' AND json_extract(NEW.payload,'$.to')='cancelled')
BEGIN
    UPDATE simulation_events SET resolved_event=NEW.id,
        outcome=CASE WHEN NEW.event_type='issue.unblocked' THEN 'unblocked' ELSE 'cancelled' END
    WHERE issue_id=NEW.issue_id AND resolution='unblock' AND resolved_event IS NULL;
END;
