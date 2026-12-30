import json

from app.modules.projects.repository import WORKSPACE


def contacts(db):
    return [dict(row) for row in db.execute("""
        SELECT p.key, p.id AS project, e.id AS employee, e.name, e.role
        FROM project_members m JOIN projects p ON p.id=m.project_id
        JOIN employees e ON e.id=m.employee_id
        WHERE m.workspace_id=? AND m.left_event IS NULL AND e.active=1
        ORDER BY p.key,e.name,e.id
    """, (WORKSPACE,))]


def threads(db, day):
    return [dict(row) for row in db.execute("""
        SELECT c.id, p.key, c.project_id AS project, e.id AS employee, e.name,e.role,
               MAX(m.event_id) AS event_id, MAX(d.virtual_date) AS day, MAX(m.seq) AS last_seq,
               SUM(m.speaker<>0 AND m.seq>c.read_through) AS unread
        FROM conversations c JOIN projects p ON p.id=c.project_id
        JOIN employees e ON e.id=c.dm_employee_id
        JOIN messages m ON m.conversation_id=c.id JOIN domain_events d ON d.id=m.event_id
        WHERE c.workspace_id=? AND d.virtual_date<=? GROUP BY c.id
    """, (WORKSPACE, day))]


def transcript(db, cid, day):
    return [dict(row) for row in db.execute("""
        SELECT m.seq,m.speaker,m.body,d.virtual_date AS day
        FROM messages m JOIN domain_events d ON d.id=m.event_id
        WHERE m.conversation_id=? AND d.virtual_date<=? ORDER BY m.seq
    """, (cid, day))]


def notifications(db, day):
    return [dict(row) for row in db.execute("""
        SELECT s.event_id,s.day,s.message,s.project_id AS project,p.key,i.number,
               r.event_id IS NULL AS unread, s.resolution,s.outcome
        FROM simulation_events s JOIN projects p ON p.id=s.project_id
        LEFT JOIN issues i ON i.id=s.issue_id LEFT JOIN notification_reads r ON r.event_id=s.event_id
        WHERE p.workspace_id=? AND s.visibility='visible' AND s.day<=?
    """, (WORKSPACE, day))]


def conversation(db, project, employee):
    return db.execute("""SELECT id,read_through FROM conversations
                         WHERE workspace_id=? AND project_id=? AND dm_employee_id=?""",
                      (WORKSPACE, project, employee)).fetchone()


def create(db, project, employee):
    cid = db.execute("""INSERT INTO conversations(workspace_id,project_id,dm_employee_id)
                        VALUES (?,?,?)""", (WORKSPACE, project, employee)).lastrowid
    db.executemany("""INSERT INTO conversation_participants
                      (workspace_id,project_id,conversation_id,speaker,employee_id) VALUES (?,?,?,?,?)""",
                   [(WORKSPACE, project, cid, 0, None), (WORKSPACE, project, cid, employee, employee)])
    return cid


def append(db, project, cid, speaker, body, command_id, *, replies=None):
    seq = db.execute("SELECT COALESCE(MAX(seq),0)+1 FROM messages WHERE conversation_id=?", (cid,)).fetchone()[0]
    payload = dict(conversation_id=cid, seq=seq, speaker=speaker)
    if replies:
        payload["replies"] = replies
    event = db.execute("""INSERT INTO domain_events(workspace_id,project_id,actor,event_type,payload,virtual_date)
                          SELECT id,?,?,'message.sent',?,virtual_date FROM workspaces WHERE id=?""",
                       (project, 'user' if not speaker else 'employee',
                        json.dumps(payload), WORKSPACE)).lastrowid
    db.execute("""INSERT INTO messages(event_id,workspace_id,project_id,conversation_id,seq,speaker,body,command_id)
                  VALUES (?,?,?,?,?,?,?,?)""", (event, WORKSPACE, project, cid, seq, speaker, body, command_id))


def previous(db, command_id):
    return db.execute("""SELECT conversation_id,speaker,body FROM messages
                         WHERE workspace_id=? AND command_id=?""", (WORKSPACE, command_id)).fetchone()


