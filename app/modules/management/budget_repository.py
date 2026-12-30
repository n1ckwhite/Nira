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


LEDGER_SQL = """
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
"""


def actual_cost(db, pid, day):
    # Sum in Python so many valid individual payments cannot overflow SQLite SUM.
    rows = db.execute("SELECT amount FROM (" + LEDGER_SQL + ")", (pid, day, pid, day))
    return sum(row[0] for row in rows)


def ledger(db, pid, day, names):
    rows = [dict(row) for row in db.execute(LEDGER_SQL + " ORDER BY day,event_id", (pid, day, pid, day))]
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


def baseline_size(db, pid):
    return db.execute("""
        SELECT COUNT(*) FROM gantt_items WHERE project_id=? AND revision=(
            SELECT MAX(revision) FROM gantt_baselines WHERE project_id=?
        )
    """, (pid, pid)).fetchone()[0]


def pending_baseline(db, pid):
    row = db.execute("""
        SELECT revision FROM gantt_baselines WHERE project_id=? ORDER BY revision DESC LIMIT 1
    """, (pid,)).fetchone()
    if not row or db.execute("SELECT 1 FROM evm_baselines WHERE project_id=? AND revision=?",
                             (pid, row[0])).fetchone():
        return None
    items = [dict(r) for r in db.execute("""
        SELECT g.issue_id,g.finish,i.number,i.title FROM gantt_items g
        JOIN issues i ON i.id=g.issue_id AND i.project_id=g.project_id
        WHERE g.project_id=? AND g.revision=? ORDER BY i.number
    """, (pid, row[0]))]
    return dict(revision=row[0], rows=items)


def save_values(db, pid, revision, amounts):
    event = audit(db, pid, "evm.valued", dict(revision=revision, amounts=amounts, policy="0/100"))
    db.execute("INSERT INTO evm_baselines(project_id,revision,event_id) VALUES (?,?,?)",
               (pid, revision, event))
    db.executemany("INSERT INTO evm_values(project_id,revision,issue_id,amount) VALUES (?,?,?,?)",
                   [(pid, revision, iid, amount) for iid, amount in amounts.items()])


def valued_baseline(db, pid, day):
    baseline = db.execute("""
        SELECT b.revision,e.virtual_date AS valued_on FROM evm_baselines b
        JOIN domain_events e ON e.id=b.event_id
        WHERE b.project_id=? AND e.virtual_date<=? ORDER BY b.revision DESC LIMIT 1
    """, (pid, day)).fetchone()
    if not baseline:
        return None
    items = [dict(r) for r in db.execute("""
        SELECT i.number,g.finish,v.amount,
               (SELECT h.new_status FROM issue_status_history h
                WHERE h.issue_id=v.issue_id AND h.virtual_date<=?
                ORDER BY h.sequence DESC LIMIT 1) AS status
        FROM evm_values v JOIN gantt_items g USING(project_id,revision,issue_id)
        JOIN issues i ON i.id=v.issue_id AND i.project_id=v.project_id
        WHERE v.project_id=? AND v.revision=? ORDER BY g.finish,i.number
    """, (day, pid, baseline["revision"]))]
    return dict(baseline, items=items)
