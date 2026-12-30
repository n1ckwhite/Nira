import json
from sqlite3 import Connection, Row

from .schemas import IssueCreate, ProjectCreate

# Single local workspace until workspace selection is introduced.
WORKSPACE = 1


def initialize_workspace(db: Connection, today: str | None) -> None:
    db.execute("""INSERT INTO workspaces(id, name, virtual_date) VALUES (?, 'NIRA', ?)
                  ON CONFLICT(id) DO UPDATE SET virtual_date=excluded.virtual_date
                  WHERE workspaces.virtual_date IS NULL""", (WORKSPACE, today))


def insert_project(db: Connection, data: ProjectCreate) -> int | None:
    result = db.execute("""INSERT INTO projects(workspace_id, key, name, methodology, goal)
                           VALUES (?, ?, ?, ?, ?) ON CONFLICT(workspace_id, key) DO NOTHING""",
                        (WORKSPACE, data.key, data.name, data.methodology, data.goal))
    return result.lastrowid if result.rowcount else None


def copy_workflow(db: Connection, project_id: int) -> None:
    template = db.execute("SELECT id, name FROM workflows WHERE project_id IS NULL").fetchone()
    if template is None:
        raise RuntimeError("Missing workflow template")
    source, name = template
    target = db.execute("INSERT INTO workflows(project_id, name) VALUES (?, ?)",
                        (project_id, name)).lastrowid
    db.execute("""INSERT INTO workflow_states(workflow_id, code, name, category, position)
                  SELECT ?, code, name, category, position FROM workflow_states
                  WHERE workflow_id=?""", (target, source))
    db.execute("""INSERT INTO workflow_transitions(workflow_id, from_state_id, to_state_id)
                  SELECT ?, a.id, b.id FROM workflow_transitions t
                  JOIN workflow_states f ON f.id=t.from_state_id
                  JOIN workflow_states d ON d.id=t.to_state_id
                  JOIN workflow_states a ON a.workflow_id=? AND a.code=f.code
                  JOIN workflow_states b ON b.workflow_id=? AND b.code=d.code
                  WHERE t.workflow_id=?""", (target, target, target, source))


def insert_issue(db: Connection, project_id: int, data: IssueCreate) -> tuple[int, int]:
    state = db.execute("""SELECT w.id, s.id FROM workflows w
                          JOIN workflow_states s ON s.workflow_id=w.id
                          WHERE w.project_id=? AND s.code='backlog'""", (project_id,)).fetchone()
    if state is None:
        raise RuntimeError("Missing initial workflow state")
    number, rank = db.execute("""SELECT COALESCE(MAX(number),0)+1, COALESCE(MAX(rank),0)+1
                                 FROM issues WHERE project_id=?""", (project_id,)).fetchone()
    result = db.execute("""INSERT INTO issues(project_id, number, workflow_id, state_id,
                           title, description, type, priority, rank) VALUES (?,?,?,?,?,?,?,?,?)""",
                        (project_id, number, *state, data.title, data.description,
                         data.type, data.priority, rank))
    return result.lastrowid, number


def audit(db: Connection, project_id: int, event: str, payload: dict,
          issue_id: int | None = None) -> int:
    return db.execute("""INSERT INTO domain_events(workspace_id, project_id, issue_id,
                         actor, event_type, payload, virtual_date)
                         SELECT id, ?, ?, 'user', ?, ?, virtual_date FROM workspaces WHERE id=?""",
                      (project_id, issue_id, event, json.dumps(payload, ensure_ascii=False),
                       WORKSPACE)).lastrowid


def projects(db: Connection, project_id: int | None = None) -> list[dict]:
    sql = "SELECT id, key, name, methodology, state, goal, version FROM projects WHERE workspace_id=?"
    args = (WORKSPACE,)
    if project_id is not None:
        sql += " AND id=?"
        args += (project_id,)
    return [dict(row) for row in db.execute(sql + " ORDER BY id DESC", args)]


