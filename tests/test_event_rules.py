import json
import sqlite3

import pytest

from app.db.connection import connect
from app.db.migrate import migrate
from app.modules.projects.schemas import IssueMove, WorkPlan
from app.modules.projects.service import IssueService, ProjectService
from app.modules.simulation import service
from app.modules.simulation.scenarios import parse_scenario

DAY = "2032-05-03"
NOTICE = dict(id="news", type="scenario", phase="after_work", offset=0, message="Новость")


def instance(tmp_path, monkeypatch, rules, seed=26001):
    template = json.loads(service.SAAS.read_bytes())
    source = tmp_path / "source.json"
    template.pop("rules")
    if rules is not None:
        template["rules"] = rules
    source.write_text(json.dumps(template | dict(seed=seed)))
    monkeypatch.setattr(service, "SAAS", source)
    path = tmp_path / "workspace.db"
    migrate(path)
    scenarios = service.ScenarioService(path)
    scenarios.instantiate({"preview": scenarios.preview()["preview"]})
    source.unlink()
    return path


def test_rule_validation():
    template = json.loads(service.SAAS.read_bytes())
    for bad in ([NOTICE, NOTICE], [NOTICE | dict(effect="sql")], [NOTICE | dict(offset=True)],
                [NOTICE | dict(type="random", probability=101)], [NOTICE | dict(effect="blocker", issue=4)],
                [NOTICE | dict(visibility="hidden", resolution="choice")],
                [NOTICE | dict(type="decision", source="missing", answer="accept")]):
        with pytest.raises(ValueError):
            parse_scenario(json.dumps(template | dict(rules=bad)).encode())


def test_before_work_blocker_rollback_and_unblock(tmp_path, monkeypatch):
    rule = NOTICE | dict(phase="before_work", effect="blocker", issue=1, resolution="unblock")
    path = instance(tmp_path, monkeypatch, [rule])
    issues = IssueService(path)
    issues.plan_work(1, 1, WorkPlan(expected_version=1, developer=1, reviewer=2, tester=3,
                                    development=60, review=60, qa=60))
    issues.move(1, 1, IssueMove(target="todo", expected_version=2))
    advance = service.SimulationService(path).advance
    with connect(path) as db:
        db.execute("""CREATE TRIGGER fail_day BEFORE UPDATE OF virtual_date ON workspaces
                      BEGIN SELECT RAISE(ABORT, 'fail'); END""")
        with pytest.raises(sqlite3.IntegrityError):
            advance(1, DAY, "a")
        assert not db.execute("SELECT * FROM simulation_events").fetchall()
        assert not db.execute("SELECT * FROM issue_blockers").fetchall()
        db.execute("DROP TRIGGER fail_day")
        day = advance(1, DAY, "a").to_day
        issue = ProjectService(path).detail(1, 1)["issues"][0]
        assert issue["reason"] == "Новость" and not issue["work"]["logs"]
        issues.move(1, 1, IssueMove(target="unblock", expected_version=issue["version"]))
        advance(1, day, "b")
        assert db.execute("SELECT outcome FROM simulation_events").fetchall() == [("unblocked",)]
        assert db.execute("SELECT minutes FROM issue_work_logs").fetchall() == [(60,)]


def test_random_cooldown_skipped_dates_and_retry(tmp_path, monkeypatch):
    rules = [NOTICE | dict(type="random", probability=100, cooldown=2, visibility="hidden"),
             NOTICE | dict(id="never", type="random", probability=0),
             NOTICE | dict(id="weekend", offset=5)]
    path = instance(tmp_path, monkeypatch, rules)
    day = DAY
    for i in range(5):
        sim = service.SimulationService(path)
        result = sim.advance(1, day, str(i))
        assert sim.advance(1, day, str(i)) == result
        day = result.to_day
    with connect(path) as db:
        assert db.execute("""SELECT rule_id,virtual_date FROM simulation_events s
                             JOIN domain_events e ON s.event_id=e.id ORDER BY e.id""").fetchall() == [
            ("news", DAY), ("news", "2032-05-06"), ("weekend", "2032-05-08"), ("news", "2032-05-09")]
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
    assert len(sim.events()) == 1
    with connect(path) as db:
        hidden = db.execute("SELECT event_id FROM simulation_events WHERE visibility='hidden'").fetchone()[0]
    with pytest.raises(service.NotFound):
        sim.resolve(hidden, "ack", day)


