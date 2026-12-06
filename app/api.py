from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import analytics, cases, customer_service, planning, replay, shipping

app = FastAPI(title="Olist decision platform", version="1")
for module in (replay, shipping, customer_service, planning, analytics, cases):
    app.include_router(module.router)


WEB = Path(__file__).parent / "web"
app.mount("/assets", StaticFiles(directory=WEB), name="assets")


@app.get("/", include_in_schema=False)
@app.get("/shipping", include_in_schema=False)
def shipping_dashboard():
    return FileResponse(WEB / "index.html")


@app.get("/planning", include_in_schema=False)
def planning_dashboard():
    return FileResponse(WEB / "planning.html")
