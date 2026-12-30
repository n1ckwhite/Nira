from app.modules.projects.repository import WORKSPACE


def project_day(db, pid):
    return db.execute("""SELECT w.virtual_date FROM projects p JOIN workspaces w ON w.id=p.workspace_id
                         WHERE w.id=? AND p.id=?""", (WORKSPACE, pid)).fetchone()


def sprint_cutoff(db, pid, sid, day):
    return db.execute("""
        SELECT c.id FROM sprints s
        LEFT JOIN domain_events c ON c.id=s.close_event AND c.virtual_date<=?
        WHERE s.project_id=? AND s.id=?""", (day, pid, sid)).fetchone()


def closed_scope(db, pid, sid):
    return {row[0]: (row[1], row[2]) for row in db.execute("""
        SELECT issue_id,status,sp FROM sprint_snapshots WHERE project_id=? AND sprint_id=?""", (pid, sid))}


def changes(db, pid, day, cutoff):
    # A missing JSON path means unchanged. An explicit JSON null clears an estimate.
    return db.execute("""
        SELECT e.issue_id, h.new_status, h.new_reason IS NOT NULL,
               json_extract(e.payload,'$.number'), json_extract(e.payload,'$.type'),
               json_extract(e.payload,'$.changes')
        FROM domain_events e JOIN issue_change_history h ON h.event_id=e.id
        WHERE e.workspace_id=? AND e.project_id=? AND e.virtual_date<=?
          AND e.event_type IN ('issue.created','issue.moved','issue.blocked','issue.unblocked','issue.refined')
          AND (? IS NULL OR e.id<=?)
        ORDER BY e.virtual_date,e.id""", (WORKSPACE, pid, day, cutoff, cutoff))
