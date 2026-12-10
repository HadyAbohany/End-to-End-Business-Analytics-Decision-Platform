"""Invite-only accounts, workspace memberships and expiring server-side sessions."""
from typing import Literal
from uuid import UUID
import re
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import text

from .access import DEMO_EMPLOYEES, Access, COOKIE, employee_demo_workspace, local_demo_available, admin_scope, digest, landing_page, new_session, session_scope
from .database import engine

router = APIRouter(prefix="/access", tags=["Workspace access"])
hasher = PasswordHasher()
dummy_hash = hasher.hash(secrets.token_urlsafe(24))
Team = Literal["shipping","cx","planning"]
Role = Literal["admin","analyst","viewer","operator","team_lead"]


class Email(BaseModel):
    email: str = Field(max_length=254)

    @field_validator("email")
    @classmethod
    def normalize(cls, value):
        value = value.strip().lower()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
            raise ValueError("Enter a valid email address.")
        return value


class Credentials(Email):
    password: str = Field(min_length=1, max_length=256)


class Grant(BaseModel):
    role: Role
    department: Team | None = None

    @model_validator(mode="after")
    def validate_department(self):
        if (self.role in ("operator","team_lead")) != (self.department is not None):
            raise ValueError("Select one department for an operator or team lead.")
        return self


class Invitation(Email, Grant):
    pass


class InviteToken(BaseModel):
    token: str = Field(min_length=32,max_length=128)


class Redeem(InviteToken):
    password: str = Field(min_length=1,max_length=256)


class WorkspaceName(BaseModel):
    name: str = Field(min_length=1,max_length=100,pattern=r"\S")


def check_password(encoded, password):
    try:
        return hasher.verify(encoded, password)
    except VerifyMismatchError:
        return False


def throttle(request, subject):
    buckets = [("ip:"+request.client.host if request.client else "unknown",80), (subject,12)]
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM identity.login_limits WHERE since < now()-interval '1 day'"))
        for key, limit in buckets:
            count = conn.scalar(text("""
                INSERT INTO identity.login_limits VALUES (:key,1,now())
                ON CONFLICT (bucket) DO UPDATE SET
                    attempts=CASE WHEN identity.login_limits.since < now()-interval '10 minutes'
                                  THEN 1 ELSE identity.login_limits.attempts+1 END,
                    since=CASE WHEN identity.login_limits.since < now()-interval '10 minutes'
                               THEN now() ELSE identity.login_limits.since END RETURNING attempts
            """), {"key":digest(key)})
            if count > limit:
                raise HTTPException(429,"Too many attempts. Try again in ten minutes.")


@router.post("/login")
def login(data: Credentials, request: Request, response: Response):
    throttle(request, "login:"+data.email)
    with engine.begin() as conn:
        user = conn.execute(text("SELECT id,password_hash FROM identity.users WHERE email=:email FOR SHARE"),
                            {"email":data.email}).mappings().first()
        valid = check_password(user["password_hash"] if user else dummy_hash, data.password)
        if not valid or not user:
            raise HTTPException(401, "Email or password is incorrect.")
        spaces = conn.execute(text("SELECT workspace_id,role,department FROM identity.memberships WHERE user_id=:id LIMIT 2"),
                              {"id":user["id"]}).mappings().all()
        member = spaces[0] if len(spaces)==1 else None
        active = member["workspace_id"] if member else None
        new_session(conn, request, response, user["id"], active)
        return {"choose_workspace":active is None,
                "home":landing_page(member["role"], member["department"]) if member else "/workspaces"}


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response):
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM identity.sessions WHERE digest=:token"),
                     {"token":digest(request.cookies.get(COOKIE,""))})
    response.delete_cookie(COOKIE, path="/")


@router.get("/me")
def me(access: Access = Depends(session_scope)):
    with engine.connect() as conn:
        spaces = conn.execute(text("""
            SELECT w.id,w.name,m.role,m.department FROM identity.memberships m
            JOIN identity.workspaces w ON w.id=m.workspace_id
            WHERE m.user_id=:id AND (CAST(:pinned AS uuid) IS NULL OR w.id=:pinned) ORDER BY lower(w.name),w.id
        """), {"id":access.user_id, "pinned":access.workspace_id if access.employee_demo else None}).mappings().all()
    return {"email":access.email,"workspace_id":access.workspace_id,"workspaces":spaces,"employee_demo":access.employee_demo}


@router.post("/workspaces/{workspace_id}/select")
def select_workspace(workspace_id: UUID, request: Request, access: Access = Depends(session_scope)):
    if access.employee_demo and workspace_id != access.workspace_id:
        raise HTTPException(403, "This session is limited to the demo workspace.")
    with engine.begin() as conn:
        updated = conn.execute(text("""
            UPDATE identity.sessions s SET workspace_id=:ws WHERE s.digest=:token
            AND EXISTS (SELECT FROM identity.memberships WHERE workspace_id=:ws AND user_id=s.user_id)
        """), {"ws":workspace_id,"token":digest(request.cookies[COOKIE])}).rowcount
        if not updated:
            raise HTTPException(403,"You do not have access to this workspace.")
    return {"workspace_id":workspace_id}


