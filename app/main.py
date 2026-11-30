"""Ponto de entrada da API. Rodar: uvicorn app.main:app --reload  ->  http://localhost:8000/docs"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.orm import sessionmaker

from .config import Settings
from .data_loader import resolve_data_dir, seed_if_empty
from .database import Base, make_engine
from .routes import router
from .service import RecommenderService

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

DESCRIPTION = """
API de recomendação de filmes sobre o dataset **MovieLens**, com modelo **híbrido**
(filtragem colaborativa item-item + filtragem baseada em conteúdo + prior de popularidade).

Fluxo típico: `POST /users` → `PUT /users/{id}/preferences` → `POST /users/{id}/ratings`
→ `GET /users/{id}/recommendations`.
"""


def create_app() -> FastAPI:
    settings = Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = make_engine(settings.database_url)
        Base.metadata.create_all(engine)
        seed_if_empty(engine, resolve_data_dir(settings.data_dir))
        service = RecommenderService(engine, alpha=settings.alpha,
                                     popularity_weight=settings.popularity_weight, shrink=settings.shrink)
        service.retrain()
        app.state.engine = engine
        app.state.SessionLocal = sessionmaker(engine, expire_on_commit=False)
        app.state.service = service
        yield
        engine.dispose()

    app = FastAPI(title="Sistema de Recomendação de Filmes", description=DESCRIPTION,
                  version="1.0.0", lifespan=lifespan)
    app.include_router(router)
    return app


app = create_app()
