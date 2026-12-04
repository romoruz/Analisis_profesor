"""Consenso entre múltiples corridas independientes (`trabajo1`, `trabajo2` -> `12_consenso.json`).

Implementa la tarea H.2 de `docs/ROADMAP.md` (y `docs/pruebas_chat/estmat_gemini_2026-12-01.md`):
compara preguntas esperadas por unidad, acuerdo α de Krippendorff en `fuente` (nominal) y
`nivel` (ordinal) sobre los IDs de examen comunes, y pares de reciclaje coincidentes.
Solo utiliza librería estándar a nivel módulo.
"""
from __future__ import annotations

import json
import re
import statistics
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from analisis_profesor.config import leer_config_materia
from analisis_profesor.esquemas import NIVELES_RECICLAJE, Etiqueta, Item, leer_jsonl
from analisis_profesor.estadistica import alfa_krippendorff
from analisis_profesor.etiquetas import leer_etiquetas
from analisis_profesor.modelo import calcular_esperadas_por_unidad
from analisis_profesor.procedencia import sha256_archivo

AVISO_SESGOS_IA = (
    "Las IAs comparten sesgos (errores correlacionados), así que el acuerdo entre corridas "
    "es una cota superior de la confiabilidad y no sustituye una verificación independiente."
)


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
    """Asigna nombres únicos y legibles a cada carpeta, desambiguando basenames repetidos."""
    base_nombres = [r.name for r in rutas]
    if len(set(base_nombres)) == len(base_nombres):
        return base_nombres
    con_padre = [f"{r.parent.name}/{r.name}" for r in rutas]
    if len(set(con_padre)) == len(con_padre):
        return con_padre
    return [f"{r.name}#{i}" for i, r in enumerate(rutas, start=1)]


def _es_item_examen(et: Etiqueta, items_por_id: Mapping[str, Item]) -> bool:
    if it := items_por_id.get(et.item_id):
        return it.tipo_doc == "examen" and not it.padre_id
    doc_id, _, resto = et.item_id.partition(":")
    return bool(
        resto.upper().startswith("Q") or re.match(r"^(?:P[1-9]\d*|final)(?:_|$)", doc_id, re.I)
    )


def _normalizar_fuente(fuente: str) -> str:
    limpia = fuente.strip()
    if limpia == "" or limpia == "-" or limpia.lower() == "ninguna":
        return "ninguna"
    if limpia.lower() == "clase":
        return "clase"
    return limpia


def _normalizar_nivel(nivel: str) -> str | None:
    limpia = nivel.strip()
    if not limpia:
        return None
    if limpia == "adaptacion":
        return "adaptación"
    return limpia


