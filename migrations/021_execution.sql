CREATE TABLE issue_stages (
    workspace_id INTEGER NOT NULL,
    project_id INTEGER NOT NULL,
    issue_id INTEGER NOT NULL,
    stage TEXT NOT NULL CHECK(stage IN ('in_progress','code_review','qa')),
    employee_id INTEGER NOT NULL,
    effort INTEGER NOT NULL CHECK(typeof(effort)='integer' AND effort>0),
    remaining INTEGER NOT NULL CHECK(typeof(remaining)='integer' AND remaining BETWEEN 0 AND effort),
    context INTEGER NOT NULL CHECK(typeof(context)='integer' AND context BETWEEN 70 AND 100),
    PRIMARY KEY(issue_id,stage),
    FOREIGN KEY(workspace_id,project_id) REFERENCES projects(workspace_id,id),
    FOREIGN KEY(project_id,issue_id) REFERENCES issues(project_id,id),
    FOREIGN KEY(workspace_id,employee_id) REFERENCES employees(workspace_id,id)
);
CREATE INDEX stages_team ON issue_stages(workspace_id,employee_id,project_id);

CREATE TABLE issue_work_logs (
    workspace_id INTEGER NOT NULL,
    issue_id INTEGER NOT NULL,
    stage TEXT NOT NULL,
    employee_id INTEGER NOT NULL,
    day TEXT NOT NULL,
    minutes INTEGER NOT NULL CHECK(typeof(minutes)='integer' AND minutes BETWEEN 1 AND 1440),
    progress INTEGER NOT NULL CHECK(typeof(progress)='integer' AND progress>0),
    rate_kopecks INTEGER NOT NULL CHECK(rate_kopecks>=0),
    cost_kopecks INTEGER NOT NULL CHECK(typeof(cost_kopecks)='integer' AND cost_kopecks>=0),
    event_id INTEGER NOT NULL UNIQUE,
    PRIMARY KEY(issue_id,day),
    FOREIGN KEY(issue_id,stage) REFERENCES issue_stages(issue_id,stage),
    FOREIGN KEY(workspace_id,employee_id) REFERENCES employees(workspace_id,id),
    FOREIGN KEY(workspace_id,event_id) REFERENCES domain_events(workspace_id,id),
    FOREIGN KEY(issue_id,event_id,day) REFERENCES domain_events(issue_id,id,virtual_date)
);
CREATE INDEX work_employee_day ON issue_work_logs(workspace_id,employee_id,day);

CREATE TRIGGER record_work_change AFTER INSERT ON domain_events
WHEN NEW.event_type IN ('issue.work_planned','issue.work_logged')
BEGIN
    INSERT INTO issue_change_history(event_id,issue_id,virtual_date,sequence,
                                     old_status,new_status,old_reason,new_reason)
    SELECT NEW.id,i.id,NEW.virtual_date,i.version,s.code,s.code,b.reason,b.reason
    FROM issues i JOIN workflow_states s ON s.id=i.state_id
    LEFT JOIN issue_blockers b ON b.issue_id=i.id AND b.resolved_date IS NULL
    WHERE i.id=NEW.issue_id;
END;
