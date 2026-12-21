from fastapi import FastAPI
from app.routers import auth, experiments, info


def create_app() -> FastAPI:
    app = FastAPI(title="arXiv Research API", version="1.1.0")
    for module in (info, auth, experiments):
        app.include_router(module.router)
    return app


app = create_app()
