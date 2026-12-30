from app.modules.projects.repository import audit


def members(db, pid):
    return [dict(row) for row in db.execute("""
        SELECT e.id, e.name, m.joined_event FROM project_members m
        JOIN employees e ON e.id=m.employee_id
        WHERE m.project_id=? AND m.left_event IS NULL AND e.active=1 ORDER BY e.name,e.id
    """, (pid,))]


def risks(db, pid, rid=None):
    return [dict(row) for row in db.execute("""
        SELECT r.*, r.probability*r.impact AS score, e.name AS owner, e.id AS owner_id,
               m.left_event, i.number
        FROM risks r JOIN project_members m ON m.joined_event=r.membership
        JOIN employees e ON e.id=m.employee_id LEFT JOIN issues i ON i.id=r.issue_id
        WHERE r.project_id=? AND (? IS NULL OR r.id=?) ORDER BY score DESC, r.id
    """, (pid, rid, rid))]


def history(db, pid, rid):
    return [dict(row) for row in db.execute("""
        SELECT h.version, h.status, e.virtual_date, e.event_type, e.payload
        FROM risk_history h JOIN domain_events e ON e.id=h.event_id
        WHERE h.project_id=? AND h.risk_id=? ORDER BY h.version
    """, (pid, rid))]


def record(db, pid, rid, action):
    risk = risks(db, pid, rid)[0]
    event = audit(db, pid, "risk." + action, risk)
    db.execute("""INSERT INTO risk_history(project_id,risk_id,version,event_id,status)
                  VALUES (?,?,?,?,?)""", (pid, rid, risk["version"], event, risk["status"]))


def save(db, pid, rid, values):
    params = dict(values, project_id=pid, id=rid)
    if rid is None:
        rid = db.execute("""INSERT INTO risks(project_id,title,probability,impact,membership,
                            strategy,trigger,mitigation,contingency)
                            VALUES (:project_id,:title,:probability,:impact,:membership,
                            :strategy,:trigger,:mitigation,:contingency)""", params).lastrowid
        record(db, pid, rid, "registered")
    else:
        db.execute("""UPDATE risks SET title=:title, probability=:probability, impact=:impact,
                      membership=:membership, strategy=:strategy, trigger=:trigger,
                      mitigation=:mitigation, contingency=:contingency, version=version+1
                      WHERE project_id=:project_id AND id=:id""", params)
        record(db, pid, rid, "updated")
    return rid


def finish(db, pid, rid, issue_id):
    status = "realised" if issue_id else "closed"
    db.execute("""UPDATE risks SET status=?, issue_id=?, version=version+1
                  WHERE project_id=? AND id=?""", (status, issue_id, pid, rid))
    record(db, pid, rid, status)
