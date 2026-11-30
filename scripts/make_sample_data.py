"""Gera um mini-dataset sintético no formato MovieLens (data/sample/) para testes e fallback.

3 'gostos' (ação/ficção, romance/drama, comédia/animação) x 20 usuários cada.
Uso:  python -m scripts.make_sample_data
"""
import csv
import random
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data" / "sample"

MOVIES = [
    # grupo A: ação / ficção científica (1-14)
    (1, "Matrix, The (1999)", "Action|Sci-Fi|Thriller"),
    (2, "Terminator 2: Judgment Day (1991)", "Action|Sci-Fi"),
    (3, "Alien (1979)", "Horror|Sci-Fi"),
    (4, "Blade Runner (1982)", "Action|Sci-Fi|Thriller"),
    (5, "Star Wars: Episode IV - A New Hope (1977)", "Action|Adventure|Sci-Fi"),
    (6, "Jurassic Park (1993)", "Action|Adventure|Sci-Fi|Thriller"),
    (7, "Die Hard (1988)", "Action|Crime|Thriller"),
    (8, "Independence Day (a.k.a. ID4) (1996)", "Action|Adventure|Sci-Fi|Thriller"),
    (9, "Mad Max: Fury Road (2015)", "Action|Adventure|Sci-Fi|Thriller"),
    (10, "Inception (2010)", "Action|Crime|Drama|Mystery|Sci-Fi|Thriller"),
    (11, "Gladiator (2000)", "Action|Adventure|Drama"),
    (12, "Raiders of the Lost Ark (1981)", "Action|Adventure"),
    (13, "Interstellar (2014)", "Sci-Fi"),
    (14, "Edge of Tomorrow (2014)", "Action|Sci-Fi"),
    # grupo B: romance / drama (15-26)
    (15, "Titanic (1997)", "Drama|Romance"),
    (16, "Notebook, The (2004)", "Drama|Romance"),
    (17, "Casablanca (1942)", "Drama|Romance"),
    (18, "Pride & Prejudice (2005)", "Drama|Romance"),
    (19, "Forrest Gump (1994)", "Comedy|Drama|Romance|War"),
    (20, "Pretty Woman (1990)", "Comedy|Romance"),
    (21, "Sense and Sensibility (1995)", "Drama|Romance"),
    (22, "Eternal Sunshine of the Spotless Mind (2004)", "Drama|Romance|Sci-Fi"),
    (23, "La La Land (2016)", "Comedy|Drama|Musical|Romance"),
    (24, "Shawshank Redemption, The (1994)", "Crime|Drama"),
    (25, "Schindler's List (1993)", "Drama|War"),
    (26, "Green Mile, The (1999)", "Crime|Drama"),
    # grupo C: comédia / animação / família (27-40)
    (27, "Toy Story (1995)", "Adventure|Animation|Children|Comedy|Fantasy"),
    (28, "Shrek (2001)", "Adventure|Animation|Children|Comedy|Fantasy|Romance"),
    (29, "Finding Nemo (2003)", "Adventure|Animation|Children|Comedy"),
    (30, "Lion King, The (1994)", "Adventure|Animation|Children|Drama|Musical"),
    (31, "Aladdin (1992)", "Adventure|Animation|Children|Comedy|Musical"),
    (32, "Monsters, Inc. (2001)", "Adventure|Animation|Children|Comedy|Fantasy"),
    (33, "Incredibles, The (2004)", "Action|Adventure|Animation|Children|Comedy"),
    (34, "Home Alone (1990)", "Children|Comedy"),
    (35, "Mrs. Doubtfire (1993)", "Comedy|Drama"),
    (36, "Ace Ventura: Pet Detective (1994)", "Comedy"),
    (37, "Big Lebowski, The (1998)", "Comedy|Crime"),
    (38, "Princess Bride, The (1987)", "Action|Adventure|Comedy|Fantasy|Romance"),
    (39, "Harry Potter and the Sorcerer's Stone (2001)", "Adventure|Children|Fantasy"),
    (40, "Wizard of Oz, The (1939)", "Adventure|Children|Fantasy|Musical"),
]
GROUPS = [range(1, 15), range(15, 27), range(27, 41)]


def main() -> None:
    rng = random.Random(42)
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "movies.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["movieId", "title", "genres"])
        w.writerows(MOVIES)

    with open(OUT / "ratings.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["userId", "movieId", "rating", "timestamp"])
        for uid in range(1, 61):
            g = (uid - 1) // 20
            inside = rng.sample(list(GROUPS[g]), 10)
            outside_pool = [m for k, grp in enumerate(GROUPS) if k != g for m in grp]
            outside = rng.sample(outside_pool, 4)
            for m in inside:
                w.writerow([uid, m, rng.choice([4.0, 4.5, 5.0]), 1_000_000_000 + uid])
            for m in outside:
                w.writerow([uid, m, rng.choice([1.5, 2.0, 2.5, 3.0]), 1_000_000_000 + uid])


if __name__ == "__main__":
    main()