def issues(db: Connection, project_id: int, number: int | None = None) -> list[dict]:
    sql = """SELECT i.*, p.methodology, p.key AS project_key, s.code, s.category, b.reason, s.name AS state
             FROM issues i JOIN workflow_states s ON i.state_id=s.id
             LEFT JOIN issue_blockers b ON b.issue_id=i.id AND b.resolved_date IS NULL
             JOIN projects p ON p.id=i.project_id WHERE p.workspace_id=? AND p.id=?"""
    args = (WORKSPACE, project_id)
    if number is not None:
        sql += " AND i.number=?"
        args += (number,)
    return [dict(row) for row in db.execute(sql + " ORDER BY i.rank", args)]


def virtual_date(db: Connection) -> str | None:
    row = db.execute("SELECT virtual_date FROM workspaces WHERE id=?", (WORKSPACE,)).fetchone()
    return row[0] if row else None


def transitions(db: Connection, state_id: int) -> list[dict]:
    return [dict(row) for row in db.execute("""
        SELECT s.* FROM workflow_transitions t
        JOIN workflow_states s ON s.id=t.to_state_id
        WHERE t.from_state_id=? ORDER BY s.position
    """, (state_id,))]


def apply_move(db: Connection, project_id: int, issue: dict, state_id: int,
               reason: str, day: str, rank: int) -> bool:
    updated = db.execute("""UPDATE issues SET state_id=?, rank=?, version=version+1
                            WHERE project_id=? AND id=? AND version=?""",
                         (state_id, rank, project_id, issue["id"], issue["version"]))
    if not updated.rowcount:
        return False
    if reason:
        db.execute("""INSERT INTO issue_blockers(project_id, issue_id, reason, opened_date)
                      VALUES (?, ?, ?, ?)""", (project_id, issue["id"], reason, day))
    elif issue["reason"]:
        db.execute("""UPDATE issue_blockers SET resolved_date=?
                      WHERE project_id=? AND issue_id=? AND resolved_date IS NULL""",
                   (day, project_id, issue["id"]))
    return True


def issue_history(db: Connection, issue_id: int, as_of_day: str) -> list[dict]:
    rows = db.execute("""
        SELECT e.event_type, e.payload, h.sequence, h.virtual_date, h.old_reason, h.new_reason,
               COALESCE(prev.name, h.old_status) AS old_status,
               COALESCE(curr.name, h.new_status) AS new_status
        FROM issue_change_history h
        JOIN domain_events e ON e.id=h.event_id
        JOIN issues i ON i.id=h.issue_id
        JOIN projects p ON p.id=i.project_id
        LEFT JOIN workflow_states prev ON prev.workflow_id=i.workflow_id AND prev.code=h.old_status
        LEFT JOIN workflow_states curr ON curr.workflow_id=i.workflow_id AND curr.code=h.new_status
        WHERE p.workspace_id=? AND h.issue_id=? AND h.virtual_date<=?
        ORDER BY h.sequence DESC
    """, (WORKSPACE, issue_id, as_of_day))
    history = []
    for row in rows:
        item = dict(row)
        payload = item.pop("payload")
        if item["event_type"] in ("issue.refined", "issue.moved"):
            item["changes"] = json.loads(payload).get("changes", {})
        history.append(item)
    return history


def park_rank(db: Connection, issue_id: int, spare: int) -> None:
    db.execute("UPDATE issues SET rank=? WHERE id=?", (spare, issue_id))


def refine(db: Connection, issue: dict, values: dict) -> bool:
    result = db.execute("""UPDATE issues SET sprint_id=:sprint_id, rank=:rank, priority=:priority, epic_id=:epic_id,
                           service_class=:service_class, sp=:sp, planned_minutes=:planned_minutes,
                           title=:title, description=:description, acceptance_criteria=:acceptance_criteria,
                           labels=:labels, assignee=:assignee, parent_id=:parent_id, start_date=:start_date, due_date=:due_date,
                           version=version+1
                           WHERE id=:id AND version=:version""", issue | values)
    return result.rowcount == 1


def lanes(db: Connection, project_id: int) -> list[dict]:
    return [dict(row) for row in db.execute("""
        SELECT s.id, s.code, s.name, s.category, s.wip_limit, w.version, w.id AS workflow_id
        FROM workflow_states s JOIN workflows w ON w.id=s.workflow_id
        JOIN projects p ON p.id=w.project_id
        WHERE p.workspace_id=? AND p.id=? ORDER BY s.position
    """, (WORKSPACE, project_id))]


