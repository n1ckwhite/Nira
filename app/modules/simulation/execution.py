"""One work pass followed by retries for deferred transitions. New stages can consume time only tomorrow."""
import json

from app.modules.projects import repository as projects, work
from app.modules.projects.service import FLOW_METHODS, StaleVersion

NEXT = {"todo": "in_progress", "in_progress": "code_review", "code_review": "qa", "qa": "done"}


def waiting(db, workspace):
    # Evaluate before any transitions, so today's completions cannot release successors.
    return {row[0] for row in db.execute("""
        SELECT d.successor_id FROM issue_dependencies d
        JOIN projects p ON p.id=d.project_id JOIN issues i ON i.id=d.predecessor_id
        JOIN workflow_states s ON s.id=i.state_id
        WHERE p.workspace_id=? AND (s.category!='done' OR (d.lag>0 AND d.lag>(
            SELECT count(*) FROM simulation_day_runs r WHERE r.workspace_id=p.workspace_id
            AND r.from_day>(SELECT max(h.virtual_date) FROM issue_status_history h
                            WHERE h.issue_id=i.id AND h.new_status='done'))))""", (workspace,))}


def queue(db, workspace, day):
    blocked = waiting(db, workspace)
    rows = db.execute("""
        SELECT i.*,p.methodology,s.code,b.reason,t.stage,t.remaining,t.context,t.employee_id,
               e.productivity,e.fatigue,e.rate_kopecks,e.role
        FROM issue_stages t JOIN issues i ON i.id=t.issue_id
        JOIN projects p ON p.id=i.project_id JOIN workflow_states s ON s.id=i.state_id
        JOIN employees e ON e.id=t.employee_id
        JOIN project_members m ON m.project_id=p.id AND m.employee_id=e.id AND m.left_event IS NULL
        LEFT JOIN issue_blockers b ON b.issue_id=i.id AND b.resolved_date IS NULL
        WHERE t.workspace_id=? AND p.state IN ('Draft','Planning','Active') AND e.active=1
          AND i.type!='Epic' AND i.assignee IS NULL AND (i.start_date IS NULL OR i.start_date<=?)
          AND t.stage=CASE s.code WHEN 'todo' THEN 'in_progress' ELSE s.code END
        ORDER BY s.code='todo',i.project_id,i.rank,i.id""", (workspace, day))

    def order(item):
        flow = item["methodology"] in FLOW_METHODS
        return (item["code"] == "todo", item["service_class"] != "Expedite",
                0 if flow else ("High", "Medium", "Low").index(item["priority"]),
                item["project_id"], item["rank"], item["id"])

    return sorted((dict(i) for i in rows if not i["reason"] and i["id"] not in blocked
                   and i["role"] in work.STAGES[i["stage"]][3]), key=order)


def transition(db, item, day):
    pid, code = item["project_id"], item["code"]
    target = NEXT[code]
    if target == "done":
        stages = work.stages(db, item["id"])
        if any(s["remaining"] for s in stages.values()) or projects.scrum_rules(db, pid)["dod"]:
            return False  # Never infer acceptance from elapsed time or a manual stage skip.
    lane = next((s for s in projects.transitions(db, item["state_id"]) if s["code"] == target), None)
    if not lane or (lane["wip_limit"] and projects.lane_count(db, pid, lane["id"]) >= lane["wip_limit"]):
        return False
    if not projects.apply_move(db, pid, item, lane["id"], "", day, item["rank"]):
        raise StaleVersion
    item.update(state_id=lane["id"], code=target, version=item["version"] + 1)
    event(db, item, day, "issue.moved", {"from": code, "to": target, "version": item["version"],
                                         "blocked": False, "reason": ""})
    if item["sprint_id"]:
        projects.touch_sprint(db, item["sprint_id"])
    return True


def event(db, item, day, kind, payload):
    return db.execute("""INSERT INTO domain_events(workspace_id,project_id,issue_id,actor,event_type,payload,virtual_date)
                         SELECT workspace_id,id,?,'simulation',?,?,? FROM projects WHERE id=?""",
                      (item["id"], kind, json.dumps(payload), day, item["project_id"])).lastrowid


def execute(db, workspace, day, capacity):
    free = {row["employee_id"]: row["free"] for row in capacity}
    reserved = {(eid, pid): minutes for eid, pid, minutes in db.execute("""
        SELECT employee_id,project_id,minutes FROM capacity_entries
        WHERE workspace_id=? AND day=? AND kind='allocation'""", (workspace, day))}
    deferred = []
    for item in queue(db, workspace, day):
        eid, pid, iid = item["employee_id"], item["project_id"], item["id"]
        if item["stage"] == "code_review" and work.developed_in_cycle(db, iid, eid):
            continue  # Plans saved before v4 may assign a contributor to review.
        remaining = item["remaining"]
        if not remaining:
            if not transition(db, item, day):
                deferred.append(item)
            continue
        budget = reserved.get((eid, pid), 0)
        factor = item["productivity"] * item["fatigue"] * item["context"]
        # Keep even the highest accepted hourly rate within SQLite integer storage.
        rate = item["rate_kopecks"]
        max_billable = (60 * (2**63 - 1)) // rate if rate else 1440
        minutes = min(budget + free[eid], max_billable, (remaining * 1000000 + factor - 1) // factor)
        progress = min(remaining, minutes * factor // 1000000)
        if not progress:
            continue
        if item["code"] == "todo" and not transition(db, item, day):
            continue
        reserved[eid, pid] = max(0, budget - minutes)
        free[eid] -= max(0, minutes - budget)
        cost = (minutes * rate + 30) // 60
        stage = item["stage"]
        db.execute("UPDATE issue_stages SET remaining=remaining-? WHERE issue_id=? AND stage=?",
                   (progress, iid, stage))
        db.execute("UPDATE issues SET version=version+1 WHERE id=?", (iid,))
        item["version"] += 1
        log = event(db, item, day, "issue.work_logged", dict(employee_id=eid, stage=stage, minutes=minutes,
                                                            progress=progress, remaining=remaining-progress))
        db.execute("INSERT INTO issue_work_logs VALUES (?,?,?,?,?,?,?,?,?,?)",
                   (workspace, iid, stage, eid, day, minutes, progress, rate, cost, log))
        if progress == remaining and not transition(db, item, day):
            deferred.append(item)

    # Release downstream slots first, preserving queue order within each stage.
    # Only retry transitions, never spend time on a newly entered stage.
    for stage in ("code_review", "in_progress"):
        for item in deferred:
            if item["code"] == stage:
                transition(db, item, day)
