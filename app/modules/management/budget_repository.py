import json
from bisect import bisect_right
from collections import defaultdict

from app.modules.projects.repository import WORKSPACE, audit


def revise(db, pid, values):
    version = db.execute("SELECT MAX(version) FROM budgets WHERE project_id=?", (pid,)).fetchone()[0] or 1
    if version != values["expected_version"]:
        return False
    event = audit(db, pid, "budget.revised", values)
    db.execute("""INSERT INTO budgets(project_id,version,approved,planned,forecast,event_id)
                  VALUES (:pid,:version,:approved,:planned,:forecast,:event)""",
               dict(values, pid=pid, version=version+1, event=event))
    return True


def record_expense(db, pid, values):
    existing = db.execute("""SELECT source,category,amount,details FROM expenses
                             WHERE project_id=? AND source=?""", (pid, values["source"])).fetchone()
    if existing:
        return dict(existing) == values
    event = audit(db, pid, "expense.recorded", values)
    db.execute("""INSERT INTO expenses(project_id,source,category,amount,details,event_id)
                  VALUES (:pid,:source,:category,:amount,:details,:event)""",
               dict(values, pid=pid, event=event))
    return True


def revisions(db, pid, day):
    return [dict(row) for row in db.execute("""
        SELECT b.version,b.approved,b.planned,b.forecast,e.virtual_date AS day
        FROM budgets b JOIN domain_events e ON e.id=b.event_id
        WHERE b.project_id=? AND e.virtual_date<=? ORDER BY b.version
    """, (pid, day))]


def profile_names(db, day):
    history = defaultdict(list)
    for event_id, payload in db.execute("""
        SELECT id,payload FROM domain_events
        WHERE workspace_id=? AND virtual_date<=? AND event_type IN ('company.create','company.edit')
        ORDER BY id
    """, (WORKSPACE, day)):
        profile = json.loads(payload)
        history[profile["employee_id"]].append((event_id, profile["name"]))
    return history


def ledger(db, pid, day, names):
    rows = [dict(row) for row in db.execute("""
        SELECT e.virtual_date AS day,x.category,x.amount,x.source,x.details,x.event_id,
               NULL AS minutes,NULL AS rate,NULL AS number,NULL AS employee_id
        FROM expenses x JOIN domain_events e ON e.id=x.event_id
        WHERE x.project_id=? AND e.virtual_date<=?
        UNION ALL
        SELECT w.day,'work',w.cost_kopecks,p.key||'-'||i.number,NULL,w.event_id,
               w.minutes,w.rate_kopecks,i.number,w.employee_id
        FROM issue_work_logs w JOIN issues i ON i.id=w.issue_id
        JOIN projects p ON p.id=i.project_id
        WHERE i.project_id=? AND w.day<=?
        ORDER BY day,event_id
    """, (pid, day, pid, day))]
    for row in rows:
        if row["employee_id"] is not None:
            versions = names[row["employee_id"]]
            index = bisect_right(versions, row["event_id"], key=lambda item: item[0])
            row["details"] = versions[index - 1][1] if index else "Сотрудник"
    return rows


def team(db, pid, day, names):
    return [dict(id=eid, name=names[eid][-1][1] if names[eid] else "Сотрудник")
            for eid, in db.execute("""
        SELECT m.employee_id FROM project_members m
        JOIN domain_events j ON j.id=m.joined_event LEFT JOIN domain_events l ON l.id=m.left_event
        WHERE m.project_id=? AND j.virtual_date<=? AND (l.id IS NULL OR l.virtual_date>?)
        ORDER BY m.employee_id
    """, (pid, day, day))]


def worked(db, day):
    return db.execute("""SELECT w.employee_id,i.project_id,SUM(w.minutes)
                         FROM issue_work_logs w JOIN issues i ON i.id=w.issue_id
                         WHERE w.workspace_id=? AND w.day=? GROUP BY w.employee_id,i.project_id""",
                      (WORKSPACE, day))


def day_capacity(db, day):
    row = db.execute("""SELECT s.payload FROM simulation_day_runs r
                        JOIN simulation_daily_snapshots s ON s.run_id=r.id
                        WHERE r.workspace_id=? AND r.from_day=?""", (WORKSPACE, day)).fetchone()
    return json.loads(row[0]).get("capacity", []) if row else []