def set_limit(db: Connection, lane: dict, limit: int | None) -> bool:
    updated = db.execute("UPDATE workflows SET version=version+1 WHERE id=? AND version=?",
                         (lane["workflow_id"], lane["version"]))
    if not updated.rowcount:
        return False
    db.execute("UPDATE workflow_states SET wip_limit=? WHERE id=?", (limit, lane["id"]))
    return True


def lane_count(db: Connection, project_id: int, state_id: int) -> int:
    return db.execute("SELECT count(*) FROM issues WHERE project_id=? AND state_id=?",
                      (project_id, state_id)).fetchone()[0]


def related_issues(db: Connection, issue: dict) -> list[dict]:
    return [dict(row) for row in db.execute(
        "SELECT id, number, title FROM issues WHERE project_id=? AND id<>? ORDER BY number",
        (issue["project_id"], issue["id"]))]


def predecessors(db: Connection, issue: dict) -> str:
    rows = db.execute("""SELECT i.number FROM issue_dependencies d
                         JOIN issues i ON i.id=d.predecessor_id
                         WHERE d.project_id=? AND d.successor_id=? ORDER BY i.number""",
                      (issue["project_id"], issue["id"]))
    return ", ".join(str(row[0]) for row in rows)


def forbidden_links(db: Connection, project_id: int, issue_id: int) -> set[int]:
    """Issues already pointing transitively at this issue cannot be its prerequisites."""
    rows = db.execute("""
        WITH RECURSIVE edges(child, parent) AS (
            SELECT id, parent_id FROM issues WHERE project_id=? AND parent_id IS NOT NULL
            UNION ALL
            SELECT successor_id, predecessor_id FROM issue_dependencies WHERE project_id=?
        ), forbidden(id) AS (
            SELECT ?
            UNION
            SELECT child FROM edges JOIN forbidden ON parent=forbidden.id
        ) SELECT id FROM forbidden
    """, (project_id, project_id, issue_id))
    return {row[0] for row in rows}


def replace_dependencies(db: Connection, issue: dict, ids: set[int]) -> None:
    key = (issue["project_id"], issue["id"])
    existing = {row[0] for row in db.execute(
        "SELECT predecessor_id FROM issue_dependencies WHERE project_id=? AND successor_id=?", key)}
    db.executemany("DELETE FROM issue_dependencies WHERE project_id=? AND successor_id=? AND predecessor_id=?",
                   [(*key, i) for i in existing - ids])
    db.executemany("INSERT INTO issue_dependencies(project_id, successor_id, predecessor_id) VALUES (?,?,?)",
                   [(*key, predecessor) for predecessor in ids - existing])
    db.execute("UPDATE projects SET version=version+1 WHERE id=?", (issue["project_id"],))


def comments(db: Connection, issue: dict, as_of_day: str) -> list[dict]:
    return [dict(row) for row in db.execute("""
        SELECT e.actor, e.virtual_date, c.message
        FROM domain_events e JOIN issue_comments c ON c.event_id=e.id
        WHERE e.workspace_id=? AND e.project_id=? AND e.issue_id=?
          AND e.event_type='issue.commented' AND e.virtual_date<=?
        ORDER BY e.id
    """, (WORKSPACE, issue["project_id"], issue["id"], as_of_day))]


def prior_comment(db: Connection, command_id: str) -> Row | None:
    return db.execute("""SELECT e.issue_id, c.event_id, c.message
                         FROM issue_comments c JOIN domain_events e ON e.id=c.event_id
                         WHERE c.command_id=?""", (command_id,)).fetchone()


def insert_comment(db: Connection, event_id: int, command_id: str, message: str) -> None:
    db.execute("INSERT INTO issue_comments(event_id, command_id, message) VALUES (?,?,?)",
               (event_id, command_id, message))