def create_space(conn, name):
    return conn.scalar(text("INSERT INTO identity.workspaces(name) VALUES (:name) RETURNING id"), {"name":name.strip()})


@router.post("/local-demo", include_in_schema=False)
def enter_local_demo(request: Request, response: Response, data: Email | None = None):
    if not local_demo_available(request):
        raise HTTPException(404, "Demo unavailable.")
    alias = data.email if data else "admin@olist.example"
    if alias != "admin@olist.example":
        workspace = employee_demo_workspace(request)
        expected = DEMO_EMPLOYEES.get(alias)
        if not workspace or not expected:
            raise HTTPException(403, "This demo account is unavailable.")
        throttle(request, "local-demo:" + alias)
        with engine.begin() as conn:
            member = conn.execute(text("""
                SELECT u.id, m.role, m.department FROM identity.users u
                JOIN identity.memberships m ON m.user_id=u.id
                WHERE u.email=:email AND m.workspace_id=:ws FOR SHARE OF m
            """), {"email":alias, "ws":workspace}).mappings().first()
            if not member or (member["role"], member["department"]) != expected:
                raise HTTPException(403, "This demo account is unavailable.")
            new_session(conn, request, response, member["id"], workspace, employee_demo=True)
        return {"choose_workspace":False, "home":landing_page(*expected), "department":expected[1]}
    throttle(request, "local-demo")
    with engine.begin() as conn:
        email = f"guest-{secrets.token_hex(12)}@demo.invalid"
        user = conn.scalar(text("""INSERT INTO identity.users(email,password_hash)
                                   VALUES (:email,:hash) RETURNING id"""),
                           {"email":email, "hash":dummy_hash})
        workspace = create_space(conn, "Olist Demo")
        conn.execute(text("INSERT INTO identity.memberships VALUES (:workspace,:user,'admin',NULL)"),
                     {"workspace":workspace, "user":user})
        new_session(conn, request, response, user, workspace)
    return {"choose_workspace":False}


@router.post("/workspaces", status_code=201)
def create_workspace(data: WorkspaceName, access: Access = Depends(admin_scope)):
    if access.employee_demo:
        raise HTTPException(403, "This session is limited to the demo workspace.")
    with engine.begin() as conn:
        ws = create_space(conn,data.name)
        conn.execute(text("INSERT INTO identity.memberships VALUES (:ws,:user,'admin',NULL)"),
                     {"ws":ws,"user":access.user_id})
    return {"id":ws,"name":data.name.strip()}


def lock_admin(conn, access):
    conn.execute(text("SELECT id FROM identity.workspaces WHERE id=:ws FOR UPDATE"),{"ws":access.workspace_id})
    role = conn.scalar(text("SELECT role FROM identity.memberships WHERE workspace_id=:ws AND user_id=:user"),
                       {"ws":access.workspace_id,"user":access.user_id})
    if role != "admin":
        raise HTTPException(403,"Workspace administrator access required.")


def issue_invitation(conn, workspace_id, data):
    params = {**data.model_dump(),"ws":workspace_id}
    conn.execute(text("SELECT id FROM identity.workspaces WHERE id=:ws FOR UPDATE"),params)
    if conn.scalar(text("""SELECT 1 FROM identity.memberships m JOIN identity.users u ON u.id=m.user_id
                           WHERE m.workspace_id=:ws AND u.email=:email"""),params):
        raise HTTPException(409,"This person is already a member.")
    conn.execute(text("""UPDATE identity.invites SET revoked_at=now() WHERE workspace_id=:ws AND email=:email
                         AND accepted_at IS NULL AND revoked_at IS NULL"""),params)
    token = secrets.token_urlsafe(32)
    conn.execute(text("""INSERT INTO identity.invites(workspace_id,email,role,department,digest)
                         VALUES (:ws,:email,:role,:department,:digest)"""),{**params,"digest":digest(token)})
    return token


@router.post("/invitations", status_code=201)
def invite(data: Invitation, access: Access = Depends(admin_scope)):
    with engine.begin() as conn:
        lock_admin(conn,access)
        return {"token":issue_invitation(conn,access.workspace_id,data)}


@router.post("/invitations/preview")
def preview_invite(data: InviteToken):
    with engine.connect() as conn:
        invitation = conn.execute(text("""
            SELECT i.email,w.name AS workspace,i.role,i.department,i.expires_at,
                   EXISTS(SELECT FROM identity.users u WHERE u.email=i.email) AS existing_account
            FROM identity.invites i JOIN identity.workspaces w ON w.id=i.workspace_id
            WHERE digest=:token AND expires_at>now() AND accepted_at IS NULL AND revoked_at IS NULL
        """),{"token":digest(data.token)}).mappings().first()
    if not invitation:
        raise HTTPException(410,"This invitation has expired or is no longer available.")
    return dict(invitation)


