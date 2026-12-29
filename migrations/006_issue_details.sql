ALTER TABLE issues ADD COLUMN acceptance_criteria TEXT NOT NULL DEFAULT '';
ALTER TABLE issues ADD COLUMN labels TEXT NOT NULL DEFAULT '';
ALTER TABLE issues ADD COLUMN start_date TEXT;
ALTER TABLE issues ADD COLUMN due_date TEXT CHECK (due_date >= start_date);
ALTER TABLE issues ADD COLUMN parent_id INTEGER REFERENCES issues(id) CHECK (parent_id <> id);
CREATE INDEX issues_parent ON issues(parent_id);

CREATE TRIGGER issue_parent_scope BEFORE UPDATE OF parent_id, project_id ON issues
WHEN NEW.parent_id IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM issues WHERE id=NEW.parent_id AND project_id=NEW.project_id
)
BEGIN
    SELECT RAISE(ABORT, 'Invalid project parent');
END;

CREATE TABLE issue_dependencies (
    project_id INTEGER NOT NULL,
    successor_id INTEGER NOT NULL,
    predecessor_id INTEGER NOT NULL CHECK (predecessor_id <> successor_id),
    PRIMARY KEY (project_id, successor_id, predecessor_id),
    FOREIGN KEY (project_id, successor_id) REFERENCES issues(project_id, id),
    FOREIGN KEY (project_id, predecessor_id) REFERENCES issues(project_id, id)
);
CREATE INDEX dependencies_predecessor ON issue_dependencies(project_id, predecessor_id);
