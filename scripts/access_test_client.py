"""Integration client for the local gateway. Fixtures own only disposable test data."""
import http.cookiejar
import json
from pathlib import Path
import secrets
import sys
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPCookieProcessor, Request
from uuid import uuid4

from sqlalchemy import text

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.database import engine
from app.identity import Invitation, create_space, issue_invitation

BASE = "http://127.0.0.1:8000"


class Client:
    def __init__(self):
        self.jar = http.cookiejar.CookieJar()
        self.opener = build_opener(HTTPCookieProcessor(self.jar))

    def api(self,path,method="GET",body=None,expected=200,headers=None):
        request=Request(BASE+path,method=method,data=None if body is None else json.dumps(body).encode(),
                        headers={"Content-Type":"application/json","X-Olist-Request":"1",**(headers or {})})
        try:
            response=self.opener.open(request,timeout=120)
        except HTTPError as error:
            response=error
        with response:
            raw=response.read()
            assert response.status==expected, (method,path.split("?")[0],response.status,expected)
            return json.loads(raw) if raw else None


class Fixture:
    def __init__(self):
        self.spaces=[]
        self.email_suffix=uuid4().hex+".example"
        self.password=secrets.token_urlsafe(20)

    def owner(self,name):
        email=name.lower()+"@"+self.email_suffix
        with engine.begin() as conn:
            ws=create_space(conn,name)
            self.spaces.append(ws)
            token=issue_invitation(conn,ws,Invitation(email=email,role="admin"))
        client=Client()
        client.api("/access/invitations/accept","POST",{"token":token,"password":self.password})
        return client,email,ws

    def close(self):
        with engine.begin() as conn:
            for ws in self.spaces:
                conn.execute(text("DELETE FROM replay.runs WHERE workspace_id=:ws"),{"ws":ws})
                conn.execute(text("DELETE FROM identity.workspaces WHERE id=:ws"),{"ws":ws})
            conn.execute(text("DELETE FROM identity.users WHERE split_part(email,'@',2)=:domain"),{"domain":self.email_suffix})
