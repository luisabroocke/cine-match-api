"""Baixa o MovieLens "ml-latest-small" (100k avaliações) para data/ml-latest-small/.

Uso:  python -m scripts.download_data
"""
import io
import urllib.request
import zipfile
from pathlib import Path

URL = "https://files.grouplens.org/datasets/movielens/ml-latest-small.zip"
DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def main() -> None:
    target = DATA_DIR / "ml-latest-small"
    if (target / "movies.csv").exists():
        print(f"Dataset já existe em {target}")
        return
    print(f"Baixando {URL} ...")
    with urllib.request.urlopen(URL, timeout=60) as resp:
        data = resp.read()
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        zf.extractall(DATA_DIR)
    print(f"Pronto: {target}")


if __name__ == "__main__":
    main()
