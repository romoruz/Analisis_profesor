"""Consenso entre múltiples corridas independientes (`trabajo1`, `trabajo2` -> `12_consenso.json`).

Implementa la tarea H.2 de `docs/ROADMAP.md` (y `docs/pruebas_chat/estmat_gemini_2026-12-01.md`):
compara preguntas esperadas por unidad, acuerdo α de Krippendorff en `fuente` (nominal) y
`nivel` (ordinal) sobre los IDs de examen comunes, y pares de reciclaje coincidentes.
Solo utiliza librería estándar a nivel módulo.
"""
from __future__ import annotations

import csv
import json
import re
import statistics
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from analisis_profesor.config import leer_config_materia
from analisis_profesor.esquemas import NIVELES_RECICLAJE, Item, leer_jsonl
from analisis_profesor.estadistica import alfa_krippendorff
from analisis_profesor.modelo import calcular_esperadas_por_unidad
from analisis_profesor.procedencia import sha256_archivo

AVISO_SESGOS_IA = (
    "Las IAs comparten sesgos (errores correlacionados), así que el acuerdo entre corridas "
    "es una cota superior de la confiabilidad y no sustituye una verificación independiente."
)
UMBRAL_NO_COMPARTIDOS_SEGMENTACION = 0.20


def _analizar_segmentacion_examen(
    nombres: Sequence[str],
    datos: Sequence[Mapping[str, Any]],
    comunes: Sequence[str],
) -> dict[str, Any]:
    """Detecta si > 20 % de los IDs de examen no se comparten y lista documentos discrepantes.

    Fuente: `docs/ROADMAP.md` §R3.4 y `docs/pruebas_chat/ronda3_estmat_2026-12-05.md`.
    """
    sets_examen = [set(d["examen_por_id"]) for d in datos]
    union_examen = set.union(*sets_examen) if any(sets_examen) else set()
    n_union = len(union_examen)
    n_comunes = len(comunes)
    n_no_compartidos = max(0, n_union - n_comunes)
    frac_no_comp = (n_no_compartidos / n_union) if n_union > 0 else 0.0

    docs_todos = sorted({eid.partition(":")[0] for eid in union_examen if eid.partition(":")[0]})
    docs_distintos: list[dict[str, Any]] = []
    for doc_id in docs_todos:
        por_corrida_ids = {
            nom_c: sorted(eid for eid in d["examen_por_id"] if eid.partition(":")[0] == doc_id)
            for nom_c, d in zip(nombres, datos, strict=True)
        }
        conjuntos = [set(lst) for lst in por_corrida_ids.values()]
        if all(c == conjuntos[0] for c in conjuntos[1:]):
            continue
        faltan_en = [nom_c for nom_c, lst in por_corrida_ids.items() if not lst]
        docs_distintos.append(
            {
                "documento": doc_id,
                "motivo": "ausente_en_corrida" if faltan_en else "ids_distintos",
                "conteo_por_corrida": {nom_c: len(lst) for nom_c, lst in por_corrida_ids.items()},
                "faltan_en": faltan_en,
            }
        )

    return {
        "n_ids_examen_union": n_union,
        "n_ids_examen_comunes": n_comunes,
        "n_ids_examen_no_compartidos": n_no_compartidos,
        "fraccion_no_compartidos": round(frac_no_comp, 4),
        "umbral_fraccion": UMBRAL_NO_COMPARTIDOS_SEGMENTACION,
        "causa_probable_bajo_alfa": frac_no_comp > UMBRAL_NO_COMPARTIDOS_SEGMENTACION,
        "documentos_con_segmentacion_distinta": docs_distintos,
    }


def _resolver_rutas_trabajos(trabajos: Sequence[str | Path]) -> list[Path]:
    if len(trabajos) < 2:
        raise ValueError(
            "`consenso` requiere al menos 2 carpetas de corrida (<trabajo1> <trabajo2>)."
        )
    resueltas: list[Path] = []
    for raw in trabajos:
        cand = Path(raw)
        if cand.is_dir():
            resueltas.append(cand.resolve())
            continue
        cand_trab = Path("trabajo") / str(raw)
        if cand_trab.is_dir():
            resueltas.append(cand_trab.resolve())
            continue
        raise FileNotFoundError(f"No existe la carpeta de corrida: {raw!r}")
    if len({r for r in resueltas}) != len(resueltas):
        raise ValueError("Las carpetas pasadas a `consenso` deben ser distintas.")
    return resueltas


