"""Testes de integração: API + banco + modelo funcionando juntos."""


def new_user(client, **kw):
    r = client.post("/users", json={"name": "Teste", **kw})
    assert r.status_code == 201, r.text
    return r.json()


def test_health_and_docs(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["movies"] >= 40
    assert client.get("/docs").status_code == 200  # Swagger UI
    paths = client.get("/openapi.json").json()["paths"]
    assert "/users" in paths and "/users/{user_id}/recommendations" in paths


def test_genres_endpoint(client):
    g = client.get("/genres").json()
    assert "Sci-Fi" in g and "Animation" in g


def test_create_and_get_user(client):
    u = new_user(client, favorite_genres=["sci-fi"])
    assert u["favorite_genres"] == ["Sci-Fi"] and u["n_ratings"] == 0
    assert client.get(f"/users/{u['id']}").json()["name"] == "Teste"


def test_create_user_invalid_genre(client):
    r = client.post("/users", json={"name": "X", "favorite_genres": ["Inexistente"]})
    assert r.status_code == 422


def test_unknown_user_404(client):
    assert client.get("/users/999999").status_code == 404
    assert client.get("/users/999999/recommendations").status_code == 404
    assert client.put("/users/999999/preferences", json={"favorite_genres": []}).status_code == 404


def test_update_preferences_changes_recommendations(client):
    u = new_user(client)
    uid = u["id"]
    base = client.get(f"/users/{uid}/recommendations").json()
    assert base["strategy"] == "popularity"

    r = client.put(f"/users/{uid}/preferences", json={"favorite_genres": ["Animation", "Children"]})
    assert r.status_code == 200 and r.json()["favorite_genres"] == ["Animation", "Children"]

    rec = client.get(f"/users/{uid}/recommendations?n=5").json()
    assert rec["strategy"] == "content_cold_start"
    assert sum("Animation" in i["genres"] or "Children" in i["genres"] for i in rec["items"]) >= 4


def test_rating_create_update_and_validation(client):
    uid = new_user(client)["id"]
    assert client.post(f"/users/{uid}/ratings", json={"movie_id": 1, "rating": 4.5}).status_code == 201
    assert client.post(f"/users/{uid}/ratings", json={"movie_id": 1, "rating": 2.0}).status_code == 200
    ratings = client.get(f"/users/{uid}/ratings").json()
    assert len(ratings) == 1 and ratings[0]["rating"] == 2.0
    assert client.post(f"/users/{uid}/ratings", json={"movie_id": 1, "rating": 3.3}).status_code == 422
    assert client.post(f"/users/{uid}/ratings", json={"movie_id": 1, "rating": 6}).status_code == 422
    assert client.post(f"/users/{uid}/ratings", json={"movie_id": 99999, "rating": 3}).status_code == 404


def test_ratings_drive_recommendations(client):
    uid = new_user(client)["id"]
    for mid, nota in [(27, 5), (28, 5), (29, 4.5), (31, 5)]:
        client.post(f"/users/{uid}/ratings", json={"movie_id": mid, "rating": nota})
    rec = client.get(f"/users/{uid}/recommendations?n=5").json()
    assert rec["strategy"] == "hybrid"
    seen = {27, 28, 29, 31}
    assert not seen & {i["movie_id"] for i in rec["items"]}
    assert sum(27 <= i["movie_id"] <= 40 for i in rec["items"]) >= 4


def test_recommendations_for_seeded_user(client):
    rec = client.get("/users/1/recommendations?n=5").json()
    assert rec["user_id"] == 1 and len(rec["items"]) == 5
    assert sum(1 <= i["movie_id"] <= 14 for i in rec["items"]) >= 3  # usuário 1 gosta de ação/ficção


def test_recommendation_query_validation(client):
    assert client.get("/users/1/recommendations?n=0").status_code == 422
    assert client.get("/users/1/recommendations?alpha=2").status_code == 422


def test_add_movie_and_search(client):
    r = client.post("/movies", json={"title": "Dune (2021)", "genres": ["Adventure", "Sci-Fi"]})
    assert r.status_code == 201
    mid = r.json()["id"]
    assert client.get(f"/movies/{mid}").json()["title"] == "Dune (2021)"
    found = client.get("/movies?search=dune").json()
    assert any(m["id"] == mid for m in found)


def test_new_movie_is_recommendable_after_retrain(client):
    mid = client.post("/movies", json={"title": "Space Saga (2020)", "genres": ["Action", "Sci-Fi"]}).json()["id"]
    assert client.post("/model/retrain").status_code == 200
    rec = client.get(f"/movies/{mid}/similar?n=5")
    assert rec.status_code == 200 and len(rec.json()) == 5
    assert client.post("/movies", json={"title": "", "genres": []}).status_code == 422
    assert client.post("/movies", json={"title": "X", "genres": ["A|B"]}).status_code == 422


def test_popular_and_similar(client):
    pop = client.get("/movies/popular?n=3").json()
    assert len(pop) == 3 and pop[0]["score"] >= pop[1]["score"]
    sim = client.get("/movies/5/similar?n=3").json()
    assert len(sim) == 3 and all(s["movie_id"] != 5 for s in sim)
    assert client.get("/movies/99999/similar").status_code == 404
