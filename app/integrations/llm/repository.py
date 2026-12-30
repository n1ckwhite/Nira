from app.modules.projects.repository import WORKSPACE


def find(db, request_id):
    return db.execute("""SELECT provider,context_hash,request_json,attempt,status,result_json
                         FROM llm_requests WHERE workspace_id=? AND request_id=?""",
                      (WORKSPACE, request_id)).fetchone()


def start(db, request_id, provider, digest, body):
    db.execute("""INSERT INTO llm_requests(workspace_id,request_id,provider,context_hash,request_json)
                  VALUES (?,?,?,?,?)""", (WORKSPACE, request_id, provider, digest, body))


def restart(db, request_id):
    db.execute("""UPDATE llm_requests SET attempt=attempt+1,status='pending',result_json=NULL,
                  started_at=CURRENT_TIMESTAMP,finished_at=NULL WHERE workspace_id=? AND request_id=?""",
               (WORKSPACE, request_id))


def finish(db, request_id, attempt, result):
    return db.execute("""UPDATE llm_requests SET status=?,result_json=?,finished_at=CURRENT_TIMESTAMP
                         WHERE workspace_id=? AND request_id=? AND attempt=? AND status='pending'""",
                      (result.status, result.model_dump_json(), WORKSPACE, request_id, attempt)).rowcount


def pending(db):
    return db.execute("""SELECT request_id,attempt FROM llm_requests WHERE workspace_id=?
                         AND status='pending' ORDER BY started_at,request_id""", (WORKSPACE,)).fetchall()
