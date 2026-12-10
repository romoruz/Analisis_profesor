"""Paso 5.1 (asistido): agrupación de ítems por unidad del temario (TF-IDF + Ward en Python puro).

Fórmulas de referencia:
- TF-IDF con frecuencia sublineal ``1 + log(tf)``, IDF suavizado ``log((1+N)/(1+df)) + 1``
  y normalización L2: Manning, Raghavan & Schütze (2008), *Introduction to Information
  Retrieval*, §6.2–§6.4.
- Agrupamiento aglomerativo de mínima varianza (Ward) mediante recurrencia de
  Lance-Williams sobre distancias euclidianas cuadradas ``d²(u, v) = 2(1 - cos(u, v))``:
  Ward (1963), *J. Am. Stat. Assoc.* 58(301):236-244; Lance & Williams (1967),
  *Computer Journal* 9(4):373-380.
- Coeficiente de silueta sobre distancia coseno: Rousseeuw (1987),
  *J. Comput. Appl. Math.* 20:53-65.
"""
from __future__ import annotations

import json
import math
import random
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path

from analisis_profesor.config import leer_config_materia
from analisis_profesor.esquemas import Item, leer_jsonl
from analisis_profesor.procedencia import construir_procedencia
from analisis_profesor.similitud import preparar_para_tfidf

_STOPWORDS = frozenset(
    {
        "a", "al", "algo", "algunas", "algunos", "ante", "antes", "asi", "aun", "aunque", "bajo",
        "bien", "cada", "casi", "como", "con", "contra", "cual", "cuales", "cuando", "de", "del",
        "desde", "donde", "dos", "el", "ella", "ellas", "ellos", "en", "entre", "era", "eran",
        "es", "esa", "esas", "ese", "eso", "esos", "esta", "estaba", "estaban", "estado", "estan",
        "estar", "estas", "este", "esto", "estos", "fue", "fueron", "ha", "han", "hasta", "hay",
        "la", "las", "le", "les", "lo", "los", "mas", "me", "mi", "mis", "misma", "mismo", "muy",
        "ni", "no", "nos", "nosotros", "o", "os", "para", "pero", "poco", "por", "porque", "pues",
        "que", "quien", "quienes", "se", "sea", "sean", "segun", "ser", "si", "sido", "siempre",
        "sin", "sobre", "solo", "somos", "son", "su", "sus", "tambien", "tan", "tanto", "te",
        "tener", "tiene", "tienen", "toda", "todas", "todo", "todos", "tu", "tus", "un", "una",
        "unas", "uno", "unos", "usted", "ustedes", "y", "ya",
        "the", "of", "and", "to", "in", "is", "that", "for", "it", "as", "was", "with", "be", "by",
        "on", "not", "he", "i", "this", "are", "or", "his", "from", "at", "which", "but", "have",
        "an", "had", "they", "you", "were", "their", "one", "all", "we", "can", "her", "has",
        "there", "been", "if", "more", "when", "will", "would", "who", "so",
    }
)


def _tokenizar_palabras(texto: str) -> Counter[str]:
    limpio = preparar_para_tfidf(texto)
    pals = [w for w in re.findall(r"[a-z0-9]+", limpio) if w not in _STOPWORDS and len(w) > 1]
    bigs = [f"{pals[i]} {pals[i + 1]}" for i in range(len(pals) - 1)]
    return Counter(pals + bigs)


def _vectores_tfidf_puro(
    docs: Sequence[str],
    *,
    min_df: int = 2,
    max_df_frac: float = 0.8,
) -> tuple[list[dict[str, float]], set[str]]:
    """Calcula vectores TF-IDF normalizados L2 (Manning et al., 2008, §6.2–§6.4)."""
    n = len(docs)
    if n == 0:
        return [], set()
    conteos = [_tokenizar_palabras(d) for d in docs]
    df = Counter(tok for c in conteos for tok in c)
    min_eff = min_df if n >= min_df else 1
    max_eff = max(min_eff, int(math.floor(max_df_frac * n)))
    vocab = {tok for tok, v in df.items() if min_eff <= v <= max_eff}
    if not vocab:
        vocab = set(df)
    idf = {tok: math.log((1 + n) / (1 + df[tok])) + 1.0 for tok in vocab}
    vecs: list[dict[str, float]] = []
    for c in conteos:
        w = {tok: (1.0 + math.log(cnt)) * idf[tok] for tok, cnt in c.items() if tok in vocab}
        norma = math.sqrt(sum(val * val for val in w.values())) or 1.0
        vecs.append({tok: val / norma for tok, val in w.items()})
    return vecs, vocab


