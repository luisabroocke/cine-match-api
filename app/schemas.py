"""Contratos da API (Pydantic) — também alimentam a documentação Swagger."""
from pydantic import BaseModel, ConfigDict, Field, field_validator


class UserCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=100, examples=["Maria"])
    favorite_genres: list[str] = Field(default_factory=list, examples=[["Sci-Fi", "Action"]])


class PreferencesUpdate(BaseModel):
    favorite_genres: list[str] = Field(examples=[["Comedy", "Animation"]])


class UserOut(BaseModel):
    id: int
    name: str
    favorite_genres: list[str]
    n_ratings: int


class MovieCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=300, examples=["Dune (2021)"])
    genres: list[str] = Field(default_factory=list, examples=[["Adventure", "Sci-Fi"]])

    @field_validator("genres")
    @classmethod
    def _clean_genres(cls, v: list[str]) -> list[str]:
        out = []
        for g in v:
            g = g.strip()
            if not g or "|" in g:
                raise ValueError("Gênero vazio ou contendo '|' não é permitido")
            if g not in out:
                out.append(g)
        return out


class MovieOut(BaseModel):
    id: int
    title: str
    genres: list[str]


class RatingCreate(BaseModel):
    movie_id: int
    rating: float = Field(ge=0.5, le=5.0, examples=[4.5], description="0.5 a 5.0, em passos de 0.5")

    @field_validator("rating")
    @classmethod
    def _step(cls, v: float) -> float:
        if (v * 2) % 1 != 0:
            raise ValueError("A nota deve ser múltipla de 0.5")
        return v


class RatingOut(BaseModel):
    movie_id: int
    title: str
    rating: float


class RecommendedMovie(BaseModel):
    movie_id: int
    title: str
    genres: list[str]
    score: float
    cf_score: float
    content_score: float
    popularity_score: float


class RecommendationsOut(BaseModel):
    user_id: int
    strategy: str = Field(description="hybrid | content_cold_start | popularity")
    alpha: float | None
    items: list[RecommendedMovie]