def _etiquetas_corridas(rutas: Sequence[Path]) -> list[str]:
    """Asigna nombres únicos subiendo niveles de ruta solo lo necesario para desambiguar."""
    max_partes = max(len(r.parts) for r in rutas)
    for prof in range(1, max_partes + 1):
        cands = ["/".join(r.parts[-prof:]) for r in rutas]
        if len(set(cands)) == len(cands):
            return cands
    return [f"{r.name}#{i}" for i, r in enumerate(rutas, start=1)]


def _es_id_examen_crudo(item_id: str, items_por_id: Mapping[str, Item]) -> bool:
    if it := items_por_id.get(item_id):
        return it.tipo_doc == "examen" and not it.padre_id
    doc_id, _, resto = item_id.partition(":")
    if not re.fullmatch(r"Q?\d+", resto.strip(), re.I):
        return False
    return bool(
        resto.strip().upper().startswith("Q")
        or re.match(r"^(?:P[1-9]\d*|final)(?:_|$)", doc_id, re.I)
    )


def _normalizar_fuente(fuente: str) -> str:
    """Normaliza IDs de fuente tolerando mayúsculas, espacios en `:` y separadores múltiples."""
    bruta = fuente.strip()
    if bruta == "" or bruta == "-" or bruta.lower() == "ninguna":
        return "ninguna"
    partes = [p.strip() for p in re.split(r"[,;+/|]+", bruta) if p.strip()]
    tokens: list[str] = []
    for parte in partes:
        if parte == "-" or parte.lower() == "ninguna":
            continue
        limpia = re.sub(r"\s*:\s*", ":", " ".join(parte.split())).lower()
        tokens.append(limpia)
    if not tokens:
        return "ninguna"
    unicos = sorted(set(tokens))
    return " + ".join(unicos)


def _normalizar_nivel(nivel: str) -> str | None:
    limpia = " ".join(nivel.strip().lower().replace("_", " ").split())
    if limpia in ("", "-", "ninguno", "ninguna"):
        return None
    if limpia in ("adaptacion", "adaptación"):
        return "adaptación"
    if limpia == "casi copia":
        return "casi copia"
    if limpia == "nueva":
        return "nueva"
    return limpia


def _leer_examenes_csv_tolerante(
    ruta_csv: Path, items_por_id: Mapping[str, Item]
) -> dict[str, tuple[str, str | None]]:
    """Lee pasada 1 de `05_etiquetas.csv` sin fallar ante variantes de `nivel`, `bloom` o rasgos."""
    salida: dict[str, tuple[str, str | None]] = {}
    with open(ruta_csv, encoding="utf-8", newline="") as f:
        lector = csv.DictReader(f)
        campos = list(lector.fieldnames or [])
        if "item_id" not in campos:
            raise ValueError(f"{ruta_csv.name}: falta la columna obligatoria `item_id`")
        for idx, fila in enumerate(lector, start=2):
            item_id = (fila.get("item_id") or "").strip()
            if not item_id:
                raise ValueError(f"{ruta_csv.name}:{idx}: `item_id` vacío")
            pasada_raw = (fila.get("pasada") or "").strip()
            pasada = int(pasada_raw) if pasada_raw else 1
            if pasada != 1 or item_id in salida:
                continue
            if not _es_id_examen_crudo(item_id, items_por_id):
                continue
            fuente_norm = _normalizar_fuente(fila.get("fuente") or "")
            nivel_norm = _normalizar_nivel(fila.get("nivel") or "")
            salida[item_id] = (fuente_norm, nivel_norm)
    return salida


def _nombres_arquetipos(mod: Mapping[str, Any], cfg: Mapping[str, Any]) -> dict[str, str]:
    nombres = mod.get("nombres") or {}
    if isinstance(nombres, Mapping) and nombres:
        return {str(k): str(v).strip() for k, v in nombres.items()}
    arqs = cfg.get("arquetipos") or {}
    return {str(k): str(v[0]).strip() for k, v in arqs.items() if v}