def _coseno(vi: dict[str, float], vj: dict[str, float]) -> float:
    a, b = (vj, vi) if len(vi) > len(vj) else (vi, vj)
    return sum(val * b[tok] for tok, val in a.items() if tok in b)


def _ordenar_particion(
    clusters: Mapping[int, list[int]], activos: Sequence[int]
) -> list[list[int]]:
    grupos = [clusters[c] for c in activos]
    grupos.sort(key=lambda m: (-len(m), m[0]))
    return grupos


def _particiones_ward_puro(
    vecs: Sequence[dict[str, float]],
    ks: Sequence[int],
    *,
    semilla: int = 2026,
) -> dict[int, list[list[int]]]:
    """Particiones Ward en una sola pasada aglomerativa (Ward 1963; Lance & Williams 1967)."""
    n = len(vecs)
    if n == 0 or not ks:
        return {}
    ks_eff = sorted({max(1, min(int(k), n)) for k in ks})
    ks_set = set(ks_eff)
    k_min = ks_eff[0]

    particiones: dict[int, list[list[int]]] = {}
    if n in ks_set:
        particiones[n] = [[i] for i in range(n)]
    if k_min == n:
        return particiones

    rng = random.Random(semilla)
    # Distancia euclidiana cuadrada sobre vectores unitarios: ||u - v||^2 = 2 * (1 - cos(u, v))
    # Si un vector es nulo (sin tokens en vocabulario), su norma^2 es 0.
    norm2 = [sum(val * val for val in v.values()) for v in vecs]
    dist: dict[tuple[int, int], float] = {}
    for i in range(n):
        for j in range(i + 1, n):
            d2 = norm2[i] + norm2[j] - 2.0 * _coseno(vecs[i], vecs[j])
            dist[(i, j)] = max(0.0, d2)

    clusters: dict[int, list[int]] = {i: [i] for i in range(n)}
    activos = list(range(n))
    siguiente = n
    tol = 1e-12

    while len(activos) > k_min:
        mejor_d = float("inf")
        empates: list[tuple[int, int]] = []
        for ia in range(len(activos)):
            a = activos[ia]
            for ib in range(ia + 1, len(activos)):
                b = activos[ib]
                clave = (a, b) if a < b else (b, a)
                d = dist[clave]
                if d < mejor_d - tol:
                    mejor_d = d
                    empates = [(a, b)]
                elif abs(d - mejor_d) <= tol:
                    empates.append((a, b))
        a, b = empates[0] if len(empates) == 1 else rng.choice(empates)
        na, nb = len(clusters[a]), len(clusters[b])
        dab = dist[(a, b) if a < b else (b, a)]
        clusters[siguiente] = sorted(clusters[a] + clusters[b])
        activos.remove(a)
        activos.remove(b)
        for c in activos:
            nc = len(clusters[c])
            dac = dist[(a, c) if a < c else (c, a)]
            dbc = dist[(b, c) if b < c else (c, b)]
            num = (na + nc) * dac + (nb + nc) * dbc - nc * dab
            dist[(c, siguiente)] = num / (na + nb + nc)
        activos.append(siguiente)
        siguiente += 1
        if len(activos) in ks_set:
            particiones[len(activos)] = _ordenar_particion(clusters, activos)

    return particiones


def _agrupamiento_ward_puro(
    vecs: Sequence[dict[str, float]],
    k: int,
    *,
    semilla: int = 2026,
) -> list[list[int]]:
    """Agrupamiento aglomerativo Ward con recurrencia Lance-Williams (Ward 1963; L-W 1967)."""
    n = len(vecs)
    if n == 0:
        return []
    k_eff = max(1, min(k, n))
    return _particiones_ward_puro(vecs, [k_eff], semilla=semilla)[k_eff]


def _matriz_distancia_coseno(vecs: Sequence[dict[str, float]]) -> list[list[float]]:
    """Matriz simétrica de distancia coseno 1 - cos(u, v) sobre vectores unitarios."""
    n = len(vecs)
    dmat = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            d = max(0.0, 1.0 - _coseno(vecs[i], vecs[j]))
            dmat[i][j] = dmat[j][i] = d
    return dmat


