ALTER TABLE replay.cases ADD COLUMN IF NOT EXISTS assignee_id uuid REFERENCES identity.users;
ALTER TABLE replay.cases ADD COLUMN IF NOT EXISTS revision integer NOT NULL DEFAULT 1;

CREATE TABLE IF NOT EXISTS replay.case_activity (
    run_id uuid NOT NULL,
    team text NOT NULL,
    order_id text NOT NULL,
    revision integer NOT NULL,
    actor_id uuid,
    actor_email text,
    recorded_at timestamptz,
    replay_at timestamp NOT NULL,
    status text NOT NULL,
    note text NOT NULL,
    assignee_id uuid,
    assignee_email text,
    PRIMARY KEY (run_id, team, order_id, revision),
    FOREIGN KEY (run_id, team, order_id) REFERENCES replay.cases ON DELETE CASCADE
);

-- Older cases retain their last known state. Their actor and wall-clock time were not recorded.
INSERT INTO replay.case_activity(run_id, team, order_id, revision, replay_at, status, note)
SELECT run_id, team, order_id, revision, updated_at, status, note
FROM replay.cases WHERE revision = 1
ON CONFLICT DO NOTHING;