def sprints(db: Connection, pid: int) -> list[dict]:
    return [dict(row) for row in db.execute("""
        SELECT s.*, a.virtual_date AS started, b.virtual_date AS closed
        FROM sprints s LEFT JOIN domain_events a ON a.id=s.start_event
        LEFT JOIN domain_events b ON b.id=s.close_event
        WHERE s.project_id=? ORDER BY s.state='closed',s.state,s.id DESC""", (pid,))]


def sprint_history(db: Connection, pid: int, by_id: dict) -> None:
    for row in db.execute("""
        SELECT h.*, i.number, e.virtual_date FROM sprint_scope_history h
        JOIN issues i ON i.id=h.issue_id JOIN domain_events e ON e.id=h.event_id
        WHERE h.project_id=? ORDER BY h.event_id""", (pid,)):
        by_id[row["sprint_id"]]["history"].append(dict(row))
    for row in db.execute("""
        SELECT s.*, i.number, r.dod FROM sprint_snapshots s JOIN issues i ON i.id=s.issue_id
        LEFT JOIN domain_events e ON e.id=s.acceptance_event
        LEFT JOIN scrum_rules r ON r.project_id=s.project_id AND r.version=json_extract(e.payload,'$.accepted')
        WHERE s.project_id=? ORDER BY i.number""", (pid,)):
        by_id[row["sprint_id"]]["snapshot"].append(dict(row))


def plan_sprint(db: Connection, pid: int, values: dict) -> int:
    sid = db.execute("""INSERT INTO sprints(project_id,goal,start_date,end_date)
                        VALUES(:project_id,:goal,:start_date,:end_date)""",
                     values | {"project_id": pid}).lastrowid
    audit(db, pid, "sprint.planned", values | {"sprint_id": sid})
    return sid


def touch_sprint(db: Connection, sid: int) -> None:
    db.execute("UPDATE sprints SET version=version+1 WHERE id=?", (sid,))


def scope_event(db: Connection, issue: dict, event: int, sid: int, action: str, sp: int | None):
    db.execute("""INSERT INTO sprint_scope_history
                  (project_id,sprint_id,issue_id,event_id,action,old_sp,new_sp)
                  VALUES(?,?,?,?,?,?,?)""",
               (issue["project_id"], sid, issue["id"], event, action,
                None if action == "add" else issue["sp"], None if action == "remove" else sp))
    touch_sprint(db, sid)


def start_sprint(db: Connection, pid: int, sid: int, baseline: int | None):
    event = audit(db, pid, "sprint.started", {"sprint_id": sid, "baseline_sp": baseline})
    db.execute("""UPDATE sprints SET state='active',version=version+1,start_event=?,baseline_sp=?
                  WHERE id=?""", (event, baseline, sid))


def sprint_acceptances(db: Connection, sprint: dict) -> dict[int, dict]:
    # Event IDs disambiguate multiple changes on the same virtual day.
    rows = db.execute("""
        SELECT i.id, min(h.event_id) AS first_done, max(h.event_id) AS last_done,
               max(:start_event, (SELECT max(event_id) FROM sprint_scope_history
                    WHERE sprint_id=:id AND issue_id=i.id AND action='add')) AS joined
        FROM issues i JOIN issue_status_history h ON i.id=h.issue_id
        WHERE i.sprint_id=:id AND h.new_status='done'
        GROUP BY i.id""", sprint)
    return {row["id"]: dict(row) for row in rows}


def snapshot(db: Connection, issue: dict, credit: int | None, acceptance: int | None):
    db.execute("""INSERT INTO sprint_snapshots(project_id,sprint_id,issue_id,status,sp,credit,acceptance_event,delivered_title)
                  VALUES(:project_id,:sprint_id,:id,:code,:sp,:credit,:event,:delivered)""",
               issue | dict(credit=credit, event=acceptance, delivered=issue["title"] if acceptance else None))


def close_sprint(db: Connection, pid: int, sid: int, returned: list[int]):
    event = audit(db, pid, "sprint.closed", {"sprint_id": sid, "returned": returned})
    db.execute("UPDATE sprints SET state='closed',version=version+1,close_event=? WHERE id=?", (event, sid))