def _silueta_media(
    vecs: Sequence[dict[str, float]],
    grupos: Sequence[Sequence[int]],
    *,
    dmat: Sequence[Sequence[float]] | None = None,
) -> tuple[float, list[float]]:
    """Coeficiente de silueta sobre distancia coseno (Rousseeuw, 1987)."""
    n = len(vecs)
    if n < 2 or len(grupos) < 2 or len(grupos) >= n:
        return 0.0, [0.0] * len(grupos)

    dist_mat = dmat if dmat is not None else _matriz_distancia_coseno(vecs)
    sil_por_item = [0.0] * n
    sil_por_grupo: list[float] = []
    for g_idx, miembros in enumerate(grupos):
        if len(miembros) == 1:
            sil_por_grupo.append(0.0)
            continue
        vals_g: list[float] = []
        for i in miembros:
            a_i = sum(dist_mat[i][j] for j in miembros if j != i) / (len(miembros) - 1)
            b_i = min(
                sum(dist_mat[i][j] for j in otros) / len(otros)
                for o_idx, otros in enumerate(grupos)
                if o_idx != g_idx
            )
            denom = max(a_i, b_i)
            s_i = (b_i - a_i) / denom if denom > 0.0 else 0.0
            sil_por_item[i] = s_i
            vals_g.append(s_i)
        sil_por_grupo.append(sum(vals_g) / len(vals_g))
    return sum(sil_por_item) / n, sil_por_grupo


def _seleccionar_k_silueta(
    vecs: Sequence[dict[str, float]],
    *,
    semilla: int = 2026,
    k_min: int = 2,
    k_max: int = 14,
) -> tuple[int, list[list[int]], dict[str, float]]:
    """Elige K en [k_min, min(k_max, n - 1)] que maximiza la silueta media (Rousseeuw, 1987)."""
    n = len(vecs)
    if n == 0:
        return 0, [], {}
    if n < 3:
        return n, [[i] for i in range(n)], {str(n): 0.0}

    tope = max(k_min, min(k_max, n - 1))
    candidatos = list(range(k_min, tope + 1))
    particiones = _particiones_ward_puro(vecs, candidatos, semilla=semilla)
    dmat = _matriz_distancia_coseno(vecs)

    sil_por_k: dict[str, float] = {}
    mejor_k = candidatos[0]
    mejor_sil = -2.0
    for kc in candidatos:
        sil_k, _ = _silueta_media(vecs, particiones[kc], dmat=dmat)
        sil_por_k[str(kc)] = round(sil_k, 4)
        if sil_k > mejor_sil + 1e-12:
            mejor_sil = sil_k
            mejor_k = kc
    return mejor_k, particiones[mejor_k], sil_por_k


def _unidades_desde_config(base_dir: Path) -> tuple[list[str], str | None]:
    """Lee nombres de `[unidades]` desde `materia.toml` o `materia.json` si están definidos."""
    for nombre in ("materia.toml", "materia.json"):
        ruta = base_dir / nombre
        if ruta.is_file():
            unidades = leer_config_materia(ruta).get("unidades") or {}
            if unidades:
                return list(unidades), nombre
            return [], None
    return [], None


def _terminos_caracteristicos(
    vecs: Sequence[dict[str, float]],
    miembros: Sequence[int],
    n_terminos: int = 8,
) -> list[str]:
    acum: Counter[str] = Counter()
    for i in miembros:
        for tok, val in vecs[i].items():
            acum[tok] += val
    orden = sorted(acum.items(), key=lambda kv: (-kv[1], kv[0]))
    return [tok for tok, _ in orden[:n_terminos]]


def evaluar_pureza(
    grupos: Sequence[Mapping[str, object]],
    etiquetas_por_id: Mapping[str, str],
    *,
    umbral: float = 0.6,
) -> dict:
    """Evalúa la pureza de los grupos sugeridos frente a arquetipos de referencia."""
    detalle: list[dict] = []
    recuperados: set[str] = set()
    correctos = 0
    evaluados = 0
    for g in grupos:
        ids_g = g.get("ids", [])
        arqs = [
            etiquetas_por_id[iid]
            for iid in ids_g
            if iid in etiquetas_por_id and etiquetas_por_id[iid] not in ("", "-")
        ]
        if not arqs:
            detalle.append(
                {
                    "grupo_id": g.get("grupo_id", ""),
                    "n_evaluados": 0,
                    "arquetipo_dominante": "",
                    "pureza": 0.0,
                }
            )
            continue
        conteo = Counter(arqs)
        dom, n_dom = conteo.most_common(1)[0]
        pur = n_dom / len(arqs)
        evaluados += len(arqs)
        correctos += n_dom
        if pur >= umbral:
            recuperados.add(dom)
        detalle.append(
            {
                "grupo_id": g.get("grupo_id", ""),
                "n_evaluados": len(arqs),
                "arquetipo_dominante": dom,
                "pureza": round(pur, 4),
            }
        )
    return {
        "n_evaluados": evaluados,
        "umbral_pureza": umbral,
        "pureza_ponderada": round(correctos / evaluados, 4) if evaluados else 0.0,
        "arquetipos_recuperados": sorted(recuperados),
        "n_arquetipos_recuperados": len(recuperados),
        "por_grupo": detalle,
    }


