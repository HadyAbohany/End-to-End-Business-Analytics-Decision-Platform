"""Exercise membership, role boundaries and replay isolation via real HTTP sessions."""
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request
from sqlalchemy import text

from access_test_client import BASE, Client, Fixture, engine


def check_entry_recovery():
    client = Client()
    url = BASE + "/sign-in?mode=account"
    # Old tabs can submit the HTML form before its handlers attach.
    request = Request(url, data=b"", headers={"Content-Type": "application/x-www-form-urlencoded",
                                              "Accept": "text/html"})
    with client.opener.open(request, timeout=10) as response:
        assert response.url == url and response.headers.get_content_type() == "text/html"
        page = response.read().decode()
        atlas = page.split('id="access-map"', 1)[1].split("</svg>", 1)[0]
        assert atlas.count("<path ") == 27
    assert not list(client.jar)


def check():
    check_entry_recovery()
    fixture=Fixture()
    try:
        owner,email,first=fixture.owner("Alpha")
        other,_,second=fixture.owner("Beta")
        anon=Client()
        anon.api("/analytics/executive",expected=401)
        anon.api("/analytics/product-intelligence",expected=401)
        anon.api("/analytics/customer-retention",expected=401)
        anon.api("/analytics/payments-installments",expected=401)
        anon.api("/analytics/seller-scorecards",expected=401)
        anon.api("/analytics/market-explorer",expected=401)
        owner.api("/analytics/market-explorer",expected=409,headers={"X-Olist-Workspace":str(second)})
        anon.api("/runs","POST",expected=401)
        other.api(f"/access/workspaces/{first}/select","POST",expected=403)
        anon.api("/assets/members.html",expected=404)
        owner.api("/access/workspaces","POST",{"name":"Invalid request"},expected=403,headers={"Origin":"https://other.example"})
        first_board=owner.api("/workspace/boards/shipping","POST")["run_id"]
        second_board=other.api("/workspace/boards/shipping","POST")["run_id"]
        assert first_board!=second_board
        path="/runs/"+first_board
        queue=owner.api(path+"/shipping/workspace?scope=assigned&limit=1")
        order=queue["orders"][0]["order_id"]
        note={"status":"acknowledged","note":"Alpha test note"}
        owner.api(path+"/cases/shipping/"+order,"PUT",note)
        for url in [path,path+"/cases",path+"/orders/"+order,path+"/kpis",path+"/planning/weekly",path+"/customer-service/workspace"]:
            other.api(url,expected=404)
        other.api(path+"/advance","POST",{"until":"2018-06-09T00:00:00"},expected=404)
        other.api(path+"/cases/shipping/"+order,"PUT",note,expected=404)
        assert other.api("/runs/"+second_board+"/cases")["cases"]==[]

        email2="member@"+fixture.email_suffix
        def invite(admin,role,team=None):
            return admin.api("/access/invitations","POST",{"email":email2,"role":role,"department":team},201)["token"]
        token=invite(owner,"viewer")
        viewer=Client()
        body={"token":token,"password":fixture.password}
        viewer.api("/access/invitations/accept","POST",body)
        anon.api("/access/invitations/accept","POST",body,410)
        assert viewer.api("/workspace/boards/shipping","POST")["run_id"]==first_board
        assert viewer.api(path+"/cases")["cases"][0]["note"]==note["note"]
        viewer.api(path+"/cases/shipping/"+order,"PUT",note,403)
        viewer.api(path+"/advance","POST",{"until":"2018-06-09T00:00:00"},403)
        viewer.api("/access/members",expected=403)
        viewer.api("/access/invitations","POST",{"email":email,"role":"admin"},403)
        token=invite(other,"operator","cx")
        anon.api("/access/invitations/accept","POST",{"token":token,"password":"incorrect-existing-password"},401)
        viewer.api("/access/invitations/accept","POST",{"token":token,"password":fixture.password})
        viewer.api("/workspace/boards/shipping","POST",expected=403)
        viewer.api("/workspace/boards/cx","POST")
        viewer.api("/analytics/executive",expected=403)
        viewer.api("/analytics/product-intelligence",expected=403)
        viewer.api("/analytics/customer-retention",expected=403)
        viewer.api("/analytics/payments-installments",expected=403)
        viewer.api("/analytics/seller-scorecards",expected=403)
        viewer.api("/analytics/market-explorer",expected=403)
        viewer.api("/analytics/shipping-performance",expected=403)
        viewer.api("/planning/companies",expected=403)
        for page in ("/executive", "/product-intelligence", "/customer-retention", "/payments-installments", "/seller-scorecards", "/market-explorer", "/models", "/shipping", "/planning", "/members"):
            with viewer.opener.open(BASE+page) as result:
                assert result.geturl().endswith("/access-denied"), page
        with viewer.opener.open(BASE+"/") as result:
            assert result.geturl().endswith("/customer-service")
        viewer.api(path,expected=404)
        viewer.api(f"/access/workspaces/{first}/select","POST")
        viewer.api("/access/logout","POST",expected=204)
        viewer.api(path,expected=401)
        assert viewer.api("/access/login","POST",{"email":email2,"password":fixture.password})["choose_workspace"]
        viewer.api(path,expected=403)
        viewer.api(f"/access/workspaces/{first}/select","POST")
        uid=next(m["id"] for m in owner.api("/access/members")["members"] if m["email"]==email2)
        owner.api("/access/members/"+uid,"PUT",{"role":"team_lead","department":"shipping"},204)
        viewer.api(path+"/cases/shipping/"+order,"PUT",note)
        viewer.api("/workspace/boards/planning","POST",expected=403)
        owner.api("/access/members/"+uid,"DELETE",expected=204)
        viewer.api(path,expected=403)
        viewer.api(f"/access/workspaces/{first}/select","POST",expected=403)
        owner_id=owner.api("/access/members")["members"][0]["id"]
        owner.api("/access/members/"+owner_id,"DELETE",expected=409)
        # Invalidation must apply even to a previously issued cookie.
        cookie=next(iter(owner.jar)).value
        owner.api("/access/logout","POST",expected=204)
        anon.api(path,headers={"Cookie":"olist_session="+cookie},expected=401)
        token=other.api("/access/invitations","POST",{"email":"pending@"+fixture.email_suffix,"role":"analyst"},201)["token"]
        invite_id=other.api("/access/members")["invitations"][0]["id"]
        other.api("/access/invitations/"+invite_id,"DELETE",expected=204)
        anon.api("/access/invitations/accept","POST",{"token":token,"password":fixture.password},410)
        token=other.api("/access/invitations","POST",{"email":"expired@"+fixture.email_suffix,"role":"viewer"},201)["token"]
        with engine.begin() as conn:
            conn.execute(text("UPDATE identity.invites SET expires_at=now() WHERE workspace_id=:ws AND email=:email"),
                         {"ws":second,"email":"expired@"+fixture.email_suffix})
        anon.api("/access/invitations/accept","POST",{"token":token,"password":fixture.password},410)
        with ThreadPoolExecutor(2) as pool:
            boards=list(pool.map(lambda _:other.api("/workspace/boards/planning","POST")["run_id"],range(2)))
        assert boards[0]==boards[1]
        print("Passed workspace isolation, shared boards, department roles, invites, session invalidation and membership revocation.")
    finally:
        fixture.close()


if __name__=="__main__":
    check()
