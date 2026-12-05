CREATE SCHEMA IF NOT EXISTS replay;
CREATE TABLE IF NOT EXISTS replay.runs (
    run_id uuid PRIMARY KEY,
    clock timestamp NOT NULL,
    model jsonb NOT NULL
);
CREATE TABLE IF NOT EXISTS replay.predictions (
    run_id uuid REFERENCES replay.runs ON DELETE CASCADE,
    order_id text NOT NULL,
    purchased_at timestamp NOT NULL,
    probability double precision NOT NULL CHECK (probability BETWEEN 0 AND 1),
    PRIMARY KEY (run_id, order_id)
);
CREATE INDEX IF NOT EXISTS predictions_by_purchase
    ON replay.predictions (run_id, purchased_at, order_id);

CREATE TABLE IF NOT EXISTS replay.cases (
    run_id uuid REFERENCES replay.runs ON DELETE CASCADE,
    team text NOT NULL CHECK (team IN ('shipping', 'cx')),
    order_id text NOT NULL,
    status text NOT NULL CHECK (status IN ('acknowledged', 'closed')),
    note text NOT NULL,
    updated_at timestamp NOT NULL,
    PRIMARY KEY (run_id, team, order_id)
);
