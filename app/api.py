import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import analytics, dashboard, review_capacity, cases, customer_service, planning, planning_board, replay, shipping

app = FastAPI(title="Olist decision platform", version="1")
origins = [origin.strip() for origin in os.getenv("OLIST_FRONTEND_ORIGINS", "").split(",") if origin.strip()]
if origins:
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST", "PUT"],
                       allow_headers=["Content-Type"])

for module in (replay, shipping, customer_service, planning, planning_board, analytics, dashboard, review_capacity, cases):
    app.include_router(module.router)


WEB = Path(__file__).parent / "web"
app.mount("/assets", StaticFiles(directory=WEB), name="assets")


@app.get("/", include_in_schema=False)
def home_dashboard():
    return FileResponse(WEB / "home.html")


@app.get("/shipping", include_in_schema=False)
def shipping_dashboard():
    return FileResponse(WEB / "index.html")


@app.get("/planning", include_in_schema=False)
def planning_dashboard():
    return FileResponse(WEB / "planning.html")


@app.get("/customer-service", include_in_schema=False)
def customer_service_dashboard():
    return FileResponse(WEB / "customer-service.html")


@app.get("/executive", include_in_schema=False)
def executive_dashboard():
    return FileResponse(WEB / "executive.html")


@app.get("/models", include_in_schema=False)
def model_performance():
    return FileResponse(WEB / "models.html")
