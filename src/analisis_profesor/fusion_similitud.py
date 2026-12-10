"""Fusión de similitudes (TF-IDF, MinHash, fórmulas) con control de falsos descubrimientos (FDR).

Buscar parecidos entre decenas de preguntas y cientos de ítems es hacer miles de comparaciones:
con un umbral fijo siempre aparecen "casi copias" por azar. Aquí cada comparación es una
hipótesis y se controla la tasa de falsos descubrimientos (FDR):

1. **Hipótesis.** Cada par (pregunta de examen, ítem de referencia) es una hipótesis nula
   "estos dos textos se parecen tanto como dos ítems cualquiera del material".
2. **P-valores por método.**
   - Coseno TF-IDF y fórmulas: nula empírica con los pares de ítems de material (tareas,
     clases, notas); el p-valor de un par con puntaje `s` es `(1 + #{nula ≥ s}) / (1 + n_nula)`
     (Phipson & Smyth 2010, *Permutation p-values should never be zero*). Nunca baja de
     `1 / (1 + n_nula)`, así que solo resuelve lo que la nula permite resolver.
   - MinHash: la firma tiene `m` componentes y el número de coincidencias es Binomial(m, J)
     (Broder 1997). H0: `J ≤ J0`, con `J0` = p95 de los Jaccard estimados entre pares de material
     (la misma línea base p95 de `similitud`), con piso `1/m`. `p = P(Bin(m, J0) ≥ x)`. Incluye
     el error de muestreo del estimador y por eso distingue una copia literal aun con poca nula.
   Es una definición operativa: "significativo" = por encima de la línea base p95 del material,
   no "copia probada". La nula incluye reciclaje real entre tareas, así que es conservadora.
3. **Fusión de métodos.** `p = min(1, k · min_i p_i)` sobre los `k` métodos disponibles
   (Bonferroni: válido con cualquier dependencia entre métodos).
4. **BH.** Benjamini & Hochberg (1995), *J. R. Stat. Soc. B* 57(1):289-300: se ajustan los
   p-valores de todas las hipótesis y se declaran significativos los de `q ≤ alfa`.
   BH controla el FDR con independencia o dependencia positiva (PRDS); pares que comparten
   una misma pregunta no son independientes, así que `alfa` es nominal.

Es un puntaje descriptivo con control de errores, no una prueba de plagio. Se escribe en un
archivo aparte (`04_similitud_fusion.json`); `04_similitud.json` no cambia.
"""
from __future__ import annotations

import bisect
import json
import math
from collections.abc import Sequence
from pathlib import Path

from analisis_profesor.esquemas import Item, leer_jsonl
from analisis_profesor.formulas import _Huella, comparar_huellas, sympy_disponible
from analisis_profesor.minhash import (
    K_SHINGLE,
    N_PERMUTACIONES,
    MinHash,
    error_estandar,
    jaccard_estimado,
)
from analisis_profesor.procedencia import construir_procedencia
from analisis_profesor.similitud import _percentil_lineal, matriz, preparar_para_tfidf

ALFA_DEFECTO = 0.05
METODOS = ("tfidf", "minhash", "formulas")


def benjamini_hochberg(pvalores: Sequence[float]) -> list[float]:
    """P-valores ajustados por Benjamini-Hochberg (q-valores), en el orden de entrada.

    `q_(i) = min_{j ≥ i} min(1, m · p_(j) / j)` sobre los p ordenados. Equivale a
    `scipy.stats.false_discovery_control(p, method="bh")`.
    """
    m = len(pvalores)
    if m == 0:
        return []
    orden = sorted(range(m), key=lambda i: pvalores[i])
    ajustados = [0.0] * m
    previo = 1.0
    for rango in range(m, 0, -1):
        i = orden[rango - 1]
        previo = min(previo, pvalores[i] * m / rango)
        ajustados[i] = min(previo, 1.0)
    return ajustados


def pvalor_binomial_cola(x: int, m: int, j0: float) -> float:
    """`P(Bin(m, j0) ≥ x)`: cola superior exacta (suma de `comb(m, i) j0^i (1-j0)^(m-i)`)."""
    if x <= 0:
        return 1.0
    if x > m:
        return 0.0
    return min(
        1.0,
        sum(math.comb(m, i) * j0**i * (1.0 - j0) ** (m - i) for i in range(x, m + 1)),
    )


def pvalor_empirico(valor: float, nula_ordenada: Sequence[float]) -> float:
    """`(1 + #{nula ≥ valor}) / (1 + n)` sobre una nula ya ordenada de menor a mayor."""
    n = len(nula_ordenada)
    mayores = n - bisect.bisect_left(nula_ordenada, valor)
    return (1 + mayores) / (1 + n)


