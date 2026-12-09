CREATE TABLE IF NOT EXISTS replay.planning_boards (
    run_id uuid PRIMARY KEY REFERENCES replay.runs ON DELETE CASCADE,
    ridge_model jsonb NOT NULL
);

CREATE TABLE IF NOT EXISTS replay.planning_seller_forecasts (
    run_id uuid NOT NULL REFERENCES replay.planning_boards ON DELETE CASCADE,
    origin date NOT NULL,
    seller_id text NOT NULL,
    previous_orders integer NOT NULL CHECK (previous_orders >= 0),
    forecast double precision NOT NULL CHECK (forecast >= 0),
    method text NOT NULL,
    model_version text NOT NULL,
    PRIMARY KEY (run_id, origin, seller_id)
);
