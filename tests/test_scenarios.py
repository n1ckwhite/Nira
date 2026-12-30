import json

import pytest

from app.db.connection import connect
from app.db.migrate import MIGRATIONS, migrate
from app.modules.simulation.scenarios import parse_scenario
from app.modules.simulation.service import SAAS, ScenarioService


@pytest.mark.parametrize("changes", [
    {"schema_version": 2}, {"schema_version": True}, {"seed": -1}, {"seed": "1"},
    {"seed": 2**63}, {"start_day": "2032-02-31"}, {"team": []}, {"backlog": []},
    {"rules": [{"eval": "invalid"}]}, {"company": "   "},
])
def test_scenario_rejects_invalid_fields(changes):
    template = json.loads(SAAS.read_bytes())
    with pytest.raises(ValueError):
        parse_scenario(json.dumps(template | changes).encode())


def test_scenario_nested_validation():
    raw = SAAS.read_bytes()
    for bad in (raw.replace(b'"BE"', b'"UNKNOWN"'), raw.replace(b'"High"', b'"URGENT"'),
                raw.replace(b'"Kanban"', b'"Kanban","sql":"invalid"'),
                raw.replace(b'"seed":', b'"seed":1,"seed":'), raw + b' ' * 65536):
        with pytest.raises(ValueError):
            parse_scenario(bad)


def test_scenario_upgrade_and_restore(tmp_path):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    for script in sorted(MIGRATIONS.glob("*.sql"))[:18]:
        (scripts / script.name).write_bytes(script.read_bytes())
    path = tmp_path / "test.sqlite3"
    migrate(path, scripts)
    with connect(path) as db:
        db.execute("""INSERT INTO workspaces(id,name,virtual_date) VALUES(1,'NIRA','2032-06-07')
                      ON CONFLICT(id) DO UPDATE SET virtual_date='2032-06-07'""")
    before = set(tmp_path.glob("*.bak"))
    script = MIGRATIONS / "019_scenarios.sql"
    (scripts / script.name).write_bytes(script.read_bytes())
    migrate(path, scripts)
    backup, = set(tmp_path.glob("*.bak")) - before
    with connect(backup) as source, connect(tmp_path / "restored.db") as restored:
        source.backup(restored)
        assert restored.execute("SELECT MAX(version) FROM schema_migrations").fetchone() == (18,)
        assert restored.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert restored.execute("SELECT virtual_date FROM workspaces").fetchone() == ("2032-06-07",)
    service = ScenarioService(path)
    service.instantiate({"preview": service.preview()["preview"]})
    with connect(path) as db:
        assert db.execute("SELECT start_day FROM scenario_instances").fetchone() == ("2032-06-07",)
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
