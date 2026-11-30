"""Endpoints da API."""
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import Movie, Rating, User
from .schemas import (MovieCreate, MovieOut, PreferencesUpdate, RatingCreate, RatingOut,
                      RecommendationsOut, RecommendedMovie, UserCreate, UserOut)
from .service import RecommenderService

router = APIRouter()


# ----------------------------------------------------------------- dependências
def get_db(request: Request):
    with request.app.state.SessionLocal() as db:
        yield db


def get_service(request: Request) -> RecommenderService:
    return request.app.state.service


def _split(s: str) -> list[str]:
    return [g for g in s.split("|") if g]


def _user_or_404(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, f"Usuário {user_id} não encontrado")
    return user


def _movie_or_404(db: Session, movie_id: int) -> Movie:
    movie = db.get(Movie, movie_id)
    if movie is None:
        raise HTTPException(404, f"Filme {movie_id} não encontrado")
    return movie


def _user_out(db: Session, user: User) -> UserOut:
    n = db.scalar(select(func.count()).select_from(Rating).where(Rating.user_id == user.id))
    return UserOut(id=user.id, name=user.name, favorite_genres=_split(user.favorite_genres), n_ratings=n)


def _movie_out(m: Movie) -> MovieOut:
    return MovieOut(id=m.id, title=m.title, genres=_split(m.genres))


def _validate_genres(service: RecommenderService, genres: list[str]) -> list[str]:
    try:
        return service.get_model().normalize_genres(genres)
    except ValueError as e:
        raise HTTPException(422, str(e))


# ---------------------------------------------------------------------- sistema
@router.get("/health", tags=["Sistema"], summary="Status da API e do modelo")
def health(service: RecommenderService = Depends(get_service)):
    m = service.get_model()
    return {"status": "ok", "movies": len(m.movie_ids), "ratings": m.n_ratings,
            "model_trained_at": m.trained_at.isoformat()}


@router.get("/genres", tags=["Sistema"], summary="Gêneros válidos para preferências")
def genres(service: RecommenderService = Depends(get_service)):
    return service.get_model().genre_list


@router.post("/model/retrain", tags=["Sistema"], summary="Re-treina o modelo com os dados atuais do banco")
def retrain(service: RecommenderService = Depends(get_service)):
    m = service.retrain()
    return {"status": "ok", "movies": len(m.movie_ids), "ratings": m.n_ratings,
            "model_trained_at": m.trained_at.isoformat()}


# --------------------------------------------------------------------- usuários
@router.post("/users", response_model=UserOut, status_code=201, tags=["Usuários"], summary="Adicionar usuário")
def create_user(payload: UserCreate, db: Session = Depends(get_db),
                service: RecommenderService = Depends(get_service)):
    favs = _validate_genres(service, payload.favorite_genres)
    user = User(name=payload.name, favorite_genres="|".join(favs))
    db.add(user)
    db.commit()
    db.refresh(user)
    return _user_out(db, user)


@router.get("/users/{user_id}", response_model=UserOut, tags=["Usuários"], summary="Consultar usuário")
def get_user(user_id: int, db: Session = Depends(get_db)):
    return _user_out(db, _user_or_404(db, user_id))


@router.put("/users/{user_id}/preferences", response_model=UserOut, tags=["Usuários"],
            summary="Atualizar preferências (gêneros favoritos)")
def update_preferences(user_id: int, payload: PreferencesUpdate, db: Session = Depends(get_db),
                       service: RecommenderService = Depends(get_service)):
    user = _user_or_404(db, user_id)
    user.favorite_genres = "|".join(_validate_genres(service, payload.favorite_genres))
    db.commit()
    return _user_out(db, user)


@router.post("/users/{user_id}/ratings", response_model=RatingOut, status_code=201, tags=["Usuários"],
             summary="Avaliar um filme (cria ou atualiza a nota)")
