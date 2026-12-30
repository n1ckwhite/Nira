"""Materialize only events that have fired, inside the caller's day transaction."""
import json
from datetime import date, timedelta

from app.modules.projects import repository as projects
from app.modules.projects.schemas import IssueCreate
from app.modules.projects.service import NotFound, StaleVersion

from .rules import draw
from .scenarios import parse_scenario


def instances(db, workspace):
    rows = db.execute("""
        SELECT i.*,s.template_json,e.payload FROM scenario_instances i
        JOIN scenarios s ON s.id=i.scenario_id JOIN domain_events e ON e.id=i.event_id
        JOIN projects p ON p.id=i.project_id
        WHERE i.workspace_id=? AND p.state IN ('Draft','Planning','Active') ORDER BY i.project_id
    """, (workspace,))
    return [(row, parse_scenario(row["template_json"].encode()).rules, json.loads(row["payload"])["issues"])
            for row in rows]


def trigger(db, instance, rule, day):
    pid = instance["project_id"]
    elapsed = (day - date.fromisoformat(instance["start_day"])).days
    if elapsed < rule.offset or (rule.type == "scenario" and elapsed != rule.offset):
        return None
    cause = dict(source_event=instance["event_id"], occurrence=1)
    if rule.type == "decision":
        decision = db.execute("""
            SELECT s.resolved_event FROM simulation_events s JOIN domain_events e ON e.id=s.resolved_event
            WHERE s.project_id=? AND s.rule_id=? AND s.outcome=? AND e.virtual_date=?
        """, (pid, rule.source, rule.answer, day.isoformat())).fetchone()
        if not decision:
            return None
        cause.update(source_event=decision[0], answer=rule.answer)
    if rule.type == "random":
        prior = db.execute("""SELECT occurrence,day FROM simulation_events WHERE project_id=? AND rule_id=?
                              ORDER BY occurrence DESC LIMIT 1""", (pid, rule.id)).fetchone()
        if prior:
            if (day - date.fromisoformat(prior["day"])).days <= rule.cooldown:
                return None
            cause["occurrence"] = prior["occurrence"] + 1
        roll = draw(instance["seed"], day.isoformat(), rule.id, cause["occurrence"])
        if roll >= rule.probability:
            return None
        cause.update(roll=roll, probability=rule.probability)
    return cause


def emit(db, instance, issues, rule, day, cause):
    pid = instance["project_id"]

    def audit(kind, payload, iid=None):
        return db.execute("""INSERT INTO domain_events(workspace_id,project_id,issue_id,actor,
                             event_type,payload,virtual_date) VALUES (?,?,?,'simulation',?,?,?)""",
                          (instance["workspace_id"], pid, iid, kind, json.dumps(payload), day)).lastrowid

    iid = None
    if rule.effect == "blocker":
        iid = issues[rule.issue - 1]
        issue = db.execute("""
            SELECT i.*,s.code FROM issues i JOIN workflow_states s ON s.id=i.state_id
            WHERE i.project_id=? AND i.id=? AND s.category IN ('pending','active')
              AND NOT EXISTS (SELECT 1 FROM issue_blockers WHERE issue_id=i.id AND resolved_date IS NULL)
        """, (pid, iid)).fetchone()
        if not issue:
            return None
        if not projects.apply_move(db, pid, issue, issue["state_id"], rule.message, day, issue["rank"]):
            raise StaleVersion
        if issue["sprint_id"]:
            projects.touch_sprint(db, issue["sprint_id"])
        payload = {"from": issue["code"], "to": issue["code"], "version": issue["version"] + 1,
                   "blocked": True, "reason": rule.message}
        cause["effect_event"] = audit("issue.blocked", payload, iid)
    elif rule.effect in ("demand", "defect"):
        task = IssueCreate(title=rule.message, priority="Medium",
                           type="Bug" if rule.effect == "defect" else "Story")
        iid, number = projects.insert_issue(db, pid, task)
        cause["effect_event"] = audit("issue.created", task.model_dump() | dict(number=number, state="backlog"), iid)

    event = audit("simulation.event", dict(cause, rule_id=rule.id, type=rule.type, phase=rule.phase,
                                            effect=rule.effect, visibility=rule.visibility), iid)
    auto = rule.resolution == "auto"
    db.execute("""INSERT INTO simulation_events(event_id,project_id,rule_id,occurrence,day,visibility,
                  message,issue_id,resolution,outcome,resolved_event) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
               (event, pid, rule.id, cause["occurrence"], day, rule.visibility, rule.message, iid,
                rule.resolution, "auto" if auto else None, event if auto else None))
    return event


def run_phase(db, plans, day, phase):
    fired = []
    for instance, rules, issues in plans:
        for rule in rules:
            if rule.phase != phase:
                continue
            cause = trigger(db, instance, rule, day)
            if cause:
                event = emit(db, instance, issues, rule, day.isoformat(), cause)
                if event:
                    fired.append(event)
    return fired


def skipped_days(db, plans, day, following):
    following = date.fromisoformat(following)
    day += timedelta(days=1)
    while day < following:
        for phase in ("before_work", "after_work"):
            run_phase(db, plans, day, phase)
        day += timedelta(days=1)


def visible(db, workspace):
    # The projects overview remains readable during upgrades from earlier schemas.
    if not db.execute("SELECT 1 FROM schema_migrations WHERE version=22").fetchone():
        return []
    return [dict(row) for row in db.execute("""
        SELECT s.event_id,s.day,s.message,s.project_id,p.key,s.resolution,s.outcome,i.number
        FROM simulation_events s JOIN projects p ON p.id=s.project_id
        LEFT JOIN issues i ON i.id=s.issue_id
        WHERE p.workspace_id=? AND s.visibility='visible'
        ORDER BY s.resolved_event IS NOT NULL,s.event_id DESC
    """, (workspace,))]


def resolve(db, workspace, event_id, answer, expected_day):
    row = db.execute("""SELECT s.*,w.virtual_date FROM simulation_events s JOIN projects p ON p.id=s.project_id
                        JOIN workspaces w ON w.id=p.workspace_id
                        WHERE w.id=? AND s.event_id=? AND s.visibility='visible'""",
                     (workspace, event_id)).fetchone()
    if not row:
        raise NotFound
    if answer not in {"ack": ("ack",), "choice": ("accept", "decline")}.get(row["resolution"], ()):
        raise ValueError("Invalid answer")
    if row["outcome"] == answer:
        return row["resolved_event"]
    if row["outcome"] or expected_day != row["virtual_date"]:
        raise StaleVersion
    decision = projects.audit(db, row["project_id"], "simulation.resolved", dict(event_id=event_id, answer=answer))
    db.execute("UPDATE simulation_events SET outcome=?,resolved_event=? WHERE event_id=?",
               (answer, decision, event_id))
    return decision
