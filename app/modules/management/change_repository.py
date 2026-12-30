from app.modules.projects.repository import audit


def baseline(db, pid):
    return db.execute("SELECT MAX(revision) FROM gantt_baselines WHERE project_id=?", (pid,)).fetchone()[0]


def requirements(db, pid):
    return dict(db.execute("""SELECT number,MAX(revision) FROM requirement_versions
                              WHERE project_id=? AND approved_on IS NOT NULL
                              GROUP BY number ORDER BY number""", (pid,)))


def stakeholders(db, pid):
    return {r["id"]: dict(r) for r in db.execute("""
        SELECT s.*,e.virtual_date FROM stakeholders s JOIN domain_events e ON e.id=s.event_id
        WHERE s.project_id=? ORDER BY s.name""", (pid,))}


def requests(db, pid):
    rows = {r["id"]: dict(r, contacts=[], plans=[]) for r in db.execute("""
        SELECT c.*, e.virtual_date AS submitted, d.outcome,d.rationale,d.baseline AS decision_baseline,
               de.virtual_date AS decided,i.number
        FROM change_requests c JOIN domain_events e ON e.id=c.event_id
        LEFT JOIN change_decisions d ON d.request_id=c.id
        LEFT JOIN domain_events de ON de.id=d.event_id
        LEFT JOIN issues i ON i.id=d.issue_id
        WHERE c.project_id=? ORDER BY d.outcome IS NOT NULL,c.id DESC""", (pid,))}
    for row in db.execute("""
        SELECT c.*,e.virtual_date FROM change_contacts c JOIN domain_events e ON e.id=c.event_id
        WHERE c.project_id=? ORDER BY c.event_id""", (pid,)):
        rows[row["request_id"]]["contacts"].append(dict(row))
    for rid, revision in db.execute("""
        SELECT d.request_id,g.revision FROM gantt_items g
        JOIN change_decisions d USING(project_id,issue_id)
        WHERE g.project_id=? ORDER BY g.revision""", (pid,)):
        rows[rid]["plans"].append(revision)
    return list(rows.values())


def request_exists(db, pid, rid):
    return db.execute("SELECT 1 FROM change_requests WHERE project_id=? AND id=?", (pid, rid)).fetchone()


def advance_version(db, pid):
    db.execute("UPDATE projects SET version=version+1 WHERE id=?", (pid,))


def pending(db, pid, rid):
    return db.execute("""SELECT c.* FROM change_requests c LEFT JOIN change_decisions d ON d.request_id=c.id
                         WHERE c.project_id=? AND c.id=? AND d.request_id IS NULL""", (pid, rid)).fetchone()


def register(db, pid, values):
    event = audit(db, pid, "stakeholder.registered", values)
    db.execute("""INSERT INTO stakeholders(project_id,name,role,influence,interest,approval,channel,cadence,event_id)
                  VALUES (:pid,:name,:role,:influence,:interest,:approval,:channel,:cadence,:event)""",
               dict(values, pid=pid, event=event))


def submit(db, pid, values):
    event = audit(db, pid, "change.submitted", values)
    db.execute("""INSERT INTO change_requests(project_id,requester,approver,title,reason,scope,impact,
                  requirement,revision,baseline,event_id) VALUES (:pid,:requester,:approver,:title,:reason,
                  :scope,:impact,:requirement,:revision,:baseline,:event)""", dict(values, pid=pid, event=event))


def contact(db, pid, values):
    event = audit(db, pid, "change.contact", values)
    db.execute("""INSERT INTO change_contacts(project_id,request_id,stakeholder,summary,event_id)
                  VALUES (:pid,:request_id,:stakeholder,:summary,:event)""", dict(values, pid=pid, event=event))


def decide(db, pid, values):
    event = audit(db, pid, "change." + values["outcome"], values, values["issue_id"])
    db.execute("""INSERT INTO change_decisions(project_id,request_id,outcome,rationale,issue_id,baseline,event_id)
                  VALUES (:pid,:request_id,:outcome,:rationale,:issue_id,:baseline,:event)""",
               dict(values, pid=pid, event=event))
