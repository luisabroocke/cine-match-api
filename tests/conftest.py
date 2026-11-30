"""Fixtures: usa o mini-dataset (data/sample) e um banco SQLite temporário, isolados do ambiente real."""
import os
import tempfile
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "data" / "sample"

# Precisa ser definido ANTES de importar app.main
_tmp = tempfile.mkdtemp(prefix="recsys_test_")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["DATA_DIR"] = str(SAMPLE)

from fastapi.testclient import TestClient  # noqa: E402

from app.main import create_app  # noqa: E402
from app.recommender import HybridRecommender  # noqa: E402


@pytest.fixture(scope="session")
def model() -> HybridRecommender:
    movies = pd.read_csv(SAMPLE / "movies.csv")
    ratings = pd.read_csv(SAMPLE / "ratings.csv")
    return HybridRecommender().fit(movies, ratings)


@pytest.fixture(scope="session")
def client():
    with TestClient(create_app()) as c:  # `with` executa o lifespan (cria tabelas, carrega dados, treina)
        yield c
