CREATE TABLE wbs_nodes (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES projects(id),
    parent_id INTEGER,
    title TEXT NOT NULL CHECK(length(trim(title)) BETWEEN 1 AND 200),
    UNIQUE(project_id, id),
    FOREIGN KEY(project_id, parent_id) REFERENCES wbs_nodes(project_id, id),
    CHECK(parent_id <> id)
);
CREATE INDEX wbs_children ON wbs_nodes(project_id, parent_id);

CREATE TABLE wbs_issue_links (
    project_id INTEGER NOT NULL,
    node_id INTEGER NOT NULL,
    issue_id INTEGER NOT NULL,
    PRIMARY KEY(project_id, issue_id),
    FOREIGN KEY(project_id, node_id) REFERENCES wbs_nodes(project_id, id),
    FOREIGN KEY(project_id, issue_id) REFERENCES issues(project_id, id)
);
CREATE INDEX wbs_packages ON wbs_issue_links(project_id, node_id);

CREATE TABLE wbs_estimates (
    event_id INTEGER PRIMARY KEY REFERENCES domain_events(id),
    project_id INTEGER NOT NULL,
    node_id INTEGER NOT NULL,
    method TEXT NOT NULL CHECK(method IN ('expert','analog','pert')),
    result_minutes INTEGER NOT NULL CHECK(result_minutes >= 0),
    FOREIGN KEY(project_id, node_id) REFERENCES wbs_nodes(project_id, id)
);
CREATE INDEX wbs_latest ON wbs_estimates(project_id, node_id, event_id);
