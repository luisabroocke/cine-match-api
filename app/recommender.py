"""
Modelo de recomendação HÍBRIDO (sem frameworks pesados: só numpy/scipy/scikit-learn).

Score final de um filme j para um usuário u:

    score(j) = alpha * CF(j) + (1 - alpha) * CONTEUDO(j) + beta * POPULARIDADE(j)

1. CF (filtragem colaborativa item-item, "cosseno ajustado"):
   cada filme é um vetor de avaliações centradas na média de cada usuário.
   A similaridade entre filmes é o cosseno desses vetores. O score de j é a média
   ponderada das notas (centradas) que o usuário deu aos filmes parecidos com j.
   A similaridade é calculada sob demanda, só entre os filmes que o usuário avaliou
   e o catálogo, então a matriz item x item (9.7k x 9.7k) nunca fica na memória.

2. CONTEÚDO (TF-IDF): cada filme vira um vetor de gêneros + década do lançamento.
   O perfil do usuário é a soma desses vetores ponderada pelas notas (centradas).
   Também entram os gêneros favoritos declarados pelo usuário.

3. POPULARIDADE: média bayesiana das notas (filmes com poucas notas são puxados
   para a média global), usada como prior leve e para desempate.

Cold start:
   - sem notas e sem gêneros favoritos -> ranking de popularidade
   - sem notas, com gêneros favoritos   -> conteúdo + popularidade
   - com notas                          -> híbrido completo
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

_YEAR_RE = re.compile(r"\((\d{4})\)\s*$")
_NO_GENRE = "(no genres listed)"


def _tokenize(doc: str) -> list[str]:
    return [t for t in doc.split("|") if t]


def _features(title: str, genres: str) -> str:
    tokens = [g for g in (genres or "").split("|") if g and g != _NO_GENRE]
    m = _YEAR_RE.search(title)
    if m:
        tokens.append(f"decade_{int(m.group(1)) // 10 * 10}s")
    return "|".join(tokens)


def _scale(x: np.ndarray) -> np.ndarray:
    m = np.abs(x).max() if x.size else 0.0
    return x / m if m > 0 else x


def _minmax(x: np.ndarray) -> np.ndarray:
    if x.size == 0:
        return x
    lo, hi = x.min(), x.max()
    return (x - lo) / (hi - lo) if hi > lo else np.zeros_like(x)


class HybridRecommender:
    def __init__(self, alpha: float = 0.7, popularity_weight: float = 0.15,
                 shrink: float = 1.0, prior_votes: float = 20.0, user_mean_shrink: float = 5.0):
        self.alpha = alpha
        self.popularity_weight = popularity_weight
        self.shrink = shrink
        self.prior_votes = prior_votes
        self.user_mean_shrink = user_mean_shrink
        self.fitted = False

    # ------------------------------------------------------------------ treino
    def fit(self, movies: pd.DataFrame, ratings: pd.DataFrame) -> "HybridRecommender":
        """movies: [movieId, title, genres]; ratings: [userId, movieId, rating]."""
        movies = movies.drop_duplicates("movieId").reset_index(drop=True)
        self.movie_ids = movies["movieId"].to_numpy()
        self.movie_index = {int(m): i for i, m in enumerate(self.movie_ids)}
        self.titles = movies["title"].tolist()
        self.genres = [(g or "").split("|") if g and g != _NO_GENRE else [] for g in movies["genres"].fillna("")]
        n_items = len(self.movie_ids)

        # --- conteúdo
        docs = [_features(t, g) for t, g in zip(movies["title"], movies["genres"].fillna(""))]
        self.tfidf = TfidfVectorizer(tokenizer=_tokenize, lowercase=False, token_pattern=None)
        self.content_matrix = normalize(self.tfidf.fit_transform(docs)).tocsr()
        self.genre_map = {g.lower(): g for gl in self.genres for g in gl}  # lower -> canônico
        self.genre_list = sorted(self.genre_map.values())

        # --- ratings
        r = ratings[ratings["movieId"].isin(self.movie_index)]
        self.n_ratings = len(r)
        self.global_mean = float(r["rating"].mean()) if len(r) else 3.5

        if len(r):
            user_mean = r.groupby("userId")["rating"].transform("mean")
            centered = (r["rating"] - user_mean).to_numpy(dtype=float)
            u_codes, u_uniques = pd.factorize(r["userId"])
            i_codes = r["movieId"].map(self.movie_index).to_numpy(dtype=int)
            mat = sparse.csr_matrix((centered, (i_codes, u_codes)), shape=(n_items, len(u_uniques)))
            mat.eliminate_zeros()
            counts = np.bincount(i_codes, minlength=n_items).astype(float)
            sums = np.bincount(i_codes, weights=r["rating"].to_numpy(dtype=float), minlength=n_items)
        else:
            mat = sparse.csr_matrix((n_items, 1))
            counts = np.zeros(n_items)
            sums = np.zeros(n_items)

        self.item_user = normalize(mat).tocsr()
        means = np.where(counts > 0, sums / np.maximum(counts, 1), self.global_mean)
        bayes = (counts * means + self.prior_votes * self.global_mean) / (counts + self.prior_votes)
        self.popularity = _minmax(bayes)
        self.rating_count = counts

        self.trained_at = datetime.now(timezone.utc)
        self.fitted = True
        return self

    # ------------------------------------------------------------- utilidades
    def normalize_genres(self, genres: list[str]) -> list[str]:
        """Converte para a grafia canônica; levanta ValueError com os gêneros inválidos."""
        out, unknown = [], []
        for g in genres:
            canon = self.genre_map.get(g.strip().lower())
            if canon is None:
                unknown.append(g)
            elif canon not in out:
                out.append(canon)
        if unknown:
            raise ValueError(f"Gêneros desconhecidos: {unknown}. Veja GET /genres.")
        return out

    def _format(self, i: int, score: float, cf: float = 0.0, content: float = 0.0) -> dict:
        return {
            "movie_id": int(self.movie_ids[i]),
            "title": self.titles[i],
            "genres": self.genres[i],
            "score": round(float(score), 4),
            "cf_score": round(float(cf), 4),
            "content_score": round(float(content), 4),
            "popularity_score": round(float(self.popularity[i]), 4),
        }

    @staticmethod
    def _top(scores: np.ndarray, n: int) -> np.ndarray:
        n = min(n, len(scores))
        if n <= 0:
            return np.array([], dtype=int)
        idx = np.argpartition(-scores, n - 1)[:n]
        idx = idx[np.isfinite(scores[idx])]
        return idx[np.argsort(-scores[idx])]

    # ------------------------------------------------------------ componentes
    def _cf_scores(self, idx: np.ndarray, w: np.ndarray) -> np.ndarray:
        sims = (self.item_user[idx] @ self.item_user.T).tocsr()  # (n_avaliados, n_itens)
        num = sims.T @ w
        den = np.asarray(abs(sims).sum(axis=0)).ravel()
        return num / (den + self.shrink)

    def _content_scores(self, idx: np.ndarray, w: np.ndarray, favorite_genres: list[str]) -> np.ndarray:
        n_feat = self.content_matrix.shape[1]
        profile = np.zeros(n_feat)
        if len(idx):
            profile = np.asarray(self.content_matrix[idx].T @ w).ravel()
            nrm = np.linalg.norm(profile)
            if nrm > 0:
                profile = profile / nrm
        fav = np.zeros(n_feat)
        for g in favorite_genres:
            col = self.tfidf.vocabulary_.get(g)
            if col is not None:
                fav[col] = self.tfidf.idf_[col]
        if fav.any():
            fav = fav / np.linalg.norm(fav)
            profile = profile + (1.0 if not len(idx) else 0.5) * fav
        if not profile.any():
            return np.zeros(len(self.movie_ids))
        return np.asarray(self.content_matrix @ profile).ravel() / np.linalg.norm(profile)

    # ------------------------------------------------------------ recomendação
    def recommend(self, user_ratings: dict[int, float], favorite_genres: list[str] | None = None,
                  n: int = 10, alpha: float | None = None, exclude_seen: bool = True) -> dict:
        favorite_genres = favorite_genres or []
        pairs = [(self.movie_index[int(m)], float(r)) for m, r in user_ratings.items() if int(m) in self.movie_index]

        if not pairs and not favorite_genres:
            items = self.popular(n)
            return {"strategy": "popularity", "alpha": None, "items": items}

        a = self.alpha if alpha is None else alpha
        content_only = not pairs
        if pairs:
            idx = np.array([p[0] for p in pairs])
            r = np.array([p[1] for p in pairs])
            k = self.user_mean_shrink
            mu = (r.sum() + k * self.global_mean) / (len(r) + k)  # média do usuário suavizada
            w = r - mu
            cf = _scale(self._cf_scores(idx, w))
        else:
            idx, w = np.array([], dtype=int), np.array([])
            cf = np.zeros(len(self.movie_ids))
            a = 0.0

        content = _scale(self._content_scores(idx, w, favorite_genres))
        score = a * cf + (1 - a) * content + self.popularity_weight * self.popularity
        if exclude_seen and len(idx):
            score[idx] = -np.inf

        items = [self._format(i, score[i], cf[i], content[i]) for i in self._top(score, n)]
        return {"strategy": "content_cold_start" if content_only else "hybrid", "alpha": a, "items": items}

    def popular(self, n: int = 10) -> list[dict]:
        order = np.lexsort((-self.rating_count, -self.popularity))[:n]
        return [self._format(i, self.popularity[i], content=0.0) for i in order]

    def similar(self, movie_id: int, n: int = 10, alpha: float | None = None) -> list[dict]:
        """Filmes parecidos (item-item): mistura de similaridade colaborativa e de conteúdo."""
        a = self.alpha if alpha is None else alpha
        i = self.movie_index[int(movie_id)]
        cf = _scale((self.item_user[i] @ self.item_user.T).toarray().ravel())
        content = _scale((self.content_matrix[i] @ self.content_matrix.T).toarray().ravel())
        score = a * cf + (1 - a) * content + 0.05 * self.popularity
        score[i] = -np.inf
        return [self._format(j, score[j], cf[j], content[j]) for j in self._top(score, n)]
