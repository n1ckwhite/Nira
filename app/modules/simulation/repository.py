def save_instance(db, workspace, pid, scenario, raw, day, event):
    db.execute("""INSERT INTO scenarios(schema_version,template_json)
                  VALUES (?,?) ON CONFLICT(template_json) DO NOTHING""", (scenario.schema_version, raw))
    db.execute("""INSERT INTO scenario_instances(workspace_id,project_id,scenario_id,seed,start_day,event_id)
                  SELECT ?,?,id,?,?,? FROM scenarios WHERE template_json=?""",
               (workspace, pid, scenario.seed, day, event, raw))