def calcular_fusion(
    materia: str,
    raiz_trabajo: Path | None = None,
    *,
    alfa: float = ALFA_DEFECTO,
    semilla: int = 2026,
    n_permutaciones: int = N_PERMUTACIONES,
    usar_sympy: bool | None = None,
) -> dict:
    """`03_items.jsonl` -> `04_similitud_fusion.json` (ver el módulo)."""
    base_dir = (raiz_trabajo or Path("trabajo")) / materia
    items = [it for it in leer_jsonl(base_dir / "03_items.jsonl", Item) if not it.padre_id]
    idx = {it.id: k for k, it in enumerate(items)}
    material = [it for it in items if it.tipo_doc in ("tarea", "clase", "notas")]
    examenes = sorted(
        (it for it in items if it.tipo_doc == "examen"),
        key=lambda it: (it.fecha or "9999-99-99", it.documento_id, it.id),
    )

    sim_tfidf = matriz([preparar_para_tfidf(it.texto) for it in items])
    mh = MinHash(n_permutaciones, semilla)
    firmas = [mh.firma_texto(it.texto) for it in items]
    activo = sympy_disponible() if usar_sympy is None else (usar_sympy and sympy_disponible())
    huellas = [_Huella(it.texto, activo) for it in items]

    def puntajes(a: Item, b: Item) -> dict[str, float | None]:
        i, j = idx[a.id], idx[b.id]
        fa, fb = firmas[i], firmas[j]
        r_f = comparar_huellas(huellas[i], huellas[j], activo)
        return {
            "tfidf": sim_tfidf[i][j] if items[i].texto.strip() and items[j].texto.strip() else None,
            "minhash": jaccard_estimado(fa, fb) if fa and fb else None,
            "formulas": r_f["similitud"] if r_f else None,
        }

    nulas: dict[str, list[float]] = {m: [] for m in METODOS}
    for a_idx, a in enumerate(material):
        for b in material[a_idx + 1 :]:
            for metodo, valor in puntajes(a, b).items():
                if valor is not None:
                    nulas[metodo].append(valor)
    for v in nulas.values():
        v.sort()

    j0 = max(_percentil_lineal(nulas["minhash"], 95.0), 1.0 / n_permutaciones)
    hipotesis: list[dict] = []
    previos: list[Item] = []
    por_doc: dict[str, list[Item]] = {}
    for q in examenes:
        por_doc.setdefault(q.documento_id, []).append(q)
    for doc_id in dict.fromkeys(q.documento_id for q in examenes):
        for q in por_doc[doc_id]:
            for ref in material + previos:
                sc = puntajes(q, ref)
                ps = {
                    m: pvalor_empirico(v, nulas[m])
                    for m, v in sc.items()
                    if v is not None and nulas[m] and m != "minhash"
                }
                if sc["minhash"] is not None and nulas["minhash"]:
                    aciertos = round(sc["minhash"] * n_permutaciones)
                    ps["minhash"] = pvalor_binomial_cola(aciertos, n_permutaciones, j0)
                if not ps:
                    continue
                hipotesis.append(
                    {
                        "pregunta": q.id,
                        "referencia": ref.id,
                        "puntajes": sc,
                        "p_por_metodo": ps,
                        "p_fusionado": min(1.0, len(ps) * min(ps.values())),
                    }
                )
        previos.extend(por_doc[doc_id])

    qvals = benjamini_hochberg([h["p_fusionado"] for h in hipotesis])
    for h, qv in zip(hipotesis, qvals, strict=True):
        h["q_bh"] = qv
        h["significativo"] = qv <= alfa

    preguntas: dict[str, dict] = {}
    for q in examenes:
        propias = [h for h in hipotesis if h["pregunta"] == q.id]
        if not propias:
            continue
        propias.sort(key=lambda h: (h["p_fusionado"], h["referencia"]))
        preguntas[q.id] = {
            "n_comparaciones": len(propias),
            "significativos": [_salida(h, n_permutaciones) for h in propias if h["significativo"]],
            "mejor_candidato": _salida(propias[0], n_permutaciones),
        }

    resultado = {
        "alfa_fdr": alfa,
        "control": "BH sobre p-valores empíricos fusionados (Bonferroni entre métodos)",
        "minhash": {"permutaciones": n_permutaciones, "k_shingle": K_SHINGLE, "semilla": semilla},
        "formulas": "sympy_arbol" if activo else "jaccard_latex",
        "n_hipotesis": len(hipotesis),
        "n_significativos": sum(1 for h in hipotesis if h["significativo"]),
        "n_nula": {m: len(v) for m, v in nulas.items()},
        "minhash_j0_p95_material": round(j0, 4),
        "preguntas_examen": preguntas,
        "procedencia": construir_procedencia(base_dir, ("03_items.jsonl",)),
    }
    if not hipotesis:
        resultado["aviso"] = "sin pares (pregunta de examen, referencia) que comparar"
    (base_dir / "04_similitud_fusion.json").write_text(
        json.dumps(resultado, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return resultado


def _salida(h: dict, m: int) -> dict:
    sc = h["puntajes"]
    mh = sc["minhash"]
    return {
        "id": h["referencia"],
        "tfidf": None if sc["tfidf"] is None else round(sc["tfidf"], 3),
        "minhash": (
            None
            if mh is None
            else {"jaccard": round(mh, 3), "error_estandar": round(error_estandar(mh, m), 3)}
        ),
        "formulas": None if sc["formulas"] is None else round(sc["formulas"], 3),
        "p_fusionado": round(h["p_fusionado"], 6),
        "q_bh": round(h["q_bh"], 6),
    }
