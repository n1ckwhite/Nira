CREATE TABLE llm_proposals (
    workspace_id INTEGER NOT NULL REFERENCES workspaces(id),
    request_id TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('scenario_v1','suggest_action_item')),
    meeting_id INTEGER REFERENCES meetings(id),
    expected_state_version INTEGER NOT NULL,
    expected_company_version INTEGER NOT NULL,
    expected_meeting_version INTEGER,
    expected_project_version INTEGER,
    expected_day TEXT,
    requester TEXT NOT NULL DEFAULT 'user' CHECK(requester='user'),
    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','approved','rejected')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    decided_at TEXT,
    decision_event INTEGER UNIQUE REFERENCES domain_events(id),
    PRIMARY KEY(workspace_id,request_id),
    FOREIGN KEY(workspace_id,request_id) REFERENCES llm_requests(workspace_id,request_id),
    CHECK((kind='suggest_action_item') = (meeting_id IS NOT NULL)),
    CHECK((meeting_id IS NULL) = (expected_meeting_version IS NULL)),
    CHECK((meeting_id IS NULL) = (expected_project_version IS NULL)),
    CHECK((status='pending') = (decided_at IS NULL)),
    CHECK(status!='approved' OR decision_event IS NOT NULL)
);
CREATE INDEX proposal_history ON llm_proposals(workspace_id,meeting_id,created_at);
