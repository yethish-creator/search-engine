"""FastAPI application factory. Run with: uvicorn src.app:app"""

from fastapi import FastAPI

from src.controller import router
from src.utils.logging_utils import setup_logging


def create_app() -> FastAPI:
    setup_logging()
    app = FastAPI(title="Page Research Search", version="1.0.0",
                  description="Finds official page research for a topic on any company's website.")
    app.include_router(router)
    return app


app = create_app()
