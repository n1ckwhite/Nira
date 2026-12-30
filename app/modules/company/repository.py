from .schemas import rubles


def company(db, workspace):
    row = db.execute("SELECT name,version FROM companies WHERE workspace_id=?", (workspace,)).fetchone()
    return dict(row) if row else dict(name=None, version=1)


def directory(db, workspace):
    people = {}
    for row in db.execute("SELECT * FROM employees WHERE workspace_id=? ORDER BY name,id", (workspace,)):
        people[row["id"]] = dict(row, rate=rubles(row["rate_kopecks"]), skills=[], projects={})
    for eid, skill in db.execute("""SELECT s.employee_id,s.skill FROM employee_skills s
            JOIN employees e ON e.id=s.employee_id WHERE e.workspace_id=? ORDER BY s.skill""", (workspace,)):
        people[eid]["skills"].append(skill)
    for person in people.values():
        person["skills"] = ", ".join(person["skills"])
    for eid, pid, key in db.execute("""SELECT m.employee_id,p.id,p.key FROM project_members m
            JOIN projects p ON p.id=m.project_id WHERE m.workspace_id=? AND m.left_event IS NULL
            ORDER BY p.key""", (workspace,)):
        people[eid]["projects"][pid] = key
    return people


def save_profile(db, workspace, values):
    params = dict(values, workspace=workspace)
    if "employee_id" in values:
        eid = values["employee_id"]
        db.execute("""UPDATE employees SET name=:name,role=:role,seniority=:seniority,persona=:persona,
                      rate_kopecks=:rate_kopecks,productivity=:productivity,morale=:morale,fatigue=:fatigue
                      WHERE workspace_id=:workspace AND id=:employee_id""", params)
        db.execute("DELETE FROM employee_skills WHERE employee_id=?", (eid,))
    else:
        eid = db.execute("""INSERT INTO employees(workspace_id,name,role,seniority,persona,rate_kopecks,
                           productivity,morale,fatigue) VALUES (:workspace,:name,:role,:seniority,:persona,
                           :rate_kopecks,:productivity,:morale,:fatigue)""", params).lastrowid
    db.executemany("INSERT INTO employee_skills(employee_id,skill) VALUES (?,?)",
                   [(eid, skill) for skill in values["skills"].split(", ") if skill])
    return eid


def record_change(db, workspace, pid, action, values, event):
    if action == "company":
        db.execute("""INSERT INTO companies(workspace_id,name,version) VALUES (?,?,2)
                      ON CONFLICT(workspace_id) DO UPDATE SET name=excluded.name,version=version+1""",
                   (workspace, values["name"]))
        return
    eid = values["employee_id"]
    if action in ("create", "join"):
        db.execute("""INSERT INTO project_members(workspace_id,project_id,employee_id,joined_event)
                      VALUES (?,?,?,?)""", (workspace, pid, eid, event))
    elif action == "leave":
        db.execute("""UPDATE project_members SET left_event=? WHERE workspace_id=? AND project_id=?
                      AND employee_id=? AND left_event IS NULL""", (event, workspace, pid, eid))
    elif action in ("deactivate", "activate"):
        db.execute("UPDATE employees SET active=? WHERE workspace_id=? AND id=?",
                   (action == "activate", workspace, eid))
    db.execute("UPDATE companies SET version=version+1 WHERE workspace_id=?", (workspace,))
