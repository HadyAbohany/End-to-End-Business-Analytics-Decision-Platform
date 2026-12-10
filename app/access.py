"""Request scope, session cookies and authorization for the Olist gateway."""
from contextvars import ContextVar
from dataclasses import dataclass
import hashlib
import os
import secrets
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import Depends, HTTPException, Request
from sqlalchemy import text
from starlette.concurrency import run_in_threadpool

from .database import engine

COOKIE = "olist_session"
DEPARTMENT_PAGES = {"shipping": "/shipping", "cx": "/customer-service", "planning": "/planning"}


DEMO_EMPLOYEES = {
    "owner@olist.example": ("admin", None),
    "viewer@olist.example": ("viewer", None),
    "analyst@olist.example": ("analyst", None),
}
for department in DEPARTMENT_PAGES:
    DEMO_EMPLOYEES[f"{department}@olist.example"] = ("operator", department)
    DEMO_EMPLOYEES[f"{department}.lead@olist.example"] = ("team_lead", department)


def local_demo_available(request: Request):
    loopback = {"localhost", "127.0.0.1", "::1"}
    return (
        os.getenv("OLIST_LOCAL_DEMO") == "1"
        and not os.getenv("OLIST_PUBLIC_ORIGIN")
        and request.client is not None and request.client.host in loopback
        and request.url.hostname in loopback
        and not any(name == "forwarded" or name.startswith("x-forwarded-") for name in request.headers)
    )


def employee_demo_workspace(request):
    return os.getenv("OLIST_DEMO_WORKSPACE_ID") if local_demo_available(request) else None


def landing_page(role, department):
    if department:
        return DEPARTMENT_PAGES[department]
    return {"viewer": "/executive", "analyst": "/models"}.get(role, "/")


@dataclass(frozen=True)
class Access:
    user_id: UUID
    email: str
    workspace_id: UUID | None
    workspace_name: str | None
    role: str | None
    department: str | None
    employee_demo: bool = False

    def allows_team(self, team):
        return self.role and (not self.department or team == self.department)

    def edit(self, team):
        return self.role in ("admin", "operator", "team_lead") and self.allows_team(team)


scope: ContextVar[Access] = ContextVar("olist_access")


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def lookup(request):
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "Sign in to continue.")
    with engine.connect() as conn:
        row = conn.execute(text("""
            SELECT u.id AS user_id, u.email, m.workspace_id, w.name AS workspace_name, m.role, m.department
            FROM identity.sessions s JOIN identity.users u ON u.id=s.user_id
            LEFT JOIN identity.memberships m ON m.user_id=u.id AND m.workspace_id=s.workspace_id
            LEFT JOIN identity.workspaces w ON w.id=m.workspace_id
            WHERE s.digest=:token AND s.expires_at>now()
        """), {"token":digest(token)}).mappings().first()
    if not row:
        raise HTTPException(401, "Your session has ended. Sign in again.")
    employee_demo = token.startswith("demo.")
    if employee_demo and (
        str(row["workspace_id"]) != employee_demo_workspace(request)
        or DEMO_EMPLOYEES.get(row["email"]) != (row["role"], row["department"])
    ):
        raise HTTPException(401, "Your employee demo session has ended.")
    return Access(**row, employee_demo=employee_demo)


def verify_write(request):
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    origin = request.headers.get("origin")
    expected = os.getenv("OLIST_PUBLIC_ORIGIN") or str(request.base_url).rstrip("/")
    if request.headers.get("x-olist-request") != "1" or (origin and origin != expected):
        raise HTTPException(403, "Use the Olist workspace to submit this request.")


def require_workspace(request, access):
    expected = request.headers.get("x-olist-workspace")
    if not access.workspace_id:
        raise HTTPException(403, "Select a workspace with an active membership.")
    if expected and expected != str(access.workspace_id):
        raise HTTPException(409, "The active workspace changed. Reload this page.")


async def session_scope(request: Request):
    verify_write(request)
    access = await run_in_threadpool(lookup, request)
    token = scope.set(access)
    try:
        yield access
    finally:
        scope.reset(token)




def workspace_scope(request: Request, access: Access = Depends(session_scope)):
    require_workspace(request, access)
    path = request.scope["route"].path
    if access.department and path in ("/analytics/executive", "/analytics/product-intelligence", "/analytics/customer-retention",
                                      "/analytics/payments-installments", "/analytics/seller-scorecards", "/analytics/market-explorer", "/runs/{run_id}/model-health", "/runs/{run_id}/kpis"):
        raise HTTPException(403, "This report requires workspace-wide access.")
    team = request.path_params.get("team")
    if path in ("/runs/{run_id}/orders", "/runs/{run_id}/orders/{order_id}"):
        team = "shipping"
    if not team:
        for marker, name in (("/customer-service","cx"),("/planning","planning"),("/shipping","shipping"),
                             ("/analytics/review-capacity","shipping")):
            if marker in path:
                team = name
                break
    if team and not access.allows_team(team):
        raise HTTPException(403, "This department is outside your role.")
    if request.method == "PUT" and not access.edit(team):
        raise HTTPException(403, "Your role cannot update cases.")
    if path in ("/runs","/runs/{run_id}/advance") and request.method == "POST":
        if access.role == "viewer":
            raise HTTPException(403, "Your role has read-only access.")


def admin_scope(request: Request, access: Access = Depends(session_scope)):
    require_workspace(request, access)
    if access.role != "admin":
        raise HTTPException(403, "Workspace administrator access required.")
    return access


def new_session(conn, request, response, user_id, workspace_id, *, employee_demo=False):
    token = ("demo." if employee_demo else "") + secrets.token_urlsafe(32)
    old = request.cookies.get(COOKIE)
    if old:
        conn.execute(text("DELETE FROM identity.sessions WHERE digest=:token"), {"token":digest(old)})
    conn.execute(text("INSERT INTO identity.sessions(digest,user_id,workspace_id) VALUES (:token,:user,:ws)"),
                 {"token":digest(token),"user":user_id,"ws":workspace_id})
    public = urlsplit(os.getenv("OLIST_PUBLIC_ORIGIN") or str(request.base_url))
    secure = public.scheme == "https" or public.hostname not in ("localhost","127.0.0.1","::1")
    response.set_cookie(COOKIE, token, max_age=8*3600, httponly=True, secure=secure, samesite="lax", path="/")