def active(db, project, employee):
    return db.execute("""SELECT 1 FROM project_members m JOIN employees e ON e.id=m.employee_id
                         WHERE m.workspace_id=? AND m.project_id=? AND m.employee_id=?
                         AND m.left_event IS NULL AND e.active=1""", (WORKSPACE, project, employee)).fetchone()


def mark_thread(db, cid, through, day):
    return db.execute("""UPDATE conversations SET read_through=? WHERE id=? AND workspace_id=?
                         AND EXISTS (SELECT 1 FROM messages m JOIN domain_events d ON d.id=m.event_id
                                     WHERE m.conversation_id=? AND m.seq=? AND d.virtual_date<=?)""",
                      (through, cid, WORKSPACE, cid, through, day)).rowcount


def mark_notification(db, event, audit):
    db.execute("INSERT INTO notification_reads(event_id,read_event) VALUES (?,?)", (event, audit))


def available(db, version):
    return db.execute("SELECT 1 FROM schema_migrations WHERE version=?", (version,)).fetchone() is not None


def meetings(db, mid=None):
    rows = db.execute("""SELECT m.*,p.key FROM meetings m JOIN projects p ON p.id=m.project_id
                         WHERE m.workspace_id=? AND (? IS NULL OR m.id=?)
                         ORDER BY m.state='open' DESC,m.day DESC,m.start_minute DESC,m.id DESC""",
                      (WORKSPACE, mid, mid))
    return [dict(row) for row in rows]


def roster(db, mid):
    return {row["id"]: dict(row) for row in db.execute("""
        SELECT e.id,e.name,e.role,(e.active=1 AND EXISTS (
            SELECT 1 FROM project_members pm WHERE pm.workspace_id=cp.workspace_id
            AND pm.project_id=cp.project_id AND pm.employee_id=e.id AND pm.left_event IS NULL
        )) AS eligible FROM conversation_participants cp
        JOIN employees e ON e.id=cp.employee_id
        WHERE cp.workspace_id=? AND cp.conversation_id=? ORDER BY e.name,e.id""", (WORKSPACE, mid))}


def create_meeting(db, pid, members, plan, start):
    mid = db.execute("INSERT INTO conversations(workspace_id,project_id) VALUES (?,?)",
                     (WORKSPACE, pid)).lastrowid
    db.executemany("""INSERT INTO conversation_participants
                      (workspace_id,project_id,conversation_id,speaker,employee_id) VALUES (?,?,?,?,?)""",
                   [(WORKSPACE, pid, mid, eid, eid or None) for eid in [0, *members]])
    db.execute("""INSERT INTO meetings(id,workspace_id,project_id,title,agenda,day,start_minute,minutes)
                  VALUES (?,?,?,?,?,?,?,?)""",
               (mid, WORKSPACE, pid, plan.title, plan.agenda, plan.day, start, plan.minutes))
    return mid


def revise(db, mid, state, minutes_text, decisions):
    db.execute("""UPDATE meetings SET state=?,minutes_text=?,decisions=?,version=version+1
                  WHERE workspace_id=? AND id=?""", (state, minutes_text, decisions, WORKSPACE, mid))


def actions(db, mid):
    return [dict(row) for row in db.execute("SELECT * FROM action_items WHERE meeting_id=? ORDER BY id", (mid,))]


def propose(db, mid, item):
    return db.execute("""INSERT INTO action_items(meeting_id,summary,owner,due) VALUES (?,?,?,?)""",
                      (mid, item.summary, item.owner, item.due)).lastrowid


def transition(db, mid, item, before, after):
    return db.execute("UPDATE action_items SET status=? WHERE meeting_id=? AND id=? AND status=?",
                      (after, mid, item, before)).rowcount


def previous_recipient(db, command_id):
    row = db.execute("""SELECT d.payload FROM messages m JOIN domain_events d ON d.id=m.event_id
                        WHERE m.workspace_id=? AND m.command_id=?""", (WORKSPACE, command_id)).fetchone()
    return json.loads(row[0]).get("replies", {}).get("recipient")


