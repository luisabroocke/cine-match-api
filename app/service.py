"""Camada que liga o banco ao modelo: carrega dados, treina e re-treina quando há mudanças."""
import logging
import threading

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from .recommender import HybridRecommender

log = logging.getLogger(__name__)


class RecommenderService:
    def __init__(self, engine: Engine, **model_params):
        self.engine = engine
        self.model_params = model_params
        self.model: HybridRecommender | None = None
        self.dirty = True
        self._lock = threading.Lock()

    def retrain(self) -> HybridRecommender:
        with self._lock:
            movies = pd.read_sql_query(text("SELECT id AS movieId, title, genres FROM movies"), self.engine)
            ratings = pd.read_sql_query(
                text("SELECT user_id AS userId, movie_id AS movieId, rating FROM ratings"), self.engine)
            new_model = HybridRecommender(**self.model_params).fit(movies, ratings)
            self.model = new_model  # troca atômica: requisições em andamento não quebram
            self.dirty = False
            log.info("Modelo treinado: %d filmes, %d avaliações", len(movies), len(ratings))
            return new_model

    def mark_dirty(self) -> None:
        """Chamado quando entram novos filmes/avaliações; o próximo uso re-treina."""
        self.dirty = True

    def get_model(self) -> HybridRecommender:
        if self.model is None or self.dirty:
            return self.retrain()
        return self.model
