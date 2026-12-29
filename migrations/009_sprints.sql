CREATE TABLE sprints (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES projects(id),
    goal TEXT NOT NULL CHECK(length(trim(goal)) BETWEEN 1 AND 500),
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL CHECK(end_date > start_date),
    state TEXT NOT NULL DEFAULT 'planned' CHECK(state IN ('planned','active','closed')),
    version INTEGER NOT NULL DEFAULT 1 CHECK(version > 0),
    baseline_sp INTEGER CHECK(baseline_sp >= 0),
    start_event INTEGER UNIQUE REFERENCES domain_events(id),
    close_event INTEGER UNIQUE REFERENCES domain_events(id),
    UNIQUE(project_id,id),
    CHECK((state='planned') = (start_event IS NULL)),
    CHECK((state='closed') = (close_event IS NOT NULL))
);
CREATE UNIQUE INDEX one_active_sprint ON sprints(project_id) WHERE state='active';
ALTER TABLE issues ADD COLUMN sprint_id INTEGER REFERENCES sprints(id);
CREATE INDEX sprint_members ON issues(sprint_id);
CREATE TRIGGER validate_sprint_update BEFORE UPDATE OF sprint_id,project_id ON issues
WHEN NEW.sprint_id IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM sprints WHERE id=NEW.sprint_id AND project_id=NEW.project_id AND state!='closed'
)
BEGIN
    SELECT RAISE(ABORT,'Invalid sprint');
END;
CREATE TRIGGER validate_sprint_insert BEFORE INSERT ON issues
WHEN NEW.sprint_id IS NOT NULL
BEGIN
    SELECT RAISE(ABORT,'Assign after issue creation');
END;

CREATE TABLE sprint_scope_history (
    event_id INTEGER PRIMARY KEY REFERENCES issue_change_history(event_id),
    project_id INTEGER NOT NULL,
    sprint_id INTEGER NOT NULL,
    issue_id INTEGER NOT NULL,
    action TEXT NOT NULL CHECK(action IN ('add','remove','reestimate')),
    old_sp INTEGER,
    new_sp INTEGER,
    FOREIGN KEY(project_id,sprint_id) REFERENCES sprints(project_id,id),
    FOREIGN KEY(project_id,issue_id) REFERENCES issues(project_id,id)
);
CREATE INDEX sprint_changes ON sprint_scope_history(sprint_id,issue_id,event_id);
CREATE TABLE sprint_snapshots (
    project_id INTEGER NOT NULL,
    sprint_id INTEGER NOT NULL,
    issue_id INTEGER NOT NULL,
    status TEXT NOT NULL,
    sp INTEGER,
    credit INTEGER CHECK(credit IS NULL OR (status='done' AND sp IS NOT NULL AND credit=sp)),
    PRIMARY KEY(sprint_id,issue_id),
    FOREIGN KEY(project_id,sprint_id) REFERENCES sprints(project_id,id),
    FOREIGN KEY(project_id,issue_id) REFERENCES issues(project_id,id)
);
CREATE UNIQUE INDEX first_credit ON sprint_snapshots(issue_id) WHERE credit IS NOT NULL;
CREATE TRIGGER freeze_snapshot BEFORE UPDATE ON sprint_snapshots
BEGIN
    SELECT RAISE(ABORT,'Immutable snapshot');
END;
CREATE TRIGGER retain_snapshot BEFORE DELETE ON sprint_snapshots
BEGIN
    SELECT RAISE(ABORT,'Immutable snapshot');
END;
CREATE TRIGGER freeze_closed BEFORE UPDATE ON sprints WHEN OLD.state='closed'
BEGIN
    SELECT RAISE(ABORT,'Closed sprint');
END;
CREATE TRIGGER require_active_snapshot BEFORE INSERT ON sprint_snapshots
WHEN NOT EXISTS (
    SELECT 1 FROM sprints s JOIN issues i ON i.sprint_id=s.id
    WHERE s.id=NEW.sprint_id AND s.state='active' AND i.id=NEW.issue_id
)
BEGIN
    SELECT RAISE(ABORT,'Snapshot outside active sprint');
END;
CREATE TRIGGER require_open_scope BEFORE INSERT ON sprint_scope_history
WHEN EXISTS (SELECT 1 FROM sprints WHERE id=NEW.sprint_id AND state='closed')
BEGIN
    SELECT RAISE(ABORT,'Closed sprint');
END;
CREATE TRIGGER freeze_scope BEFORE UPDATE ON sprint_scope_history
BEGIN
    SELECT RAISE(ABORT,'Immutable sprint history');
END;
CREATE TRIGGER retain_scope BEFORE DELETE ON sprint_scope_history
BEGIN
    SELECT RAISE(ABORT,'Immutable sprint history');
END;
