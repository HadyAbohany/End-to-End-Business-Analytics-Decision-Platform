"""Exercise order assignment and its audit trail with real sessions in two disposable workspaces."""
from concurrent.futures import ThreadPoolExecutor

from access_test_client import Client, Fixture


def employee(admin, fixture, alias, role, department=None):
    email = alias + "@" + fixture.email_suffix
    token = admin.api("/access/invitations", "POST", {
        "email": email, "role": role, "department": department,
    }, 201)["token"]
    client = Client()
    client.api("/access/invitations/accept", "POST", {"token": token, "password": fixture.password})
    member = next(m for m in admin.api("/access/members")["members"] if m["email"] == email)
    return client, member


def check():
    fixture = Fixture()
    try:
        admin, _, _ = fixture.owner("Alpha")
        other_admin, _, _ = fixture.owner("Beta")
        viewer, view_member = employee(admin, fixture, "reader", "viewer")
        teams = {}
        for team in ("shipping", "cx"):
            local, member = employee(admin, fixture, "a-" + team, "operator", team)
            other, foreign = employee(other_admin, fixture, "b-" + team, "operator", team)
            teams[team] = local, member, other, foreign
        for team, (worker, member, outsider, foreign) in teams.items():
            run = worker.api("/workspace/boards/" + team, "POST")["run_id"]
            other_run = outsider.api("/workspace/boards/" + team, "POST")["run_id"]
            queue = "shipping/workspace?scope=assigned" if team == "shipping" else "customer-service/workspace?ranking=waiting"
            order = worker.api(f"/runs/{run}/{queue}&limit=1")["orders"][0]["order_id"]
            path = f"/runs/{run}/cases/{team}/{order}"
            other_path = f"/runs/{other_run}/cases/{team}/{order}"
            record = worker.api(path)
            assert not record["activity"] and member["id"] in {m["id"] for m in record["assignees"]}
            assert outsider.api(other_path)["activity"] == []
            other_team = teams["cx" if team == "shipping" else "shipping"]
            other_team[0].api(path, expected=403)
            invalid = {view_member["id"], foreign["id"], other_team[1]["id"]}
            assert not invalid.intersection(m["id"] for m in record["assignees"])
            update = {"status": "acknowledged", "note": "Contact carrier", "assignee_id": member["id"], "expected_revision": 0}
            outsider.api(path, expected=404)
            outsider.api(path, "PUT", update, 404)
            worker.api(other_path, expected=404)
            for user in invalid:
                worker.api(path, "PUT", {**update, "assignee_id": user}, 422)
            viewer.api(path, "PUT", update, 403)
            assert admin.api(path, "PUT", update)["revision"] == 1
            assert admin.api(path, "PUT", update)["revision"] == 1
            assert not viewer.api(path)["assignees"]
            first, = viewer.api(path)["activity"]
            assert first["assignee_email"] == member["email"] and first["actor_email"] != member["email"]
            assert first["recorded_at"] and first["replay_at"]
            # Simultaneous editors read the same revision. Exactly one change may win.
            def save(note):
                try:
                    worker.api(path, "PUT", {"status": "acknowledged", "note": note, "expected_revision": 1})
                    return 200
                except AssertionError as error:
                    assert error.args[0][2] == 409, error
                    return 409
            with ThreadPoolExecutor(2) as pool:
                assert sorted(pool.map(save, ["Called seller", "Called carrier"])) == [200, 409]
            # Omitting assignee preserves ownership. Explicit null clears it.
            latest, original = worker.api(path)["activity"]
            assert latest["actor_email"] == member["email"] and latest["assignee_id"] == member["id"]
            assert original == first
            worker.api(path, "PUT", {"status": "closed", "note": "Resolved", "assignee_id": None, "expected_revision": 2})
            final = viewer.api(path)["activity"]
            assert [event["revision"] for event in final] == [3, 2, 1]
            assert final[0]["status"] == "closed" and final[0]["assignee_id"] is None
            assert outsider.api(other_path)["activity"] == []
        print("Passed shipping and CX ownership, history, role and workspace isolation, retries and competing edits.")
    finally:
        fixture.close()


if __name__ == "__main__":
    check()
