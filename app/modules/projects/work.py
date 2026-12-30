from . import repository as repo

DEVELOPERS = ("BE", "FE", "DevOps", "Tech Lead")
STAGES = {
    "in_progress": ("developer", "development", "Разработка", DEVELOPERS),
    "code_review": ("reviewer", "review", "Ревью", (*DEVELOPERS, "CTO")),
    "qa": ("tester", "qa", "QA", ("QA", "QA Lead")),
}


def team(db, pid):
    return [dict(row) for row in db.execute("""
        SELECT e.id,e.name,e.role,e.productivity,e.fatigue,e.rate_kopecks
        FROM employees e JOIN project_members m ON m.employee_id=e.id
        WHERE m.project_id=? AND m.left_event IS NULL AND e.active=1 ORDER BY e.id""", (pid,))]


def stages(db, iid):
    return {row["stage"]: dict(row) for row in db.execute(
        "SELECT * FROM issue_stages WHERE issue_id=?", (iid,))}


def details(db, issue):
    iid = issue["id"]
    return dict(stages=stages(db, iid), team=team(db, issue["project_id"]), fields=STAGES,
                logs=db.execute("""SELECT l.*,e.name FROM issue_work_logs l JOIN employees e
                                   ON e.id=l.employee_id WHERE issue_id=? ORDER BY day DESC""", (iid,)).fetchall())


def developed_in_cycle(db, iid, employee_id):
    return db.execute("""
        SELECT 1 FROM issue_work_logs
        WHERE issue_id=? AND stage='in_progress' AND employee_id=?
          AND event_id > COALESCE((
              SELECT max(event_id) FROM issue_status_history
              WHERE issue_id=? AND new_status='in_progress'
          ), 0)
        LIMIT 1""", (iid, employee_id, iid)).fetchone() is not None


def save(db, issue, data):
    pid, iid = issue["project_id"], issue["id"]
    members = {person["id"]: person["role"] for person in team(db, pid)}
    existing = stages(db, iid)
    if (issue["type"] == "Epic" or issue["category"] in ("done", "cancelled")
            or issue["assignee"] or data.developer == data.reviewer
            or developed_in_cycle(db, iid, data.reviewer)
            or (not existing and issue["code"] in ("code_review", "qa"))):
        return False
    for stage, (who, estimate, _, roles) in STAGES.items():
        eid, effort = getattr(data, who), getattr(data, estimate)
        old = existing.get(stage)
        if members.get(eid) not in roles or (old and old["effort"] != effort and old["remaining"] != old["effort"]):
            return False
        db.execute("""INSERT INTO issue_stages VALUES (?,?,?,?,?,?,?,?)
                      ON CONFLICT(issue_id,stage) DO UPDATE SET employee_id=excluded.employee_id,
                      effort=excluded.effort,remaining=excluded.remaining,context=excluded.context""",
                   (repo.WORKSPACE, pid, iid, stage, eid, effort,
                    old["remaining"] if old and old["effort"] == effort else effort, data.context))
    db.execute("UPDATE issues SET version=version+1 WHERE id=?", (iid,))
    repo.audit(db, pid, "issue.work_planned", data.model_dump(), iid)
    return True


def show_assignees(db, pid, issues):
    names = dict(db.execute("""
        SELECT i.id,e.name FROM issues i JOIN workflow_states s ON s.id=i.state_id
        JOIN issue_stages t ON t.issue_id=i.id AND t.stage=CASE
            WHEN s.category='pending' THEN 'in_progress'
            WHEN s.category='done' THEN 'qa' ELSE s.code END
        JOIN employees e ON e.id=t.employee_id WHERE i.project_id=?""", (pid,)))
    for issue in issues:
        issue["worker"] = names.get(issue["id"])
        issue["assignment"] = "team" if issue["worker"] else issue["assignee"] or "unassigned"
