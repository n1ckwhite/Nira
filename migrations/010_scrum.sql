CREATE TABLE scrum_rules (
    project_id INTEGER NOT NULL REFERENCES projects(id),
    version INTEGER NOT NULL CHECK(version >= 2),
    product_goal TEXT NOT NULL CHECK(length(trim(product_goal)) BETWEEN 1 AND 2000),
    dor TEXT NOT NULL CHECK(length(dor)<=2000),
    dod TEXT NOT NULL CHECK(length(trim(dod)) BETWEEN 1 AND 2000),
    event_id INTEGER NOT NULL UNIQUE REFERENCES domain_events(id),
    PRIMARY KEY(project_id,version)
);
CREATE TRIGGER freeze_scrum_rules BEFORE UPDATE ON scrum_rules
BEGIN
    SELECT RAISE(ABORT,'Immutable Scrum rules');
END;
CREATE TRIGGER retain_scrum_rules BEFORE DELETE ON scrum_rules
BEGIN
    SELECT RAISE(ABORT,'Immutable Scrum rules');
END;

-- Existing closed snapshots retain their historical credit without invented acceptance evidence.
ALTER TABLE sprint_snapshots ADD COLUMN acceptance_event INTEGER REFERENCES issue_status_history(event_id);
ALTER TABLE sprint_snapshots ADD COLUMN delivered_title TEXT;

CREATE TABLE poker_rounds (
    id INTEGER PRIMARY KEY REFERENCES domain_events(id),
    project_id INTEGER NOT NULL,
    issue_id INTEGER NOT NULL,
    issue_version INTEGER NOT NULL CHECK(issue_version>0),
    seats INTEGER NOT NULL CHECK(seats BETWEEN 2 AND 12),
    agreement INTEGER UNIQUE REFERENCES domain_events(id),
    sp INTEGER CHECK(sp IN (0,1,2,3,5,8,13,21,34,55,89)),
    CHECK((agreement IS NULL)=(sp IS NULL)),
    FOREIGN KEY(project_id,issue_id) REFERENCES issues(project_id,id)
);
CREATE INDEX issue_rounds ON poker_rounds(issue_id,id);
CREATE TABLE poker_votes (
    round_id INTEGER NOT NULL REFERENCES poker_rounds(id),
    position INTEGER NOT NULL CHECK(position BETWEEN 1 AND 12),
    card INTEGER NOT NULL CHECK(card IN (0,1,2,3,5,8,13,21,34,55,89)),
    event_id INTEGER NOT NULL UNIQUE REFERENCES domain_events(id),
    PRIMARY KEY(round_id,position)
);