def recent(db, cid, day):
    return db.execute("""SELECT m.conversation_id,m.seq,m.speaker,m.body,m.command_id,d.virtual_date,d.payload
                         FROM messages m JOIN domain_events d ON d.id=m.event_id
                         WHERE m.workspace_id=? AND m.conversation_id=? AND d.virtual_date<=?
                         ORDER BY m.seq DESC LIMIT 12""", (WORKSPACE, cid, day)).fetchall()


def character(db, cid, speaker):
    return db.execute("""
        SELECT e.name,e.role,e.seniority,e.persona,p.id AS project,p.key,p.name AS project_name,
               c.dm_employee_id,m.state,m.day,m.title,m.agenda
        FROM conversations c JOIN conversation_participants cp ON cp.conversation_id=c.id
        JOIN employees e ON e.id=cp.employee_id
        JOIN projects p ON p.id=c.project_id LEFT JOIN meetings m ON m.id=c.id
        WHERE c.workspace_id=? AND c.id=? AND cp.speaker=? AND e.id=cp.speaker AND e.active=1
    """, (WORKSPACE, cid, speaker)).fetchone()


def own_tasks(db, project, speaker, day):
    return db.execute("""
        SELECT i.number,i.title,s.stage,s.remaining FROM issue_stages s
        JOIN issues i ON i.id=s.issue_id AND i.project_id=s.project_id
        WHERE s.workspace_id=? AND s.project_id=? AND s.employee_id=? AND s.remaining>0
          AND (i.start_date IS NULL OR i.start_date<=?)
        ORDER BY i.rank,i.id,s.stage LIMIT 5
    """, (WORKSPACE, project, speaker, day)).fetchall()


def reply_status(db, request_id):
    return db.execute("""SELECT status,attempt,request_json FROM llm_requests
                         WHERE workspace_id=? AND request_id=?""", (WORKSPACE, request_id)).fetchone()


def proposal_state(db, mid):
    return dict(db.execute("""
        SELECT w.state_version AS expected_state_version, w.virtual_date AS expected_day,
               COALESCE(c.version,1) AS expected_company_version, m.version AS expected_meeting_version,
               p.version AS expected_project_version
        FROM workspaces w LEFT JOIN companies c ON c.workspace_id=w.id
        LEFT JOIN meetings m ON m.workspace_id=w.id AND m.id=?
        LEFT JOIN projects p ON p.workspace_id=w.id AND p.id=m.project_id
        WHERE w.id=?""", (mid, WORKSPACE)).fetchone())


def save_proposal(db, request_id, kind, mid, state):
    db.execute("""INSERT INTO llm_proposals(workspace_id,request_id,kind,meeting_id,expected_state_version,
                  expected_day,expected_company_version,expected_meeting_version,expected_project_version)
                  VALUES (:workspace,:rid,:kind,:mid,:expected_state_version,:expected_day,
                          :expected_company_version,:expected_meeting_version,:expected_project_version)""",
               dict(state, workspace=WORKSPACE, rid=request_id, kind=kind, mid=mid))


def proposal(db, request_id):
    return db.execute("""SELECT p.*,r.provider,r.result_json,d.project_id FROM llm_proposals p
                         JOIN llm_requests r USING(workspace_id,request_id)
                         LEFT JOIN domain_events d ON d.id=p.decision_event AND d.workspace_id=p.workspace_id
                         WHERE p.workspace_id=? AND p.request_id=?""", (WORKSPACE, request_id)).fetchone()


def proposal_history(db, mid):
    return db.execute("""SELECT request_id,status,created_at FROM llm_proposals
                         WHERE workspace_id=? AND meeting_id IS ?
                         ORDER BY created_at DESC,rowid DESC LIMIT 30""", (WORKSPACE, mid)).fetchall()


def record_decision(db, request_id, status, event):
    db.execute("""UPDATE llm_proposals SET status=?,decision_event=?,decided_at=CURRENT_TIMESTAMP
                  WHERE workspace_id=? AND request_id=? AND status='pending'""",
               (status, event, WORKSPACE, request_id))
