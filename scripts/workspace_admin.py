"""Provision a workspace owner's one-time invitation or recover a local account."""
import argparse
from getpass import getpass
import os
from pathlib import Path
import sys

from sqlalchemy import text

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.database import engine
from app.identity import Email, Invitation, create_space, hasher, issue_invitation


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest="command",required=True)
    owner=commands.add_parser("invite-admin")
    owner.add_argument("--email",required=True)
    space=owner.add_mutually_exclusive_group(required=True)
    space.add_argument("--new-workspace")
    space.add_argument("--workspace-id")
    owner.add_argument("--output",required=True,type=Path)
    reset=commands.add_parser("reset-password")
    reset.add_argument("--email",required=True)
    args=parser.parse_args()
    email=Email(email=args.email).email
    with engine.begin() as conn:
        if args.command=="reset-password":
            password=getpass("New password (12 characters minimum): ")
            if len(password)<12 or len(password)>256 or password!=getpass("Confirm password: "):
                parser.error("Passwords must match and contain 12–256 characters.")
            user=conn.scalar(text("UPDATE identity.users SET password_hash=:hash WHERE email=:email RETURNING id"),
                             {"hash":hasher.hash(password),"email":email})
            if not user:
                parser.error("Account not found.")
            conn.execute(text("DELETE FROM identity.sessions WHERE user_id=:id"),{"id":user})
            return
        ws=args.workspace_id or create_space(conn,args.new_workspace)
        token=issue_invitation(conn,ws,Invitation(email=email,role="admin"))
        base=os.getenv("OLIST_PUBLIC_ORIGIN","http://127.0.0.1:8000").rstrip("/")
        args.output.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        with os.fdopen(os.open(args.output,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),"w") as handle:
            handle.write(f"Workspace: {ws}\nEmail: {email}\nInvitation: {base}/accept-invitation#token={token}\n")
    print("Private invitation saved to",args.output)


if __name__=="__main__":
    main()
