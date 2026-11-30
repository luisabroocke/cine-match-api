"""Testes unitários do modelo (sem API, sem banco)."""
import pytest

ACTION_SCIFI = set(range(1, 15))
ROMANCE_DRAMA = set(range(15, 27))
FAMILY_COMEDY = set(range(27, 41))


def ids(result):
    return [i["movie_id"] for i in result["items"]]


def test_user_from_action_group_gets_action_movies(model):
    rated = {1: 5, 2: 4.5, 4: 5, 5: 4.5, 6: 4, 7: 4.5}  # só filmes do grupo A
    out = model.recommend(rated, n=5)
    assert out["strategy"] == "hybrid"
    assert len(set(ids(out)) & ACTION_SCIFI) >= 4


def test_user_from_family_group_gets_family_movies(model):
    out = model.recommend({27: 5, 28: 5, 29: 4.5, 31: 5}, n=5)
    assert len(set(ids(out)) & FAMILY_COMEDY) >= 4


def test_exclude_seen(model):
    rated = {1: 5, 2: 5, 3: 4}
    assert not set(ids(model.recommend(rated, n=40))) & set(rated)
    assert set(rated) <= set(ids(model.recommend(rated, n=40, exclude_seen=False)))


def test_cold_start_without_anything_returns_popularity(model):
    out = model.recommend({}, [], n=7)
    assert out["strategy"] == "popularity"
    assert len(out["items"]) == 7


def test_cold_start_with_favorite_genres_uses_content(model):
    out = model.recommend({}, ["Animation", "Children"], n=5)
    assert out["strategy"] == "content_cold_start"
    animated = [i for i in out["items"] if {"Animation", "Children"} & set(i["genres"])]
    assert len(animated) >= 4


def test_alpha_extremes_change_ranking_scores(model):
    rated = {1: 5, 5: 5, 22: 4.5}
    cf_only = model.recommend(rated, n=5, alpha=1.0)
    content_only = model.recommend(rated, n=5, alpha=0.0)
    assert cf_only["alpha"] == 1.0 and content_only["alpha"] == 0.0
    assert ids(cf_only) != ids(content_only) or cf_only["items"][0]["score"] != content_only["items"][0]["score"]


def test_similar_movies(model):
    out = model.similar(5, n=3)  # Star Wars
    assert 5 not in [i["movie_id"] for i in out]
    assert len({i["movie_id"] for i in out} & ACTION_SCIFI) >= 2


def test_scores_are_sorted_desc(model):
    scores = [i["score"] for i in model.recommend({1: 5, 15: 3}, n=10)["items"]]
    assert scores == sorted(scores, reverse=True)


def test_unknown_movie_ids_are_ignored(model):
    out = model.recommend({9999: 5}, n=3)
    assert out["strategy"] == "popularity"


def test_normalize_genres(model):
    assert model.normalize_genres(["sci-fi", "ACTION", "action"]) == ["Sci-Fi", "Action"]
    with pytest.raises(ValueError):
        model.normalize_genres(["Nope"])
