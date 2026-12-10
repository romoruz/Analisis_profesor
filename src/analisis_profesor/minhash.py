"""MinHash en Python puro para detectar copias literales entre textos.

Cada texto se parte en shingles de `k` palabras (por defecto 3) y su firma son las `m`
permutaciones hash `h_i(x) = (a_i·x + b_i) mod p` con `p = 2^61 − 1` (primo de Mersenne);
la firma guarda el mínimo de cada `h_i` sobre los shingles. La fracción de componentes
iguales entre dos firmas estima el Jaccard de los conjuntos de shingles: Broder (1997),
*On the resemblance and containment of documents*; hashing universal de Carter & Wegman
(1979). El estimador es una proporción binomial: su error estándar es
`sqrt(J (1 − J) / m)`, que con m = 128 no pasa de 0.044.

Todo es determinista: el hash de un shingle es BLAKE2b (no el `hash` de Python, que varía
entre procesos) y las `a_i, b_i` salen de `random.Random(semilla)`.
"""
from __future__ import annotations

import hashlib
import math
import random
import re
from collections.abc import Iterable, Sequence

from analisis_profesor.similitud import preparar_para_tfidf

PRIMO = (1 << 61) - 1
N_PERMUTACIONES = 128
K_SHINGLE = 3


def shingles(texto: str, k: int = K_SHINGLE) -> set[str]:
    """Conjunto de shingles de `k` palabras del texto normalizado (`k` menor si es corto)."""
    palabras = re.findall(r"[a-z0-9]+", preparar_para_tfidf(texto))
    if not palabras:
        return set()
    k_eff = min(k, len(palabras))
    return {" ".join(palabras[i : i + k_eff]) for i in range(len(palabras) - k_eff + 1)}


def _hash64(shingle: str) -> int:
    digest = hashlib.blake2b(shingle.encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, "big") % PRIMO


class MinHash:
    """Generador de firmas MinHash con `m` permutaciones y semilla fija."""

    def __init__(self, m: int = N_PERMUTACIONES, semilla: int = 2026):
        if m < 1:
            raise ValueError("m debe ser >= 1")
        rng = random.Random(semilla)
        self.m = m
        self.semilla = semilla
        self._a = [rng.randrange(1, PRIMO) for _ in range(m)]
        self._b = [rng.randrange(0, PRIMO) for _ in range(m)]

    def firma(self, conjunto: Iterable[str]) -> tuple[int, ...] | None:
        """Firma del conjunto de shingles; `None` si está vacío (no hay nada que comparar)."""
        hashes = {_hash64(s) for s in conjunto}
        if not hashes:
            return None
        pares = list(zip(self._a, self._b, strict=True))
        return tuple(min((a * x + b) % PRIMO for x in hashes) for a, b in pares)

    def firma_texto(self, texto: str, k: int = K_SHINGLE) -> tuple[int, ...] | None:
        return self.firma(shingles(texto, k))


def jaccard_estimado(f1: Sequence[int], f2: Sequence[int]) -> float:
    """Fracción de componentes iguales entre dos firmas = estimador del Jaccard."""
    if len(f1) != len(f2):
        raise ValueError("las firmas deben tener el mismo número de permutaciones")
    return sum(1 for x, y in zip(f1, f2, strict=True) if x == y) / len(f1)


def error_estandar(jaccard: float, m: int = N_PERMUTACIONES) -> float:
    """Error estándar binomial del estimador: sqrt(J (1 − J) / m)."""
    j = min(max(jaccard, 0.0), 1.0)
    return math.sqrt(j * (1.0 - j) / m)


def jaccard_exacto(a: set[str], b: set[str]) -> float:
    """Jaccard exacto |A ∩ B| / |A ∪ B| (0 si ambos están vacíos)."""
    union = len(a | b)
    return len(a & b) / union if union else 0.0
