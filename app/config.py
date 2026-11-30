"""Configurações lidas de variáveis de ambiente (com padrões sensatos)."""
import os
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    database_url: str
    data_dir: Path
    alpha: float              # peso do filtro colaborativo no modelo híbrido
    popularity_weight: float  # peso do prior de popularidade
    shrink: float             # encolhimento (evita itens com poucos vizinhos dominarem)

    @classmethod
    def from_env(cls) -> "Settings":
        default_db = f"sqlite:///{BASE_DIR / 'storage' / 'recsys.db'}"
        return cls(
            database_url=os.getenv("DATABASE_URL", default_db),
            data_dir=Path(os.getenv("DATA_DIR", BASE_DIR / "data" / "ml-latest-small")),
            alpha=float(os.getenv("ALPHA", "0.7")),
            popularity_weight=float(os.getenv("POPULARITY_WEIGHT", "0.15")),
            shrink=float(os.getenv("SHRINK", "1.0")),
        )
