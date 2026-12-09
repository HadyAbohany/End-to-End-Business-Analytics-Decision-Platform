CREATE SCHEMA IF NOT EXISTS identity;
CREATE TABLE IF NOT EXISTS identity.workspaces (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name text NOT NULL CHECK (length(name) BETWEEN 1 AND 100)
);
CREATE TABLE IF NOT EXISTS identity.users (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email text NOT NULL UNIQUE CHECK (email = lower(email)),
    password_hash text NOT NULL
);
CREATE TABLE IF NOT EXISTS identity.memberships (
    workspace_id uuid REFERENCES identity.workspaces ON DELETE CASCADE,
    user_id uuid REFERENCES identity.users ON DELETE CASCADE,
    role text NOT NULL CHECK (role IN ('admin','viewer','analyst','operator','team_lead')),
    department text CHECK (department IN ('shipping','planning','cx')),
    CHECK ((role IN ('operator','team_lead')) = (department IS NOT NULL)),
    PRIMARY KEY (workspace_id,user_id)
);
CREATE TABLE IF NOT EXISTS identity.sessions (
    digest text PRIMARY KEY, user_id uuid NOT NULL REFERENCES identity.users ON DELETE CASCADE,
    workspace_id uuid REFERENCES identity.workspaces ON DELETE SET NULL,
    expires_at timestamptz NOT NULL DEFAULT now() + interval '8 hours'
);
CREATE TABLE IF NOT EXISTS identity.invites (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(), digest text NOT NULL UNIQUE,
    workspace_id uuid NOT NULL REFERENCES identity.workspaces ON DELETE CASCADE,
    email text NOT NULL, role text NOT NULL CHECK (role IN ('admin','viewer','analyst','operator','team_lead')),
    department text CHECK (department IN ('shipping','planning','cx')),
    CHECK ((role IN ('operator','team_lead')) = (department IS NOT NULL)),
    expires_at timestamptz NOT NULL DEFAULT now() + interval '48 hours',
    accepted_at timestamptz, revoked_at timestamptz
);
CREATE INDEX IF NOT EXISTS memberships_user ON identity.memberships(user_id);
CREATE INDEX IF NOT EXISTS invites_workspace ON identity.invites(workspace_id);
CREATE TABLE IF NOT EXISTS identity.login_limits (
    bucket text PRIMARY KEY, attempts integer NOT NULL, since timestamptz NOT NULL
);
-- Legacy clocks and notes go to an explicitly unassigned archive.
INSERT INTO identity.workspaces(id,name) VALUES ('00000000-0000-0000-0000-000000000001','Legacy replay archive')
ON CONFLICT DO NOTHING;
ALTER TABLE replay.runs ADD COLUMN IF NOT EXISTS workspace_id uuid REFERENCES identity.workspaces;
UPDATE replay.runs SET workspace_id='00000000-0000-0000-0000-000000000001' WHERE workspace_id IS NULL;
ALTER TABLE replay.runs ALTER COLUMN workspace_id SET NOT NULL;
ALTER TABLE replay.runs ADD COLUMN IF NOT EXISTS department text CHECK (department IN ('shipping','planning','cx'));
ALTER TABLE replay.runs ADD COLUMN IF NOT EXISTS shared boolean NOT NULL DEFAULT false;
CREATE UNIQUE INDEX IF NOT EXISTS one_department_board ON replay.runs(workspace_id,department) WHERE shared;
CREATE INDEX IF NOT EXISTS runs_workspace ON replay.runs(workspace_id);
