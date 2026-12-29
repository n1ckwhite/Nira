-- Until employee profiles exist the only assignable actor is the workspace user.
ALTER TABLE issues ADD COLUMN assignee TEXT CHECK (assignee IS NULL OR assignee='user');
