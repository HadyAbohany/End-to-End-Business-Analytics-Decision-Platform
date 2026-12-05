from fastapi import FastAPI

from . import analytics, cases, customer_service, planning, replay, shipping

app = FastAPI(title="Olist decision platform", version="1")
for module in (replay, shipping, customer_service, planning, analytics, cases):
    app.include_router(module.router)
