import json


def packages(db, pid):
    rows = db.execute("""SELECT n.id,n.parent_id,n.title,e.method,e.result_minutes,d.payload
                         FROM wbs_nodes n LEFT JOIN wbs_estimates e ON e.event_id=(
                             SELECT MAX(event_id) FROM wbs_estimates
                             WHERE project_id=n.project_id AND node_id=n.id)
                         LEFT JOIN domain_events d ON d.id=e.event_id
                         WHERE n.project_id=? ORDER BY n.id""", (pid,))
    return {r["id"]: dict(r, inputs=json.loads(r["payload"] or "{}"), issues=[]) for r in rows}


def issue_links(db, pid):
    return {r["id"]: dict(r) for r in db.execute("""
        SELECT i.id,i.number,i.title,l.node_id FROM issues i LEFT JOIN wbs_issue_links l
        ON l.project_id=i.project_id AND l.issue_id=i.id WHERE i.project_id=? ORDER BY i.number""", (pid,))}


def change(db, pid, action, values):
    params = dict(values, pid=pid)
    db.execute("UPDATE projects SET version=version+1 WHERE id=?", (pid,))
    if action == "add":
        values["node_id"] = db.execute("""INSERT INTO wbs_nodes(project_id,parent_id,title)
                                          VALUES (:pid,:parent_id,:title)""", params).lastrowid
    elif action == "move":
        db.execute("""UPDATE wbs_nodes SET parent_id=:parent_id
                      WHERE project_id=:pid AND id=:node_id""", params)
    elif action == "link":
        db.execute("""INSERT INTO wbs_issue_links(project_id,node_id,issue_id)
                      VALUES (:pid,:node_id,:issue_id)""", params)
    elif action == "unlink":
        db.execute("""DELETE FROM wbs_issue_links
                      WHERE project_id=:pid AND node_id=:node_id AND issue_id=:issue_id""", params)


def record_estimate(db, pid, event, method, values):
    db.execute("""INSERT INTO wbs_estimates(event_id,project_id,node_id,method,result_minutes)
                  VALUES (?,?,?,?,?)""", (event, pid, values["node_id"], method, values["result_minutes"]))


def network(db, pid):
    issues = {r["id"]: dict(r) for r in db.execute("""
        SELECT i.id,i.number,i.title,d.days FROM issues i LEFT JOIN issue_durations d
        ON d.project_id=i.project_id AND d.issue_id=i.id WHERE i.project_id=? ORDER BY i.number""", (pid,))}
    edges = {(r["predecessor"], r["successor"]): r["lag"] for r in db.execute("""
        SELECT predecessor_id AS predecessor,successor_id AS successor,lag FROM issue_dependencies
        WHERE project_id=? ORDER BY predecessor,successor""", (pid,))}
    return issues, edges


def save_schedule(db, pid, action, values):
    statements = {
        "duration": """INSERT INTO issue_durations(project_id,issue_id,days) VALUES (:pid,:issue_id,:days)
                       ON CONFLICT(project_id,issue_id) DO UPDATE SET days=excluded.days""",
        "remove": "DELETE FROM issue_durations WHERE project_id=:pid AND issue_id=:issue_id",
        "link": """INSERT INTO issue_dependencies(project_id,predecessor_id,successor_id,lag)
                   VALUES (:pid,:predecessor,:successor,:lag)""",
        "unlink": """DELETE FROM issue_dependencies WHERE project_id=:pid
                     AND predecessor_id=:predecessor AND successor_id=:successor""",
    }
    db.execute(statements[action], dict(values, pid=pid))
    db.execute("UPDATE projects SET version=version+1 WHERE id=?", (pid,))


def project_start(db, pid):
    return db.execute("""SELECT virtual_date FROM domain_events WHERE project_id=?
                         AND event_type='project.created' ORDER BY id LIMIT 1""", (pid,)).fetchone()[0]


def actual_dates(db, pid, day):
    rows = db.execute("""
        SELECT h.issue_id,h.virtual_date,s.category
        FROM issue_status_history h JOIN issues i ON i.id=h.issue_id
        JOIN workflow_states s ON s.workflow_id=i.workflow_id AND s.code=h.new_status
        WHERE i.project_id=? AND h.virtual_date<=? ORDER BY h.event_id""", (pid, day))
    actual = {}
    for i, when, category in rows:
        if category == "active":
            actual.setdefault(i, dict(start=when, finish=None))["finish"] = None
        elif i in actual:
            actual[i]["finish"] = when if category == "done" else None
    return actual


def revisions(db, pid, day):
    return dict(db.execute("""SELECT b.revision,e.virtual_date FROM gantt_baselines b
        JOIN domain_events e ON e.id=b.event_id WHERE b.project_id=? AND e.virtual_date<=?
        ORDER BY b.revision DESC""", (pid, day)))


def next_revision(db, pid):
    return db.execute("SELECT COALESCE(MAX(revision),0)+1 FROM gantt_baselines WHERE project_id=?",
                      (pid,)).fetchone()[0]


def baseline(db, pid, revision):
    key = pid, revision
    items = {r["issue_id"]: dict(r, links=[]) for r in db.execute("""
        SELECT issue_id,start,finish,milestone,critical FROM gantt_items
        WHERE project_id=? AND revision=? ORDER BY issue_id""", key)}
    for a, b, lag, critical in db.execute("""
        SELECT predecessor,successor,lag,critical FROM gantt_links
        WHERE project_id=? AND revision=? ORDER BY predecessor,successor""", key):
        items[b]["links"].append((a, lag, critical))
    return items


def save_baseline(db, pid, revision, event, items):
    db.execute("INSERT INTO gantt_baselines(project_id,revision,event_id) VALUES (?,?,?)", (pid, revision, event))
    db.executemany("""INSERT INTO gantt_items(project_id,revision,issue_id,start,finish,milestone,critical)
                      VALUES (?,?,?,?,?,?,?)""",
                   [(pid, revision, i, r["start"], r["finish"], r["milestone"], r["critical"])
                    for i, r in items.items()])
    db.executemany("""INSERT INTO gantt_links(project_id,revision,predecessor,successor,lag,critical)
                      VALUES (?,?,?,?,?,?)""",
                   [(pid, revision, a, b, lag, critical) for b, r in items.items()
                    for a, lag, critical in r["links"]])
    db.execute("UPDATE projects SET version=version+1 WHERE id=?", (pid,))
