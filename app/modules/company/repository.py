from .capacity import CapacityError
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
    bump_version(db, workspace)


def workdays(db, workspace, first, last="9999-12-31"):
    return dict(db.execute("""SELECT day,minutes FROM calendar_days
                            WHERE workspace_id=? AND day BETWEEN ? AND ? ORDER BY day""",
                           (workspace, first, last)))


def entries(db, workspace, first, last):
    rows = db.execute("""SELECT c.*, p.key AS project_key FROM capacity_entries c
                         LEFT JOIN projects p ON c.project_id=p.id
                         WHERE c.workspace_id=? AND c.day BETWEEN ? AND ?
                         ORDER BY c.day,c.employee_id,c.start_minute,c.kind,p.key""", (workspace, first, last))
    result = {}
    for row in rows:
        result.setdefault((row["day"], row["employee_id"]), []).append(dict(row))
    return result


def has_reservations(db, workspace, pid, eid, today):
    return db.execute("""SELECT 1 FROM capacity_entries WHERE workspace_id=? AND employee_id=?
                         AND project_id=? AND day>=? LIMIT 1""", (workspace, eid, pid, today)).fetchone()


def pending_commitment(db, workspace, eid, today):
    return db.execute("""SELECT day,kind FROM capacity_entries
                         WHERE workspace_id=? AND employee_id=? AND day>=?
                         AND kind IN ('other','overtime') ORDER BY day,kind LIMIT 1""",
                      (workspace, eid, today)).fetchone()


def set_workday(db, workspace, day, minutes):
    db.execute("""INSERT INTO calendar_days(workspace_id,day,minutes) VALUES (?,?,?)
                  ON CONFLICT(workspace_id,day) DO UPDATE SET minutes=excluded.minutes""",
               (workspace, day, minutes))
    # A previously rendered Gantt plan may now differ from the plan to be captured.
    db.execute("UPDATE projects SET version=version+1 WHERE workspace_id=?", (workspace,))


def set_entry(db, workspace, eid, day, kind, pid, start, minutes):
    slot = (workspace, eid, day, kind, pid, start)
    if kind == "meeting":
        current = db.execute("""SELECT * FROM capacity_entries WHERE workspace_id=? AND employee_id=?
                             AND day=? AND kind=? AND project_id=? AND start_minute=?""", slot).fetchone()
        if current and dict(current).get("meeting_id"):
            raise CapacityError("Общую встречу можно отменить только на странице встречи.")
    db.execute("""DELETE FROM capacity_entries WHERE workspace_id=? AND employee_id=? AND day=?
                  AND kind=? AND project_id IS ? AND start_minute=?""", slot)
    if minutes:
        db.execute("""INSERT INTO capacity_entries(workspace_id,employee_id,day,kind,project_id,start_minute,minutes)
                      VALUES (?,?,?,?,?,?,?)""", (*slot, minutes))


def bump_version(db, workspace):
    db.execute("UPDATE companies SET version=version+1 WHERE workspace_id=?", (workspace,))


def active_employees(db, workspace):
    return [row[0] for row in db.execute("""SELECT id FROM employees
                                           WHERE workspace_id=? AND active=1 ORDER BY id""", (workspace,))]


def next_overtime_day(db, workspace, after):
    return db.execute("""SELECT MIN(day) FROM capacity_entries
                         WHERE workspace_id=? AND day>? AND kind='overtime' AND minutes>0""",
                      (workspace, after)).fetchone()[0]


def reserve_meeting(db, workspace, mid, pid, members, day, start, minutes):
    db.executemany("""INSERT INTO capacity_entries
        (workspace_id,employee_id,day,kind,project_id,start_minute,minutes,meeting_id)
        VALUES (?,?,?,'meeting',?,?,?,?)""",
        [(workspace, eid, day, pid, start, minutes, mid) for eid in members])


def release_meeting(db, workspace, mid):
    db.execute("DELETE FROM capacity_entries WHERE workspace_id=? AND meeting_id=?", (workspace, mid))
    bump_version(db, workspace)


def upcoming_meetings(db, workspace, day):
    if db.execute("SELECT 1 FROM schema_migrations WHERE version=24").fetchone():
        return [dict(row) for row in db.execute("""
            SELECT c.project_id,p.key,c.day,c.start_minute,c.minutes,c.meeting_id,
                   COALESCE(m.title,e.name) AS name,COUNT(*) OVER () AS total
            FROM capacity_entries c JOIN projects p ON p.id=c.project_id
            JOIN employees e ON e.id=c.employee_id LEFT JOIN meetings m ON m.id=c.meeting_id
            WHERE c.workspace_id=? AND c.kind='meeting' AND c.day>=? AND e.active=1
              AND (m.state IS NULL OR m.state='open')
            GROUP BY c.meeting_id,CASE WHEN c.meeting_id IS NULL THEN c.rowid END
            ORDER BY c.day,c.start_minute,c.project_id,MIN(c.employee_id) LIMIT 5
        """, (workspace, day))]
    return [dict(row) for row in db.execute("""
        SELECT c.project_id,p.key,c.day,c.start_minute,c.minutes,e.name,COUNT(*) OVER () AS total
        FROM capacity_entries c JOIN projects p ON p.id=c.project_id
        JOIN employees e ON e.id=c.employee_id
        WHERE c.workspace_id=? AND c.kind='meeting' AND c.day>=? AND e.active=1
        ORDER BY c.day,c.start_minute,c.project_id,c.employee_id LIMIT 5
    """, (workspace, day))]