def _cargar_datos_corrida(carpeta: Path) -> dict[str, Any]:
    ruta_mod = carpeta / "07_modelo.json"
    if not ruta_mod.is_file():
        raise FileNotFoundError(f"Falta {ruta_mod}; ejecuta antes `modelo`.")
    mod = json.loads(ruta_mod.read_text(encoding="utf-8"))

    has_cfg = (carpeta / "materia.toml").is_file() or (carpeta / "materia.json").is_file()
    cfg = leer_config_materia(carpeta) if has_cfg else {"unidades": {}, "rasgos": {}}
    esp_u = mod.get("esperadas_por_unidad") or {}
    if not esp_u and cfg.get("unidades"):
        esp_u = calcular_esperadas_por_unidad(mod, cfg["unidades"])

    ruta_items = carpeta / "03_items.jsonl"
    items_por_id = (
        {it.id: it for it in leer_jsonl(ruta_items, Item)} if ruta_items.is_file() else {}
    )

    ruta_etiq = carpeta / "05_etiquetas.csv"
    examen_por_id: dict[str, Etiqueta] = {}
    if ruta_etiq.is_file():
        etiquetas = leer_etiquetas(ruta_etiq, rasgos={})
        for et in etiquetas:
            if et.pasada != 1 or et.item_id in examen_por_id:
                continue
            if _es_item_examen(et, items_por_id):
                examen_por_id[et.item_id] = et

    return {
        "carpeta": carpeta,
        "modelo": mod,
        "cfg": cfg,
        "esperadas_por_unidad": esp_u,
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
    limpias = [
        [v for v in fila if v is not None and v != ""]
        for fila in unidades
    ]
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

    # Respaldo de [unidades] si alguna corrida no las declaró pero comparte claves
    unidades_ref = next(
        (d["cfg"].get("unidades") for d in datos if d["cfg"].get("unidades")), {}
    )
    for d in datos:
        if not d["esperadas_por_unidad"] and unidades_ref:
            d["esperadas_por_unidad"] = calcular_esperadas_por_unidad(d["modelo"], unidades_ref)

    orden_unidades: list[str] = []
    vistas_u: set[str] = set()
    for d in datos:
        for nom_u in d["esperadas_por_unidad"]:
            if nom_u not in vistas_u:
                vistas_u.add(nom_u)
                orden_unidades.append(nom_u)

    avisos: list[str] = [AVISO_SESGOS_IA]
    if not orden_unidades:
        avisos.append(
            "Ninguna corrida tiene `[unidades]` ni `esperadas_por_unidad`; "
            "la tabla por unidad quedó vacía."
        )
    esperadas_out: dict[str, dict[str, Any]] = {}
    for nom_u in orden_unidades:
        por_corrida: dict[str, float] = {}
        for nom_c, d in zip(nombres, datos, strict=True):
            info_u = d["esperadas_por_unidad"].get(nom_u)
            if isinstance(info_u, Mapping) and info_u.get("media") is not None:
                por_corrida[nom_c] = round(float(info_u["media"]), 3)
        vals = list(por_corrida.values())
        if len(vals) < len(nombres):
            faltan = [c for c in nombres if c not in por_corrida]
            avisos.append(f"Unidad {nom_u!r} ausente en corridas {faltan}.")
        if vals:
            esp_media = sum(vals) / len(vals)
            dif_u = max(vals) - min(vals)
            std_u = statistics.stdev(vals) if len(vals) >= 2 else 0.0
            esperadas_out[nom_u] = {
                "por_corrida": por_corrida,
                "promedio": round(esp_media, 3),
                "diferencia": round(dif_u, 3),
                "rango": [round(min(vals), 3), round(max(vals), 3)],
                "desviacion_estandar": round(std_u, 4),
                "n_corridas": len(vals),
            }

    sets_examen = [set(d["examen_por_id"]) for d in datos]
    comunes = sorted(set.intersection(*sets_examen)) if all(sets_examen) else []
    if len(comunes) < 2:
        avisos.append(
            f"Solo hay {len(comunes)} IDs de examen comunes entre corridas "
            "(se requieren >= 2 para α de Krippendorff)."
        )

    unidades_fuente = [
        [_normalizar_fuente(d["examen_por_id"][eid].fuente) for d in datos]
        for eid in comunes
    ]
    unidades_nivel = [
        [_normalizar_nivel(d["examen_por_id"][eid].nivel) for d in datos]
        for eid in comunes
    ]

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

    pares_comunes: list[dict[str, Any]] = []
    desacuerdos: list[dict[str, Any]] = []
    for eid in comunes:
        fuentes_r = {
            nom_c: _normalizar_fuente(d["examen_por_id"][eid].fuente)
            for nom_c, d in zip(nombres, datos, strict=True)
        }
        niveles_r = {
            nom_c: (_normalizar_nivel(d["examen_por_id"][eid].nivel) or "")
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
        for fn in ("07_modelo.json", "05_etiquetas.csv", "materia.toml", "materia.json"):
            p_fn = r / fn
            if p_fn.is_file():
                h_c[fn] = sha256_archivo(p_fn)
        huellas[nom_c] = h_c

    salida: dict[str, Any] = {
        "corridas": nombres,
        "rutas": [str(r) for r in rutas],
        "semilla": semilla,
        "n_corridas": len(rutas),
        "n_ids_examen_comunes": len(comunes),
        "ids_examen_comunes": comunes,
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
