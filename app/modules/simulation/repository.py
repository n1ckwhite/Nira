import json


def save_instance(db, workspace, pid, scenario, raw, day, event):
    db.execute("""INSERT INTO scenarios(schema_version,template_json)
                  VALUES (?,?) ON CONFLICT(template_json) DO NOTHING""", (scenario.schema_version, raw))
    db.execute("""INSERT INTO scenario_instances(workspace_id,project_id,scenario_id,seed,start_day,event_id)
                  SELECT ?,?,id,?,?,? FROM scenarios WHERE template_json=?""",
               (workspace, pid, scenario.seed, day, event, raw))


def previous_run(db, workspace, command_id):
    return db.execute("""SELECT id AS run_id,workspace_id,command_id,from_day,to_day,
                                state_version,rules_version,event_id
                         FROM simulation_day_runs WHERE workspace_id=? AND command_id=?""",
                      (workspace, command_id)).fetchone()


def workspace_state(db, workspace):
    return db.execute("SELECT virtual_date,state_version FROM workspaces WHERE id=?", (workspace,)).fetchone()


def project_snapshot(db, workspace):
    projects = {}
    for row in db.execute("""SELECT p.id,p.state,w.id AS workflow_id,w.version AS workflow_version
                             FROM projects p JOIN workflows w ON w.project_id=p.id
                             WHERE p.workspace_id=? ORDER BY p.id""", (workspace,)):
        projects[row["id"]] = dict(row, issues=[], buckets=dict(pending=0, active=0, done=0, cancelled=0))
    for row in db.execute("""SELECT i.project_id,i.id,i.type,i.epic_id,i.sprint_id,i.state_id,
                                    s.code,s.category,i.sp,i.planned_minutes
                             FROM issues i JOIN projects p ON p.id=i.project_id
                             JOIN workflow_states s ON s.id=i.state_id
                             WHERE p.workspace_id=? ORDER BY i.project_id,i.id""", (workspace,)):
        project = projects[row["project_id"]]
        project["issues"].append(dict(row))
        project["buckets"][row["category"]] += 1
    return list(projects.values())


def record_day(db, workspace, key, day, following, version, rules, snapshot):
    payload = dict(command_id=key, to_day=following, state_version=version, rules_version=rules)
    event = db.execute("""INSERT INTO domain_events(workspace_id,actor,event_type,payload,virtual_date)
                          VALUES (?,'user','simulation.day_closed',?,?)""",
                       (workspace, json.dumps(payload), day)).lastrowid
    run = db.execute("""INSERT INTO simulation_day_runs
                        (workspace_id,command_id,from_day,to_day,state_version,rules_version,event_id)
                        VALUES (?,?,?,?,?,?,?)""", (workspace, key, day, following, version, rules, event)).lastrowid
    db.execute("""INSERT INTO simulation_daily_snapshots(run_id,definition_version,payload)
                  VALUES (?,2,?)""", (run, json.dumps(snapshot, separators=(",", ":"))))
    db.execute("""UPDATE workspaces SET virtual_date=?,state_version=?,day_index=day_index+1
                  WHERE id=?""", (following, version, workspace))


def has_calendar(db):
    return db.execute("SELECT 1 FROM schema_migrations WHERE version=18").fetchone() is not None


def visible_events(db, workspace, *, recent=None):
    # The projects overview remains readable during upgrades from earlier schemas.
    if not db.execute("SELECT 1 FROM schema_migrations WHERE version=22").fetchone():
        return []
    rows = db.execute("""
        SELECT s.event_id,s.day,s.message,s.project_id,p.key,s.resolution,s.outcome,i.number
        FROM simulation_events s JOIN projects p ON p.id=s.project_id
        LEFT JOIN issues i ON i.id=s.issue_id
        JOIN workspaces w ON w.id=p.workspace_id
        WHERE p.workspace_id=? AND s.visibility='visible' AND s.day<=w.virtual_date
        ORDER BY s.resolved_event IS NOT NULL, s.resolved_event DESC, s.event_id DESC
    """, (workspace,))
    events = []
    for row in rows:
        if row["outcome"] and recent is not None:
            if recent == 0:
                break
            recent -= 1
        events.append(dict(row))
    return events


def recent_moves(db, workspace, day):
    return [dict(row) for row in db.execute("""
        SELECT e.virtual_date AS day,p.key,i.project_id,i.number,s.name AS state
        FROM domain_events e JOIN issues i ON i.id=e.issue_id
        JOIN projects p ON p.id=i.project_id
        JOIN workflow_states s ON s.workflow_id=i.workflow_id AND s.code=json_extract(e.payload,'$.to')
        WHERE e.workspace_id=? AND e.actor='simulation' AND e.event_type='issue.moved'
          AND e.virtual_date<=?
        ORDER BY e.id DESC LIMIT 5
    """, (workspace, day))]