def _taxonomia_compatible(
    mod_dest: Mapping[str, Any],
    cfg_dest: Mapping[str, Any],
    unidades_ref: Mapping[str, Sequence[str]],
    nombres_ref: Mapping[str, str],
) -> bool:
    p_base = mod_dest.get("p_base") or {}
    arqs_en_ref = {str(k) for lst in unidades_ref.values() for k in lst}
    if not arqs_en_ref or not (arqs_en_ref <= set(p_base)):
        return False
    nombres_dest = _nombres_arquetipos(mod_dest, cfg_dest)
    if set(nombres_dest) != set(nombres_ref):
        return False
    for k, nom_r in nombres_ref.items():
        nom_d = nombres_dest.get(k, "")
        if nom_r and nom_d and nom_r.lower() != nom_d.lower():
            return False
    return True


def _cargar_datos_corrida(carpeta: Path) -> dict[str, Any]:
    ruta_mod = carpeta / "07_modelo.json"
    if not ruta_mod.is_file():
        raise FileNotFoundError(f"Falta {ruta_mod}; ejecuta antes `modelo`.")
    mod = json.loads(ruta_mod.read_text(encoding="utf-8"))

    has_cfg = (carpeta / "materia.toml").is_file() or (carpeta / "materia.json").is_file()
    cfg = leer_config_materia(carpeta) if has_cfg else {"unidades": {}, "arquetipos": {}}
    esp_u = mod.get("esperadas_por_unidad") or {}
    if not esp_u and cfg.get("unidades"):
        esp_u = calcular_esperadas_por_unidad(mod, cfg["unidades"])

    ruta_items = carpeta / "03_items.jsonl"
    items_por_id = (
        {it.id: it for it in leer_jsonl(ruta_items, Item)} if ruta_items.is_file() else {}
    )

    ruta_etiq = carpeta / "05_etiquetas.csv"
    tiene_etiquetas = ruta_etiq.is_file()
    examen_por_id = (
        _leer_examenes_csv_tolerante(ruta_etiq, items_por_id) if tiene_etiquetas else {}
    )

    return {
        "carpeta": carpeta,
        "modelo": mod,
        "cfg": cfg,
        "esperadas_por_unidad": esp_u,
        "tiene_etiquetas": tiene_etiquetas,
        "examen_por_id": examen_por_id,
    }


def _calcular_alfa_seguro(
    unidades: Sequence[Sequence[object]],
    *,
    metrica: str,
    orden_categorias: Sequence[object] | None = None,
    n_remuestras: int,
    semilla: int,
    usar_numpy: bool | None,
) -> dict[str, Any]:
    limpias = [[v for v in fila if v is not None and v != ""] for fila in unidades]
    validas = [f for f in limpias if len(f) >= 2]
    if len(validas) < 2:
        return {
            "n_unidades": len(validas),
            "metrica": metrica,
            "alfa": None,
            "ic_bootstrap": None,
            "ic": None,
            "varianza_nula": True,
            "observaciones_insuficientes": True,
        }
    res = alfa_krippendorff(
        validas,
        metrica=metrica,
        orden_categorias=orden_categorias,
        n_remuestras=n_remuestras,
        semilla=semilla,
        usar_numpy=usar_numpy,
    )
    res["alfa"] = round(float(res["alfa"]), 4)
    ic_vals = res.get("ic_bootstrap") or [res["alfa"], res["alfa"]]
    res["ic"] = [round(float(ic_vals[0]), 4), round(float(ic_vals[1]), 4)]
    res["observaciones_insuficientes"] = False
    return res