def scrum_rules(db: Connection, pid: int) -> dict:
    row = db.execute("SELECT * FROM scrum_rules WHERE project_id=? ORDER BY version DESC LIMIT 1",
                     (pid,)).fetchone()
    return dict(row) if row else dict(version=1, product_goal="", dor="", dod="")


def save_rules(db: Connection, pid: int, values: dict):
    event = audit(db, pid, "scrum.rules", values)
    db.execute("""INSERT INTO scrum_rules(project_id,version,product_goal,dor,dod,event_id)
                  VALUES(:pid,:version,:product_goal,:dor,:dod,:event)""",
               values | {"pid": pid, "event": event})


def poker_round(db: Connection, issue: dict) -> dict:
    row = db.execute("""SELECT * FROM poker_rounds WHERE issue_id=? AND project_id=?
                        ORDER BY id DESC LIMIT 1""", (issue["id"], issue["project_id"])).fetchone()
    if not row:
        return dict(revision=0, count=0, open=False, revealed=False)
    votes = db.execute("SELECT card,event_id FROM poker_votes WHERE round_id=? ORDER BY position",
                       (row["id"],)).fetchall()
    revealed = len(votes) == row["seats"]
    current = row["issue_version"] == issue["version"] and row["agreement"] is None
    return dict(row) | dict(revision=row["agreement"] or votes[-1]["event_id"],
                            count=len(votes), open=current, revealed=revealed,
                            cards=[v["card"] for v in votes] if revealed else [])


def vote(db: Connection, issue: dict, latest: dict, card: int, seats: int | None):
    pid, iid = issue["project_id"], issue["id"]
    if seats is not None:
        rid = audit(db, pid, "poker.started", {"seats": seats, "version": issue["version"]}, iid)
        db.execute("""INSERT INTO poker_rounds(id,project_id,issue_id,issue_version,seats)
                      VALUES(?,?,?,?,?)""", (rid, pid, iid, issue["version"], seats))
        position = 1
    else:
        rid, position = latest["id"], latest["count"] + 1
    event = audit(db, pid, "poker.voted", {"round": rid, "position": position}, iid)
    db.execute("INSERT INTO poker_votes(round_id,position,card,event_id) VALUES(?,?,?,?)",
               (rid, position, card, event))


def agreement(db: Connection, issue: dict, rid: int, sp: int):
    event = audit(db, issue["project_id"], "poker.agreed", {"round": rid, "sp": sp}, issue["id"])
    db.execute("UPDATE poker_rounds SET agreement=?,sp=? WHERE id=?", (event, sp, rid))


def phase_plan(db: Connection, pid: int) -> dict:
    plan = db.execute("SELECT version, approved_on FROM phase_plans WHERE project_id=?", (pid,)).fetchone()
    phases = [dict(row, changes=[], pending=None) for row in db.execute(
        "SELECT * FROM project_phases WHERE project_id=? ORDER BY position", (pid,))]
    for change in db.execute("SELECT * FROM phase_changes WHERE project_id=? ORDER BY id DESC", (pid,)):
        phase = phases[change["position"] - 1]
        phase["changes"].append(dict(change))
        if not change["decision"]:
            phase["pending"] = dict(change)
    return {"version": plan["version"] if plan else 1, "approved_on": plan and plan["approved_on"],
            "phases": phases}


def save_phase_action(db: Connection, pid: int, action: str, values: dict, day: str) -> None:
    params = values | {"pid": pid, "day": day, "action": action}
    db.execute("""INSERT INTO phase_plans(project_id, version) VALUES (?, 2)
                  ON CONFLICT(project_id) DO UPDATE SET version=version+1""", (pid,))
    if action == "add":
        db.execute("""INSERT INTO project_phases(project_id,position,name,milestone,criteria,original_due,due)
                      VALUES (:pid,:position,:name,:milestone,:criteria,:due,:due)""", params)
    elif action == "remove":
        db.execute("DELETE FROM project_phases WHERE project_id=:pid AND position=:position", params)
    elif action == "baseline":
        db.execute("UPDATE phase_plans SET approved_on=:day WHERE project_id=:pid", params)
    elif action == "gate":
        db.execute("""UPDATE project_phases SET accepted_on=:day,evidence=:evidence
                      WHERE project_id=:pid AND position=:position""", params)
    elif action == "request":
        db.execute("""INSERT INTO phase_changes(project_id,position,requested_on,reason,previous_due,due)
                      VALUES (:pid,:position,:day,:reason,:previous_due,:due)""", params)
    elif action in ("approve", "reject"):
        db.execute("""UPDATE phase_changes SET decision=:action,decided_on=:day
                      WHERE project_id=:pid AND id=:change_id AND decision IS NULL""", params)
        if action == "approve":
            db.execute("""UPDATE project_phases SET due=:due
                          WHERE project_id=:pid AND position=:position""", params)
    audit(db, pid, "phase." + action, values)


