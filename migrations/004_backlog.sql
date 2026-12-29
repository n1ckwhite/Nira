ALTER TABLE issues ADD COLUMN sp INTEGER CHECK (sp IS NULL OR (typeof(sp)='integer' AND sp>=0));
ALTER TABLE issues ADD COLUMN planned_minutes INTEGER
    CHECK (planned_minutes IS NULL OR (typeof(planned_minutes)='integer' AND planned_minutes>=0));
ALTER TABLE issues ADD COLUMN epic_id INTEGER REFERENCES issues(id)
    CHECK (epic_id IS NULL OR (type <> 'Epic' AND epic_id <> id));

CREATE UNIQUE INDEX issues_project_rank ON issues(project_id, rank);
CREATE INDEX issues_epic ON issues(epic_id);

CREATE TRIGGER validate_epic_insert BEFORE INSERT ON issues
WHEN NEW.epic_id IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM issues WHERE id=NEW.epic_id AND project_id=NEW.project_id AND type='Epic'
)
BEGIN
    SELECT RAISE(ABORT, 'Invalid project epic');
END;

CREATE TRIGGER validate_epic_update BEFORE UPDATE OF epic_id, project_id, type ON issues
WHEN (NEW.epic_id IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM issues WHERE id=NEW.epic_id AND project_id=NEW.project_id AND type='Epic'
)) OR ((NEW.type<>'Epic' OR NEW.project_id<>OLD.project_id)
       AND EXISTS (SELECT 1 FROM issues WHERE epic_id=OLD.id))
BEGIN
    SELECT RAISE(ABORT, 'Invalid project epic');
END;

-- Refinement changes the issue version without moving it through the workflow.
CREATE TRIGGER record_backlog_change AFTER INSERT ON domain_events
WHEN NEW.event_type='issue.refined'
BEGIN
    INSERT INTO issue_change_history(event_id, issue_id, virtual_date, sequence,
                                     old_status, new_status, old_reason, new_reason)
    VALUES (NEW.id, NEW.issue_id, NEW.virtual_date, json_extract(NEW.payload,'$.version'),
            json_extract(NEW.payload,'$.state'), json_extract(NEW.payload,'$.state'),
            json_extract(NEW.payload,'$.reason'), json_extract(NEW.payload,'$.reason'));
END;
