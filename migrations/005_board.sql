ALTER TABLE workflow_states ADD COLUMN wip_limit INTEGER
    CHECK (wip_limit IS NULL OR
           (category='active' AND typeof(wip_limit)='integer' AND wip_limit>0));