def linked_requirements(db, issue):
    return db.execute("""SELECT l.number, l.revision FROM requirement_issue_links l
                         WHERE l.project_id=? AND l.issue_id=? AND l.revision=(
                           SELECT MAX(v.revision) FROM requirement_versions v
                           WHERE v.project_id=l.project_id AND v.number=l.number)
                         ORDER BY l.number""", (issue["project_id"], issue["id"])).fetchall()


def requirement_plan(db, pid):
    goals = db.execute("SELECT * FROM smart_goals WHERE project_id=? ORDER BY version DESC", (pid,))
    groups = {}
    versions = {}
    for row in db.execute("""SELECT * FROM requirement_versions WHERE project_id=?
                             ORDER BY number DESC, revision DESC""", (pid,)):
        item = dict(row, issues=[])
        versions[row["number"], row["revision"]] = item
        groups.setdefault(row["number"], []).append(item)
    for link in db.execute("""SELECT l.number, l.revision, i.number AS issue_number
                              FROM requirement_issue_links l JOIN issues i ON i.id=l.issue_id
                              WHERE l.project_id=? ORDER BY i.number""", (pid,)):
        versions[link["number"], link["revision"]]["issues"].append(link["issue_number"])
    return {"goals": [dict(g) for g in goals], "groups": groups}


def requirement_issues(db, pid):
    return db.execute("SELECT id, number, title FROM issues WHERE project_id=? ORDER BY number", (pid,)).fetchall()


def save_requirement(db, pid, action, values, day, issue_ids):
    params = dict(values, pid=pid, day=day)
    db.execute("UPDATE projects SET version=version+1 WHERE id=?", (pid,))
    if action == "goal":
        db.execute("""INSERT INTO smart_goals(project_id,version,specific,measurable,achievable,relevant,due)
                      VALUES (:pid,:version,:specific,:measurable,:achievable,:relevant,:due)""", params)
        db.execute("UPDATE projects SET goal=:specific WHERE id=:pid", params)
    elif action == "approve":
        db.execute("""UPDATE requirement_versions SET approved_on=:day
                      WHERE project_id=:pid AND number=:number AND revision=:revision""", params)
    else:
        if action == "add":
            db.execute("INSERT INTO requirements(project_id,number) VALUES (:pid,:number)", params)
        db.execute("""INSERT INTO requirement_versions(project_id,number,revision,kind,statement,criteria,created_on)
                      VALUES (:pid,:number,:revision,:kind,:statement,:criteria,:day)""", params)
        db.executemany("""INSERT INTO requirement_issue_links(project_id,number,revision,issue_id)
                          VALUES (:pid,:number,:revision,:issue_id)""",
                       (dict(params, issue_id=i) for i in issue_ids))
    audit(db, pid, "requirement." + action, values)


def workday_issues(db, workspace):
    return [dict(row) for row in db.execute("""
        SELECT p.key, i.project_id, i.number, i.title, i.priority, i.assignee, i.due_date,
               s.name AS state, b.reason
        FROM projects p JOIN issues i ON i.project_id=p.id
        JOIN workflow_states s ON s.id=i.state_id
        LEFT JOIN issue_blockers b ON b.issue_id=i.id AND b.resolved_date IS NULL
        WHERE p.workspace_id=? AND s.category IN ('pending','active')
          AND (i.assignee='user' OR i.due_date IS NOT NULL OR b.issue_id IS NOT NULL)
        ORDER BY i.due_date IS NULL, i.due_date, p.id, i.rank
    """, (workspace,))]