def sugerir_arquetipos(
    materia: str,
    *,
    k: int | None = None,
    semilla: int = 2026,
    n_terminos: int = 8,
    raiz_trabajo: Path | None = None,
) -> dict:
    """Agrupa ítems en unidades sugeridas del temario en `05_arquetipos_sugeridos.json`.

    Si `k` no se pasa, usa el número de `[unidades]` en `materia.toml`/`materia.json` cuando
    existen, o el `K` (2..14) de mejor coeficiente de silueta media sobre distancia coseno.
    """
    base_dir = (raiz_trabajo or Path("trabajo")) / materia
    items = list(leer_jsonl(base_dir / "03_items.jsonl", Item))
    etiquetables = [
        it for it in items if not it.padre_id and it.tipo_doc in ("examen", "tarea")
    ]
    n = len(etiquetables)
    docs = [it.texto for it in etiquetables]
    vecs, _ = _vectores_tfidf_puro(docs)

    deps_proc = ["03_items.jsonl"]
    unidades_cfg: list[str] = []
    silueta_por_k: dict[str, float] = {}

    if n == 0:
        k_origen = "vacio"
        grupos_idx: list[list[int]] = []
    elif k is not None:
        k_eff = max(1, min(k, n))
        k_origen = "explicito"
        grupos_idx = _agrupamiento_ward_puro(vecs, k_eff, semilla=semilla)
    else:
        unidades_cfg, cfg_nombre = _unidades_desde_config(base_dir)
        if unidades_cfg and cfg_nombre:
            k_eff = max(1, min(len(unidades_cfg), n))
            k_origen = "unidades"
            deps_proc.append(cfg_nombre)
            grupos_idx = _agrupamiento_ward_puro(vecs, k_eff, semilla=semilla)
        else:
            _, grupos_idx, silueta_por_k = _seleccionar_k_silueta(vecs, semilla=semilla)
            k_origen = "silueta"

    sil_global, sil_grupos = _silueta_media(vecs, grupos_idx)

    grupos_out: list[dict] = []
    for g_num, (miembros, sil_g) in enumerate(zip(grupos_idx, sil_grupos, strict=True), start=1):
        ids_g = [etiquetables[i].id for i in miembros]
        n_ex = sum(1 for i in miembros if etiquetables[i].tipo_doc == "examen")
        n_ta = len(miembros) - n_ex
        grupos_out.append(
            {
                "grupo_id": f"G{g_num:02d}",
                "n": len(miembros),
                "n_examen": n_ex,
                "n_tarea": n_ta,
                "silueta_media": round(sil_g, 4),
                "terminos": _terminos_caracteristicos(vecs, miembros, n_terminos=n_terminos),
                "ids": ids_g,
            }
        )

    rango_sil = [round(min(sil_grupos), 4), round(max(sil_grupos), 4)] if sil_grupos else [0.0, 0.0]
    resultado: dict = {
        "materia": materia,
        "metodo": "tfidf_ward_puro",
        "nivel": "unidad",
        "k": len(grupos_out),
        "k_origen": k_origen,
        "n_items": n,
        "semilla": semilla,
        "exploratorio": n < 10,
        "silueta": {
            "media": round(sil_global, 4),
            "rango": rango_sil,
            "n": n,
        },
        "grupos": grupos_out,
        "procedencia": construir_procedencia(base_dir, tuple(deps_proc)),
    }
    if unidades_cfg:
        resultado["unidades_temario"] = unidades_cfg
    if silueta_por_k:
        resultado["silueta_por_k"] = silueta_por_k
    (base_dir / "05_arquetipos_sugeridos.json").write_text(
        json.dumps(resultado, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return resultado