@pytest.mark.parametrize("seed,expected", [(26001, [20]), (26003, [])])
def test_seeded_probability_and_ack(tmp_path, monkeypatch, seed, expected):
    rule = NOTICE | dict(type="random", probability=50, resolution="ack", effect="defect")
    path = instance(tmp_path, monkeypatch, [rule], seed)
    sim = service.SimulationService(path)
    day = sim.advance(1, DAY, "draw").to_day
    with connect(path) as db:
        rolls = db.execute("SELECT json_extract(payload,'$.roll') FROM domain_events WHERE event_type='simulation.event'")
        assert [row[0] for row in rolls] == expected
        assert db.execute("SELECT count(*) FROM issues WHERE type='Bug'").fetchone()[0] == len(expected)
    if expected:
        event = sim.events()[0]
        assert event["number"] == 4
        assert sim.resolve(event["event_id"], "ack", day) == sim.resolve(event["event_id"], "ack", day)
        assert sim.events()[0]["outcome"] == "ack"


def test_legacy_template_has_no_events(tmp_path, monkeypatch):
    sim = service.SimulationService(instance(tmp_path, monkeypatch, None))
    assert sim.advance(1, DAY, "legacy").rules_version == 5
    assert sim.events() == []


def test_home_keeps_pending_and_only_recent_visible_notifications(tmp_path, monkeypatch):
    rules = [NOTICE | dict(id="decision", resolution="choice"),
             NOTICE | dict(id="secret", visibility="hidden"),
             NOTICE | dict(id="later", offset=2)]
    rules.extend(NOTICE | dict(id=f"notice{i}") for i in range(7))
    sim = service.SimulationService(instance(tmp_path, monkeypatch, rules))
    day = sim.advance(1, DAY, "open").to_day
    page = sim.home()
    assert len(page["decisions"]) == 1 and page["decisions"][0]["resolution"] == "choice"
    assert len(page["events"]) == 5 and page["events"] == sim.events()[1:6]
    assert len(sim.events()) == 8
    decision_id = page["decisions"][0]["event_id"]
    sim.resolve(decision_id, "decline", day)
    updated = sim.home()
    assert not updated["decisions"]
    assert updated["events"][0]["event_id"] == decision_id
    assert updated["events"][0]["outcome"] == "decline"
    assert updated["events"][1:] == page["events"][:4]


def test_resolution_order_survives_restart_and_duplicate_answer(tmp_path, monkeypatch):
    rules = [NOTICE | dict(id=name, message=name, resolution="ack")
             for name in ("first", "second", "third", "fourth")]
    path = instance(tmp_path, monkeypatch, rules)
    sim = service.SimulationService(path)
    day = sim.advance(1, DAY, "open").to_day
    ids = {e["message"]: e["event_id"] for e in sim.home()["decisions"]}
    sim.resolve(ids["second"], "ack", day)
    sim.resolve(ids["first"], "ack", day)
    sim.resolve(ids["second"], "ack", day)

    page = service.SimulationService(path).home()
    assert [e["message"] for e in page["decisions"]] == ["fourth", "third"]
    assert [e["message"] for e in page["events"]] == ["first", "second"]
    assert ProjectService(path).overview()["events"] == page["decisions"] + page["events"]


def test_inbox_rejects_hidden_and_future_events(tmp_path, monkeypatch):
    from app.modules.communication.service import ConversationService
    from app.modules.projects.service import NotFound

    path = instance(tmp_path, monkeypatch, [NOTICE, NOTICE | dict(id="secret", visibility="hidden")])
    service.SimulationService(path).advance(1, DAY, "inbox")
    inbox = ConversationService(path)
    with connect(path) as db:
        hidden = db.execute("SELECT event_id FROM simulation_events WHERE visibility='hidden'").fetchone()[0]
        visible = db.execute("SELECT event_id FROM simulation_events WHERE visibility='visible'").fetchone()[0]
        assert [i["event_id"] for i in inbox.inbox()["entries"]] == [visible]
        db.execute("UPDATE workspaces SET virtual_date='2032-05-02' WHERE id=1")
        assert not inbox.inbox()["entries"]
        for event in (visible, hidden):
            with pytest.raises(NotFound):
                inbox.inbox(event=event)
            with pytest.raises(NotFound):
                inbox.read_event(event)
        assert not db.execute("SELECT 1 FROM notification_reads").fetchall()
