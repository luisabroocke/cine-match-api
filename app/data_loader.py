"""Carrega o dataset MovieLens (movies.csv / ratings.csv) para o banco na primeira execução."""
import logging
from pathlib import Path

import pandas as pd
from sqlalchemy import func, insert, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from .config import BASE_DIR
from .models import Movie, Rating, User

log = logging.getLogger(__name__)
SAMPLE_DIR = BASE_DIR / "data" / "sample"


def resolve_data_dir(configured: Path) -> Path:
    """Usa o MovieLens completo se existir; senão cai no mini-dataset de exemplo."""
    if (configured / "movies.csv").exists() and (configured / "ratings.csv").exists():
        return configured
    log.warning("MovieLens não encontrado em %s. Usando amostra em %s "
                "(rode `python -m scripts.download_data` para baixar o dataset real).",
                configured, SAMPLE_DIR)
    return SAMPLE_DIR


def seed_if_empty(engine: Engine, data_dir: Path) -> bool:
    """Popula o banco se estiver vazio. Retorna True se carregou dados."""
    with Session(engine) as s:
        if s.scalar(select(func.count()).select_from(Movie)):
            return False

    movies = pd.read_csv(data_dir / "movies.csv")
    ratings = pd.read_csv(data_dir / "ratings.csv")
    ratings = ratings[ratings.movieId.isin(movies.movieId)]

    user_ids = sorted(int(u) for u in ratings.userId.unique())
    with Session(engine) as s:
        s.execute(insert(Movie), [
            {"id": int(r.movieId), "title": r.title, "genres": r.genres}
            for r in movies.itertuples(index=False)
        ])
        s.execute(insert(User), [{"id": u, "name": f"user_{u}", "favorite_genres": ""} for u in user_ids])
        s.execute(insert(Rating), [
            {"user_id": int(r.userId), "movie_id": int(r.movieId), "rating": float(r.rating)}
            for r in ratings.itertuples(index=False)
        ])
        s.commit()
    log.info("Banco populado: %d filmes, %d usuários, %d avaliações",
             len(movies), len(user_ids), len(ratings))
    return True
