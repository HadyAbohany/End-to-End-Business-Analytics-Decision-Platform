import html
from pathlib import Path
from urllib.parse import quote

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.staticfiles import StaticFiles

from . import analytics, cases, customer_service, dashboard, identity, planning, planning_board, replay, review_capacity, shipping
from .access import Access, DEMO_EMPLOYEES, DEPARTMENT_PAGES, admin_scope, employee_demo_workspace, local_demo_available, session_scope, verify_write, workspace_scope

app = FastAPI(title="Olist decision platform", version="1")
WEB = Path(__file__).parent / "web"
app.include_router(identity.router)
for module in (replay, shipping, customer_service, planning, planning_board, analytics, dashboard, review_capacity, cases):
    app.include_router(module.router, dependencies=[Depends(workspace_scope)])


@app.middleware("http")
async def browser_protection(request: Request, call_next):
    try:
        verify_write(request)
    except HTTPException as error:
        return JSONResponse({"detail":error.detail},status_code=error.status_code)
    response = await call_next(request)
    if not request.url.path.startswith("/assets/"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    return response


class Assets(StaticFiles):
    async def get_response(self, path, scope):
        if Path(path).suffix not in (".css",".js",".json",".webp"):
            raise HTTPException(404,"Asset not found.")
        return await super().get_response(path,scope)


app.mount("/assets", Assets(directory=WEB), name="assets")

PAGES = {"/":"home.html","/shipping":"index.html","/planning":"planning.html",
         "/customer-service":"customer-service.html","/executive":"executive.html","/models":"models.html",
         "/product-intelligence":"product-intelligence.html", "/customer-retention":"customer-retention.html",
         "/payments-installments":"payments-installments.html", "/seller-scorecards":"seller-scorecards.html", "/market-explorer":"market-explorer.html", "/members":"members.html","/workspaces":"workspaces.html"}


@app.exception_handler(StarletteHTTPException)
async def access_error(request: Request, exc):
    if request.url.path in PAGES and exc.status_code in (401,403):
        target = request.url.path + ("?"+request.url.query if request.url.query else "")
        url = "/sign-in?next="+quote(target,safe="") if exc.status_code==401 else "/access-denied"
        return RedirectResponse(url,303)
    return JSONResponse({"detail":exc.detail},status_code=exc.status_code,headers=exc.headers)


def workspace_page(request: Request, access: Access = Depends(session_scope)):
    path = request.url.path
    if path!="/workspaces" and not access.workspace_id:
        return RedirectResponse("/workspaces",303)
    if path=="/members":
        admin_scope(request,access)
    department_page = DEPARTMENT_PAGES.get(access.department)
    if department_page and path == "/":
        return RedirectResponse(department_page, 303)
    if department_page and path not in (department_page, "/workspaces"):
        raise HTTPException(403, "This page is outside your department.")
    info = {"workspace":access.workspace_id or "", "role":access.role or "", "department":access.department or "",
            "workspace-name":access.workspace_name or "", "department-page":department_page or ""}
    attrs = " ".join(f'data-{k}="{html.escape(str(v),quote=True)}"' for k,v in info.items())
    return HTMLResponse((WEB/PAGES[path]).read_text().replace("<body ",f"<body {attrs} ",1))


for route in PAGES:
    app.add_api_route(route,workspace_page,methods=["GET"],include_in_schema=False)


@app.get("/sign-in",include_in_schema=False)
@app.get("/accept-invitation",include_in_schema=False)
@app.get("/access-denied",include_in_schema=False)
def account_page(request: Request):
    if (request.url.path == "/sign-in" and request.query_params.get("mode") != "account"
            and local_demo_available(request)):
        aliases = sorted(DEMO_EMPLOYEES) if employee_demo_workspace(request) else []
        options = "".join(f'<option value="{email}"></option>' for email in ["admin@olist.example", *aliases])
        page = (WEB/"account.html").read_text().replace("<body ", '<body data-local-demo="1" ', 1)
        return HTMLResponse(page.replace("</form>", f'<datalist id="demo-emails">{options}</datalist></form>', 1))
    return FileResponse(WEB/"account.html")