def rate_movie(user_id: int, payload: RatingCreate, response: Response, db: Session = Depends(get_db),
               service: RecommenderService = Depends(get_service)):
    _user_or_404(db, user_id)
    movie = _movie_or_404(db, payload.movie_id)
    rating = db.scalar(select(Rating).where(Rating.user_id == user_id, Rating.movie_id == payload.movie_id))
    if rating is None:
        db.add(Rating(user_id=user_id, movie_id=payload.movie_id, rating=payload.rating))
    else:
        rating.rating = payload.rating
        response.status_code = 200
    db.commit()
    service.mark_dirty()
    return RatingOut(movie_id=movie.id, title=movie.title, rating=payload.rating)


@router.get("/users/{user_id}/ratings", response_model=list[RatingOut], tags=["Usuários"],
            summary="Listar avaliações do usuário")
def list_ratings(user_id: int, db: Session = Depends(get_db)):
    _user_or_404(db, user_id)
    rows = db.execute(select(Rating.movie_id, Movie.title, Rating.rating).join(Movie, Movie.id == Rating.movie_id)
                      .where(Rating.user_id == user_id).order_by(Rating.rating.desc(), Movie.title)).all()
    return [RatingOut(movie_id=m, title=t, rating=r) for m, t, r in rows]


@router.get("/users/{user_id}/recommendations", response_model=RecommendationsOut, tags=["Recomendações"],
            summary="Recomendações para um usuário")
def recommendations(user_id: int,
                    n: int = Query(10, ge=1, le=100, description="Quantidade de filmes"),
                    alpha: float | None = Query(None, ge=0, le=1,
                                                description="Peso do filtro colaborativo (0 = só conteúdo, 1 = só CF)"),
                    exclude_seen: bool = Query(True, description="Esconde filmes que o usuário já avaliou"),
                    db: Session = Depends(get_db), service: RecommenderService = Depends(get_service)):
    user = _user_or_404(db, user_id)
    rated = {m: r for m, r in db.execute(select(Rating.movie_id, Rating.rating).where(Rating.user_id == user_id))}
    model = service.get_model()
    result = model.recommend(rated, _split(user.favorite_genres), n=n, alpha=alpha, exclude_seen=exclude_seen)
    return RecommendationsOut(user_id=user_id, **result)


# ----------------------------------------------------------------------- filmes
@router.post("/movies", response_model=MovieOut, status_code=201, tags=["Filmes"], summary="Adicionar filme (item)")
def create_movie(payload: MovieCreate, db: Session = Depends(get_db),
                 service: RecommenderService = Depends(get_service)):
    movie = Movie(title=payload.title, genres="|".join(payload.genres))
    db.add(movie)
    db.commit()
    db.refresh(movie)
    service.mark_dirty()
    return _movie_out(movie)


@router.get("/movies", response_model=list[MovieOut], tags=["Filmes"], summary="Buscar filmes por título")
def list_movies(search: str | None = None, limit: int = Query(20, ge=1, le=200), offset: int = Query(0, ge=0),
                db: Session = Depends(get_db)):
    q = select(Movie).order_by(Movie.id).limit(limit).offset(offset)
    if search:
        q = q.where(Movie.title.ilike(f"%{search}%"))
    return [_movie_out(m) for m in db.scalars(q)]


# /movies/popular precisa vir ANTES de /movies/{movie_id}
@router.get("/movies/popular", response_model=list[RecommendedMovie], tags=["Recomendações"],
            summary="Filmes mais bem avaliados (média bayesiana)")
def popular(n: int = Query(10, ge=1, le=100), service: RecommenderService = Depends(get_service)):
    return service.get_model().popular(n)


@router.get("/movies/{movie_id}", response_model=MovieOut, tags=["Filmes"], summary="Consultar filme")
def get_movie(movie_id: int, db: Session = Depends(get_db)):
    return _movie_out(_movie_or_404(db, movie_id))


@router.get("/movies/{movie_id}/similar", response_model=list[RecommendedMovie], tags=["Recomendações"],
            summary="Filmes parecidos com um filme")
def similar(movie_id: int, n: int = Query(10, ge=1, le=100), alpha: float | None = Query(None, ge=0, le=1),
            db: Session = Depends(get_db), service: RecommenderService = Depends(get_service)):
    _movie_or_404(db, movie_id)
    return service.get_model().similar(movie_id, n=n, alpha=alpha)