def calcular_consenso(
    trabajos: Sequence[str | Path],
    *,
    ruta_salida: Path | None = None,
    semilla: int = 2026,
    n_remuestras: int = 2000,
    usar_numpy: bool | None = None,
) -> dict[str, Any]:
    """Calcula el consenso entre corridas independientes y guarda `12_consenso.json`.

    Fuente: `docs/ROADMAP.md` §H.2, `docs/pruebas_chat/estmat_gemini_2026-12-01.md` y
    Krippendorff (2011) para acuerdo entre codificadores sobre `fuente` (nominal) y
    `nivel` (ordinal).
    """
    rutas = _resolver_rutas_trabajos(trabajos)
    nombres = _etiquetas_corridas(rutas)
    datos = [_cargar_datos_corrida(r) for r in rutas]
    avisos: list[str] = [AVISO_SESGOS_IA]

    # Hereda [unidades] solo si la corrida carece de ellas y comparte exactamente la taxonomía
    idx_ref = next(
        (i for i, d in enumerate(datos) if d["cfg"].get("unidades")),
        None,
    )
    if idx_ref is not None:
        unidades_ref = datos[idx_ref]["cfg"]["unidades"]
        nombres_ref = _nombres_arquetipos(datos[idx_ref]["modelo"], datos[idx_ref]["cfg"])
        for i, d in enumerate(datos):
            if d["esperadas_por_unidad"]:
                continue
            if _taxonomia_compatible(d["modelo"], d["cfg"], unidades_ref, nombres_ref):
                d["esperadas_por_unidad"] = calcular_esperadas_por_unidad(d["modelo"], unidades_ref)
                avisos.append(
                    f"La corrida {nombres[i]!r} heredó `[unidades]` de {nombres[idx_ref]!r} "
                    "al coincidir sus arquetipos."
                )
            else:
                avisos.append(
                    f"La corrida {nombres[i]!r} no declara `[unidades]` y sus arquetipos "
                    f"difieren de {nombres[idx_ref]!r}; no se heredan las unidades."
                )

    orden_unidades: list[str] = []
    vistas_u: set[str] = set()
    for d in datos:
        for nom_u in d["esperadas_por_unidad"]:
            if nom_u not in vistas_u:
                vistas_u.add(nom_u)
                orden_unidades.append(nom_u)

    if not orden_unidades:
        avisos.append(
            "Ninguna corrida tiene `[unidades]` ni `esperadas_por_unidad`; "
            "la tabla por unidad quedó vacía."
        )

    esperadas_out: dict[str, dict[str, Any]] = {}
    for nom_u in orden_unidades:
        por_corrida: dict[str, float] = {}
        ic_por_corrida: dict[str, list[float]] = {}
        for nom_c, d in zip(nombres, datos, strict=True):
            info_u = d["esperadas_por_unidad"].get(nom_u)
            if isinstance(info_u, Mapping) and info_u.get("media") is not None:
                por_corrida[nom_c] = round(float(info_u["media"]), 3)
                if info_u.get("q05") is not None and info_u.get("q95") is not None:
                    ic_por_corrida[nom_c] = [
                        round(float(info_u["q05"]), 3),
                        round(float(info_u["q95"]), 3),
                    ]
        vals = list(por_corrida.values())
        if len(vals) < len(nombres):
            faltan = [c for c in nombres if c not in por_corrida]
            avisos.append(f"Unidad {nom_u!r} ausente en corridas {faltan}.")
        if vals:
            esp_media = sum(vals) / len(vals)
            dif_u = max(vals) - min(vals)
            std_u = statistics.stdev(vals) if len(vals) >= 2 else 0.0
            entrada_u: dict[str, Any] = {
                "por_corrida": por_corrida,
                "promedio": round(esp_media, 3),
                "diferencia": round(dif_u, 3),
                "rango": [round(min(vals), 3), round(max(vals), 3)],
                "desviacion_estandar": round(std_u, 4),
                "n_corridas": len(vals),
            }
            if ic_por_corrida:
                entrada_u["ic_90_por_corrida"] = ic_por_corrida
            esperadas_out[nom_u] = entrada_u

    for nom_c, d in zip(nombres, datos, strict=True):
        if not d["tiene_etiquetas"]:
            avisos.append(f"Falta `05_etiquetas.csv` en la corrida {nom_c!r}.")

    n_ex_por_corrida = {
        nom_c: len(d["examen_por_id"]) for nom_c, d in zip(nombres, datos, strict=True)
    }
    sets_examen = [set(d["examen_por_id"]) for d in datos]
    comunes = sorted(set.intersection(*sets_examen)) if all(sets_examen) else []
    no_compartidos = {
        nom_c: cnt - len(comunes)
        for nom_c, cnt in n_ex_por_corrida.items()
        if cnt > len(comunes)
    }
    if no_compartidos:
        avisos.append(
            f"Hay IDs de examen no compartidos fuera de la intersección común: {no_compartidos}."
        )
    segmentacion_examen = _analizar_segmentacion_examen(nombres, datos, comunes)
    if segmentacion_examen["causa_probable_bajo_alfa"]:
        docs_txt = ", ".join(
            d["documento"] for d in segmentacion_examen["documentos_con_segmentacion_distinta"]
        )
        pct = 100.0 * float(segmentacion_examen["fraccion_no_compartidos"])
        avisos.append(
            f"El {pct:.1f} % de los IDs de examen no se comparten (> 20 %): la segmentación "
            f"distinta es causa probable del bajo α (documentos: {docs_txt or 'ninguno'})."
        )
    if len(comunes) < 2:
        avisos.append(
            f"Solo hay {len(comunes)} IDs de examen comunes entre corridas "
            "(se requieren >= 2 para α de Krippendorff)."
        )

    unidades_fuente = [[d["examen_por_id"][eid][0] for d in datos] for eid in comunes]
    unidades_nivel = [[d["examen_por_id"][eid][1] for d in datos] for eid in comunes]

    alfa_fuente = _calcular_alfa_seguro(
        unidades_fuente,
        metrica="nominal",
        n_remuestras=n_remuestras,
        semilla=semilla,
        usar_numpy=usar_numpy,
    )
    alfa_nivel = _calcular_alfa_seguro(
        unidades_nivel,
        metrica="ordinal",
        orden_categorias=list(NIVELES_RECICLAJE),
        n_remuestras=n_remuestras,
        semilla=semilla,
        usar_numpy=usar_numpy,
    )
    for nom_campo, info_a in (("fuente", alfa_fuente), ("nivel", alfa_nivel)):
        if info_a.get("varianza_nula") and (info_a.get("n_unidades") or 0) >= 2:
            avisos.append(
                f"Varianza nula en `{nom_campo}` (todas las etiquetas caen en una sola "
                "categoría); α=1.0 refleja ausencia de variación."
            )

    pares_comunes: list[dict[str, Any]] = []
    desacuerdos: list[dict[str, Any]] = []
    for eid in comunes:
        fuentes_r = {
            nom_c: d["examen_por_id"][eid][0]
            for nom_c, d in zip(nombres, datos, strict=True)
        }
        niveles_r = {
            nom_c: (d["examen_por_id"][eid][1] or "")
            for nom_c, d in zip(nombres, datos, strict=True)
        }
        vals_f = list(fuentes_r.values())
        vals_n = list(niveles_r.values())
        if len(set(vals_f)) == 1 and vals_f[0] not in ("ninguna", "clase"):
            pares_comunes.append(
                {
                    "examen_id": eid,
                    "fuente": vals_f[0],
                    "niveles": niveles_r,
                    "coincide_nivel": len(set(vals_n)) == 1,
                }
            )
        if len(set(vals_f)) > 1 or len(set(vals_n)) > 1:
            desacuerdos.append(
                {
                    "examen_id": eid,
                    "fuentes": fuentes_r,
                    "niveles": niveles_r,
                }
            )

    huellas: dict[str, dict[str, str]] = {}
    for nom_c, r in zip(nombres, rutas, strict=True):
        h_c: dict[str, str] = {}
        for fn in (
            "07_modelo.json",
            "05_etiquetas.csv",
            "03_items.jsonl",
            "materia.toml",
            "materia.json",
        ):
            p_fn = r / fn
            if p_fn.is_file():
                h_c[fn] = sha256_archivo(p_fn)
        huellas[nom_c] = h_c

    salida: dict[str, Any] = {
        "corridas": nombres,
        "rutas": [str(r) for r in rutas],
        "semilla": semilla,
        "n_corridas": len(rutas),
        "n_ids_examen_por_corrida": n_ex_por_corrida,
        "n_ids_examen_comunes": len(comunes),
        "ids_examen_comunes": comunes,
        "segmentacion_examen": segmentacion_examen,
        "exploratorio": len(comunes) < 10,
        "esperadas_por_unidad": esperadas_out,
        "acuerdo_reciclaje": {
            "n_ids_examen_comunes": len(comunes),
            "fuente": alfa_fuente,
            "nivel": alfa_nivel,
        },
        "pares_reciclaje_comunes": pares_comunes,
        "n_pares_reciclaje_comunes": len(pares_comunes),
        "desacuerdos_reciclaje": desacuerdos,
        "avisos": avisos,
        "procedencia_corridas": huellas,
    }
    destino = ruta_salida if ruta_salida is not None else (rutas[0] / "12_consenso.json")
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(salida, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return salida


__all__ = ["AVISO_SESGOS_IA", "calcular_consenso"]
