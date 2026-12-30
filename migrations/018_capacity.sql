CREATE TABLE calendar_days (
    workspace_id INTEGER NOT NULL REFERENCES companies(workspace_id),
    day TEXT NOT NULL CHECK (date(day, '+0 days') IS day AND length(day)=10),
    minutes INTEGER NOT NULL CHECK (typeof(minutes)='integer' AND minutes BETWEEN 0 AND 1440),
    PRIMARY KEY (workspace_id, day)
);

CREATE TABLE capacity_entries (
    workspace_id INTEGER NOT NULL,
    employee_id INTEGER NOT NULL,
    day TEXT NOT NULL CHECK (date(day, '+0 days') IS day AND length(day)=10),
    kind TEXT NOT NULL CHECK (kind IN ('vacation','sick','other','overtime','meeting','allocation')),
    project_id INTEGER,
    start_minute INTEGER NOT NULL CHECK (typeof(start_minute)='integer' AND start_minute >= 0),
    minutes INTEGER NOT NULL CHECK (typeof(minutes)='integer' AND minutes BETWEEN 1 AND 1440),
    CHECK ((kind IN ('meeting','allocation')) = (project_id IS NOT NULL)),
    CHECK (kind='meeting' OR start_minute=0),
    CHECK (start_minute + minutes <= 1440),
    FOREIGN KEY (workspace_id,employee_id) REFERENCES employees(workspace_id,id),
    FOREIGN KEY (workspace_id,project_id) REFERENCES projects(workspace_id,id)
);
CREATE UNIQUE INDEX capacity_slot ON capacity_entries
    (workspace_id, employee_id, day, kind, ifnull(project_id,0), start_minute);
CREATE INDEX capacity_day ON capacity_entries(workspace_id,day,employee_id);