@router.post("/invitations/accept")
def accept(data: Redeem, request: Request, response: Response):
    throttle(request,"invite:"+digest(data.token))
    with engine.begin() as conn:
        # Serialize acceptance with administration of the same workspace.
        conn.execute(text("""SELECT w.id FROM identity.workspaces w JOIN identity.invites i ON i.workspace_id=w.id
                             WHERE i.digest=:token FOR UPDATE OF w"""),{"token":digest(data.token)})
        invitation = conn.execute(text("""
            SELECT * FROM identity.invites WHERE digest=:token AND expires_at>clock_timestamp()
            AND revoked_at IS NULL AND accepted_at IS NULL FOR UPDATE
        """),{"token":digest(data.token)}).mappings().first()
        if not invitation:
            raise HTTPException(410,"This invitation has expired or is no longer available.")
        email = invitation["email"]
        user = conn.execute(text("SELECT id,password_hash FROM identity.users WHERE email=:email FOR SHARE"),
                            {"email":email}).mappings().first()
        if user:
            if not check_password(user["password_hash"],data.password):
                raise HTTPException(401,"Enter your existing account password.")
            user_id = user["id"]
        else:
            if len(data.password)<12:
                raise HTTPException(422,"Choose a password with at least 12 characters.")
            user_id = conn.scalar(text("""INSERT INTO identity.users(email,password_hash) VALUES (:email,:hash)
                                          ON CONFLICT (email) DO NOTHING RETURNING id"""),
                                  {"email":email,"hash":hasher.hash(data.password)})
            if not user_id:
                raise HTTPException(409,"Your account already exists. Use its current password.")
        params = {**invitation,"user":user_id}
        conn.execute(text("""INSERT INTO identity.memberships VALUES (:workspace_id,:user,:role,:department)
                             ON CONFLICT DO NOTHING"""),params)
        conn.execute(text("UPDATE identity.invites SET accepted_at=now() WHERE id=:id"),params)
        new_session(conn,request,response,user_id,invitation["workspace_id"])
    return {"email":email}


@router.get("/members")
def members(access: Access = Depends(admin_scope)):
    with engine.connect() as conn:
        params={"ws":access.workspace_id}
        users=conn.execute(text("""
            SELECT u.id,u.email,m.role,m.department FROM identity.memberships m
            JOIN identity.users u ON u.id=m.user_id WHERE workspace_id=:ws ORDER BY u.email
        """),params).mappings().all()
        invites=conn.execute(text("""
            SELECT id,email,role,department,expires_at FROM identity.invites WHERE workspace_id=:ws
            AND accepted_at IS NULL AND revoked_at IS NULL AND expires_at>now() ORDER BY email
        """),params).mappings().all()
    return {"members":users,"invitations":invites}


@router.delete("/invitations/{invitation_id}",status_code=204)
def revoke_invite(invitation_id: UUID, access: Access = Depends(admin_scope)):
    with engine.begin() as conn:
        lock_admin(conn,access)
        changed=conn.execute(text("""UPDATE identity.invites SET revoked_at=now()
            WHERE workspace_id=:ws AND id=:id AND accepted_at IS NULL AND revoked_at IS NULL"""),
            {"ws":access.workspace_id,"id":invitation_id}).rowcount
        if not changed:
            raise HTTPException(404,"Pending invitation not found.")


def change_member(conn, access, user_id, grant):
    lock_admin(conn,access)
    params={"ws":access.workspace_id,"id":user_id}
    old=conn.scalar(text("SELECT role FROM identity.memberships WHERE workspace_id=:ws AND user_id=:id"),params)
    if not old:
        raise HTTPException(404,"Member not found.")
    if old=="admin" and (not grant or grant.role!="admin"):
        others=conn.scalar(text("""SELECT count(*) FROM identity.memberships
                                  WHERE workspace_id=:ws AND role='admin' AND user_id<>:id"""),params)
        if not others:
            raise HTTPException(409,"Keep at least one workspace administrator.")
    if grant:
        conn.execute(text("""UPDATE identity.memberships SET role=:role,department=:department
                             WHERE workspace_id=:ws AND user_id=:id"""),{**params,**grant.model_dump()})
    else:
        conn.execute(text("DELETE FROM identity.memberships WHERE workspace_id=:ws AND user_id=:id"),params)
        conn.execute(text("UPDATE identity.sessions SET workspace_id=NULL WHERE workspace_id=:ws AND user_id=:id"),params)


@router.put("/members/{user_id}",status_code=204)
def update_member(user_id: UUID, data: Grant, access: Access = Depends(admin_scope)):
    with engine.begin() as conn:
        change_member(conn,access,user_id,data)


@router.delete("/members/{user_id}",status_code=204)
def remove_member(user_id: UUID, access: Access = Depends(admin_scope)):
    with engine.begin() as conn:
        change_member(conn,access,user_id,None)
