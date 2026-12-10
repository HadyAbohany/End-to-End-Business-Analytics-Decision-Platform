# Workspace access

The gateway serves the green English interface and its API on the same origin. Accounts join by one-time invitation. The demo uses local email/password accounts with Argon2id and server-side sessions. The administrator shares invitation links directly. Enterprise identity providers and email delivery are separate integrations.

## Start the first workspace

For a new installation, follow the setup in the repository README. The database preparation includes migration 011. For an existing installation, stop the old gateway, install the updated requirements and apply the migration in one transaction before starting the gateway.

```sh
.venv/bin/pip install -r requirements.txt
psql -h "$PWD/.postgres" -d olist_delay -X -1 -v ON_ERROR_STOP=1 -f sql/011_workspace_access.sql
.venv/bin/python scripts/workspace_admin.py invite-admin --new-workspace 'Olist Demo' --email admin@olist.example --output .local-access/demo-invitation.txt
.venv/bin/python scripts/serve_models.py
```

Open the invitation URL from the local file, inspect the workspace and email, then choose a password of at least 12 characters. The file is owner-readable and excluded from Git. A new invitation to the same address in the same workspace supersedes a pending one. Use `--workspace-id` with the ID from the file and a fresh output filename to reissue it. Sessions expire after eight hours. Invitations expire after 48 hours.

Returning users open **Sign in**. An account with multiple memberships chooses a workspace. The workspace menu exposes the switcher, sign-out and member administration where allowed. A workspace administrator can create another workspace, issue or revoke invitations, change a member's role or department, and remove access. The last administrator is protected.

For the local employee demo, open [employee sign-in](http://127.0.0.1:8000/sign-in?mode=member). Start the loopback gateway with `OLIST_LOCAL_DEMO=1` and pin the UUID of **Olist Operations Demo** in `.local-access/employee-demo-workspace` or `OLIST_DEMO_WORKSPACE_ID`. The nine provisioned employee aliases accept any nonempty password on this form. Their sessions use the existing role and shared departmental boards in the pinned workspace. Member password sign-in remains available at `/sign-in?mode=account`. Employees and leads land on their assigned department and share that department’s board. Viewers land on the executive dashboard, analysts on Models and administrators on Overview. The workspace switcher remains available to all members. To onboard a colleague with an existing Gmail address, invite that address from **Members & invitations** and share the invitation link.

For an operator-assisted password recovery, run the following on the database host after verifying the person's identity. The command reads the password interactively and invalidates their sessions.

```sh
.venv/bin/python scripts/workspace_admin.py reset-password --email admin@olist.example
```

## Roles and data

| Role | Allowed work |
|---|---|
| Viewer | Read this workspace's reports and operational boards. |
| Analyst | Read boards and create independent replay scenarios. Departmental case edits and shared clock changes require operational permissions. |
| Operator, Team lead | View and operate the assigned Shipping, Customer service or Weekly planning board. Both roles have the same case permissions in phase one. |
| Workspace admin | Manage membership, operate boards and create workspaces. |

Membership is checked at request time. The active workspace belongs to the session. The UI sends its workspace ID with data requests so a stale tab receives a conflict after a switch. Each workspace has a canonical shipping, customer service and planning run. Opening a board initializes its fixed starting snapshot once, including when its first reader is a viewer. Later clock changes require permission.

Historical Olist market indicators, model benchmarks and seller reference data use the common sample dataset. Replay clocks, notes, cases and invitations belong to a workspace. Pre-migration runs are assigned to the reserved Legacy replay archive, which starts without members. Their records are preserved and the browser's old local run identifiers are no longer used for access.

## Gateway and tests

Use the gateway over HTTPS outside loopback and set `OLIST_PUBLIC_ORIGIN` to its exact external origin. Keep the standalone inference services on the private loopback interface. Serve frontend requests through the same origin as the gateway. Browser writes use a session cookie, the `X-Olist-Request: 1` header and origin validation. Sessions are HttpOnly. Workspace templates are served by protected routes.

```sh
.venv/bin/python scripts/check_workspace_access.py
.venv/bin/python scripts/check_replay.py
.venv/bin/python scripts/check_shipping_workspace.py
.venv/bin/python scripts/check_customer_service.py
.venv/bin/python scripts/check_weekly_planning.py
.venv/bin/python scripts/check_dashboard.py
.venv/bin/python scripts/check_model_contracts.py
```

The access check creates temporary identities and workspaces, exercises the running gateway, and removes its fixtures. It checks shared and isolated boards, case permissions, department boundaries, invitations, membership changes, session invalidation and concurrent first access.

## Order assignment and activity

For an existing installation with workspace access configured, apply the case history migration and restart the gateway. New installations run it during database preparation.

```sh
psql -X -1 -v ON_ERROR_STOP=1 -h "$PWD/.postgres" -d olist_delay -f sql/012_case_activity.sql
```

Shipping and Customer Service order details show the assigned member and activity history for the current run. Team editors can assign a follow-up to an operator or lead in the same department, or to a workspace administrator. Viewers can read the current assignment and history. Saving a changed case records its author, UTC action time, replay time and new state in one transaction. Existing cases start with their last saved status and note. Their earlier changes, author and wall-clock time are unknown.
