"""Evaluación de predicciones congeladas contra el examen real etiquetado (H.4).

Calcula el puntaje de Brier por arquetipo y por unidad, error absoluto en preguntas por unidad,
verificación de afirmaciones y comparación contra las líneas base uniforme y "solo frecuencia"
(`docs/ROADMAP.md` §H.4 y `docs/METODOLOGIA_ESTADISTICA.md` §5). Solo librería estándar.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from analisis_profesor.config import leer_config_materia
from analisis_profesor.esquemas import Item, leer_jsonl
from analisis_profesor.etiquetas import leer_etiquetas
from analisis_profesor.procedencia import construir_procedencia


def _extraer_fecha(doc_id: str, extra: str = "") -> str:
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", extra.strip()):
        return extra.strip()
    m = re.search(r"(20\d{2}-\d{2}-\d{2})", doc_id)
    return m.group(1) if m else ""


def _resolver_ruta_prediccion(
    materia: str,
    base: Path,
    ruta_prediccion: Path | None,
    raiz_predicciones: Path | None,
) -> Path:
    if ruta_prediccion is not None:
        if not ruta_prediccion.is_file():
            raise FileNotFoundError(f"No existe la predicción indicada: {ruta_prediccion}")
        return ruta_prediccion
    dir_pred = (raiz_predicciones or Path("predicciones")) / materia
    if dir_pred.is_dir():
        cands = sorted(dir_pred.glob("*.json"), reverse=True)
        if cands:
            return cands[0]
    cand_mod = base / "07_modelo.json"
    if cand_mod.is_file():
        return cand_mod
    raise FileNotFoundError(
        f"No hay predicción en {dir_pred} ni {cand_mod}; indica `--prediccion <archivo.json>`."
    )


def _cargar_examen_real(
    examen: str,
    base: Path,
    cfg: Mapping[str, Any],
) -> tuple[str, list[dict[str, Any]], Counter[str], dict[str, Any], str]:
    """Carga preguntas etiquetadas del examen real y conteos previos para 'solo frecuencia'.

    El último elemento es la fecha del examen (AAAA-MM-DD) o `""` si no se pudo determinar.
    """
    ruta_ex = Path(examen)
    arqs_a_unidad: dict[str, str] = {}
    for nom_u, arqs_u in (cfg.get("unidades") or {}).items():
        for k in arqs_u:
            arqs_a_unidad[str(k)] = str(nom_u)

    ruta_etiq = base / "05_etiquetas.csv"
    ruta_items = base / "03_items.jsonl"
    items_por_id: dict[str, Item] = (
        {it.id: it for it in leer_jsonl(ruta_items, Item)} if ruta_items.is_file() else {}
    )

    ex_id = examen
    fecha_ex = ""
    preguntas: list[dict[str, Any]] = []
    meta_extra: dict[str, Any] = {}

    if ruta_ex.is_file():
        raw = json.loads(ruta_ex.read_text(encoding="utf-8"))
        ex_id = str(raw.get("examen") or ruta_ex.stem)
        fecha_ex = _extraer_fecha(ex_id, str(raw.get("fecha", "")))
        meta_extra = raw
        for idx, q in enumerate(raw.get("preguntas") or [], start=1):
            arq = str(q.get("arquetipo", ""))
            uni = str(q.get("unidad") or arqs_a_unidad.get(arq, ""))
            preguntas.append(
                {
                    "id": str(q.get("id") or f"{ex_id}:Q{idx}"),
                    "arquetipo": arq,
                    "unidad": uni,
                    "nivel": str(q.get("nivel", "")),
                    "dificultad": q.get("dificultad"),
                }
            )
    else:
        if not ruta_etiq.is_file():
            raise FileNotFoundError(
                f"No existe el archivo {examen!r} ni {ruta_etiq} para leer el examen etiquetado."
            )
        fecha_ex = _extraer_fecha(ex_id)
        etiquetas = leer_etiquetas(ruta_etiq)
        vistos: set[str] = set()
        for et in etiquetas:
            if et.pasada != 1 or et.item_id in vistos:
                continue
            vistos.add(et.item_id)
            it = items_por_id.get(et.item_id)
            doc_id = it.documento_id if it is not None else et.item_id.partition(":")[0]
            if doc_id == ex_id:
                if not fecha_ex and it is not None and it.fecha:
                    fecha_ex = it.fecha
                preguntas.append(
                    {
                        "id": et.item_id,
                        "arquetipo": et.arquetipo,
                        "unidad": arqs_a_unidad.get(et.arquetipo, ""),
                        "nivel": "adaptación" if et.nivel == "adaptacion" else et.nivel,
                        "dificultad": None,
                    }
                )

    frec_material: Counter[str] = Counter()
    frec_otros: Counter[str] = Counter()
    if ruta_etiq.is_file():
        etiquetas = leer_etiquetas(ruta_etiq)
        vistos_f: set[str] = set()
        for et in etiquetas:
            if et.pasada != 1 or et.item_id in vistos_f or et.arquetipo in ("", "-"):
                continue
            vistos_f.add(et.item_id)
            it = items_por_id.get(et.item_id)
            doc_id = it.documento_id if it is not None else et.item_id.partition(":")[0]
            if doc_id == ex_id or et.item_id.startswith(f"{ex_id}:"):
                continue
            tipo_doc = it.tipo_doc if it is not None else (
                "tarea" if doc_id.startswith("T") else "examen"
            )
            fecha_item = it.fecha if (it is not None and it.fecha) else _extraer_fecha(doc_id)
            if tipo_doc in ("tarea", "clase", "notas"):
                frec_material[et.arquetipo] += 1
            else:
                if fecha_ex and fecha_item and fecha_item > fecha_ex:
                    continue
                frec_otros[et.arquetipo] += 1

    if not preguntas:
        raise ValueError(f"No se encontraron preguntas etiquetadas para el examen {ex_id!r}.")
    frec = frec_material if frec_material else frec_otros
    return ex_id, preguntas, frec, meta_extra, fecha_ex


def _fecha_prediccion(pred: Mapping[str, Any]) -> str:
    """Fecha ISO de la predicción (`fecha_prediccion` de 07_modelo.json o `fecha_emision`)."""
    for clave in ("fecha_prediccion", "fecha_emision"):
        val = str(pred.get(clave) or "").strip()
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", val):
            return val
        if val:
            raise ValueError(f"`{clave}` debe ser AAAA-MM-DD (llegó {val!r}).")
    return ""


def _leer_p_presencia(pred: Mapping[str, Any]) -> dict[str, float] | None:
    """`p_al_menos_uno` de la predicción (solo existe con `max_por_arquetipo > 1`)."""
    crudo = pred.get("p_al_menos_uno")
    if not isinstance(crudo, Mapping) or not crudo:
        return None
    return {str(k): float(v) for k, v in crudo.items()}


def _p_unidad_desde_arquetipos(p_base: Mapping[str, float], arqs_u: Sequence[str]) -> float:
    prod = 1.0
    for k in arqs_u:
        pk = max(0.0, min(1.0, float(p_base.get(k, 0.0))))
        prod *= 1.0 - pk
    return max(0.0, min(1.0, 1.0 - prod))


def _evaluar_una_prediccion(
    p_base: Mapping[str, float],
    unidades: Mapping[str, Sequence[str]],
    preguntas: Sequence[Mapping[str, Any]],
    *,
    p_grupos_pred: Mapping[str, Mapping[str, Any]] | None = None,
    esp_unidades_override: Mapping[str, float] | None = None,
    p_presencia: Mapping[str, float] | None = None,
) -> dict[str, Any]:
    """Calcula Brier por arquetipo, Brier por unidad y error absoluto por unidad (Brier 1950).

    `p_presencia` (U.10.7.1) es la probabilidad de que el arquetipo aparezca al menos una vez;
    con `max_por_arquetipo > 1`, `p_base` es un número esperado de preguntas (puede pasar de 1) y
    no sirve como probabilidad en el Brier. Sin ella se usa `p_base` como siempre.
    """
    p_pres = p_base if p_presencia is None else {**p_base, **p_presencia}
    k_lista = sorted(p_base)
    obs_arqs = Counter(str(q["arquetipo"]) for q in preguntas if q.get("arquetipo"))
    briers_a = [
        (float(p_pres[k]) - (1.0 if obs_arqs.get(k, 0) >= 1 else 0.0)) ** 2
        for k in k_lista
    ]
    brier_arq = (sum(briers_a) / len(briers_a)) if briers_a else 0.0
    rango_arq = [round(min(briers_a), 6), round(max(briers_a), 6)] if briers_a else [0.0, 0.0]

    err_unidades: dict[str, dict[str, Any]] = {}
    briers_u: list[float] = []
    aes_u: list[float] = []
    for nom_u, arqs_u in unidades.items():
        arqs_list = [str(k) for k in arqs_u]
        if esp_unidades_override and nom_u in esp_unidades_override:
            esp_n = float(esp_unidades_override[nom_u])
        else:
            esp_n = sum(float(p_base.get(k, 0.0)) for k in arqs_list)

        obs_n = sum(
            1
            for q in preguntas
            if (q.get("unidad") == nom_u if q.get("unidad") else q.get("arquetipo") in arqs_list)
        )

        if p_grupos_pred and nom_u in p_grupos_pred and "p_base" in p_grupos_pred[nom_u]:
            p_u = float(p_grupos_pred[nom_u]["p_base"])
        else:
            p_u = _p_unidad_desde_arquetipos(p_pres, arqs_list)
        y_u = 1.0 if obs_n >= 1 else 0.0
        brier_u_val = (p_u - y_u) ** 2
        err_abs = abs(esp_n - float(obs_n))
        briers_u.append(brier_u_val)
        aes_u.append(err_abs)
        err_unidades[str(nom_u)] = {
            "esperadas": round(esp_n, 3),
            "observadas": int(obs_n),
            "error_absoluto": round(err_abs, 3),
            "p_al_menos_una": round(p_u, 3),
            "brier": round(brier_u_val, 6),
        }

    brier_u_media = (sum(briers_u) / len(briers_u)) if briers_u else 0.0
    rango_u = [round(min(briers_u), 6), round(max(briers_u), 6)] if briers_u else [0.0, 0.0]
    mae_u = (sum(aes_u) / len(aes_u)) if aes_u else 0.0
    return {
        "n_arquetipos": len(k_lista),
        "n_unidades": len(err_unidades),
        "brier_arquetipos": round(brier_arq, 6),
        "brier_arquetipos_rango": rango_arq,
        "brier_unidades": round(brier_u_media, 6),
        "brier_unidades_rango": rango_u,
        "mae_preguntas_unidad": round(mae_u, 4),
        "error_absoluto_total_unidades": round(sum(aes_u), 4),
        "error_preguntas_por_unidad": err_unidades,
    }


def _evaluar_afirmaciones(
    afirmaciones_raw: Sequence[Any],
    preguntas: Sequence[Mapping[str, Any]],
    unidades: Mapping[str, Sequence[str]],
    meta_extra: Mapping[str, Any],
) -> dict[str, Any]:
    """Verifica afirmaciones estructuradas y enunciados de `predicciones/` (H.4).

    Para cadenas libres en español (p. ej. `final_2026-12-01.json`) se evalúan las frases
    verificables sobre unidades/reciclaje y se marcan las demás como `None` (revisión humana)
    o se leen de `afirmaciones_cumplidas` en el JSON del examen.
    """
    overrides = meta_extra.get("afirmaciones_cumplidas") or {}
    arqs_obs = {str(q.get("arquetipo", "")) for q in preguntas}
    unids_obs = {str(q.get("unidad", "")) for q in preguntas if q.get("unidad")}
    for u, arqs_u in unidades.items():
        if any(k in arqs_obs for k in arqs_u):
            unids_obs.add(u)
    niveles_obs = [str(q.get("nivel", "")) for q in preguntas if q.get("nivel")]

    detalle: list[dict[str, Any]] = []
    cumplidas = 0
    incumplidas = 0
    indeterminadas = 0

    for idx, item in enumerate(afirmaciones_raw):
        estado: bool | None = None
        if isinstance(item, Mapping):
            texto = str(item.get("texto", ""))
            tipo = str(item.get("tipo", ""))
            if tipo == "presencia_arquetipo":
                arqs_req = {str(k) for k in (item.get("arquetipos") or [])}
                estado = bool(arqs_obs & arqs_req)
            elif tipo == "presencia_unidad":
                uni_req = str(item.get("unidad", ""))
                estado = uni_req in unids_obs
        else:
            texto = str(item)
            t_low = texto.lower()
            if str(idx) in overrides:
                estado = bool(overrides[str(idx)])
            elif texto in overrides:
                estado = bool(overrides[texto])
            elif "contraste de hipótesis" in t_low:
                estado = "contraste" in unids_obs
            elif "parte i" in t_low or "teoría" in t_low:
                estado = "teoria" in unids_obs or "T" in arqs_obs
            elif "rao-blackwell" in t_low or "umvue" in t_low:
                estado = "cicr_rao_blackwell" in unids_obs
            elif ("casi copia" in t_low or "adaptación" in t_low) and niveles_obs:
                estado = any(nv in ("casi copia", "adaptación", "adaptacion") for nv in niveles_obs)

        if estado is True:
            cumplidas += 1
        elif estado is False:
            incumplidas += 1
        else:
            indeterminadas += 1
        detalle.append({"indice": idx, "texto": texto, "cumplida": estado})

    return {
        "total": len(detalle),
        "cumplidas": cumplidas,
        "incumplidas": incumplidas,
        "indeterminadas": indeterminadas,
        "detalle": detalle,
    }


def _baselines_para_esquema(
    k_ref: Sequence[str],
    u_ref: Mapping[str, Sequence[str]],
    preguntas: Sequence[Mapping[str, Any]],
    frec_previa: Mapping[str, int],
    n_preg: int,
) -> tuple[dict[str, Any], dict[str, Any], bool]:
    m_k = max(1, len(k_ref))
    p_unif = {k: min(1.0, n_preg / m_k) for k in k_ref}
    base_unif = _evaluar_una_prediccion(p_unif, u_ref, preguntas)

    total_frec = sum(frec_previa.get(k, 0) for k in k_ref)
    if total_frec > 0:
        p_frec = {k: min(1.0, n_preg * frec_previa.get(k, 0) / total_frec) for k in k_ref}
        sin_frec = False
    else:
        p_frec = dict(p_unif)
        sin_frec = True
    base_frec = _evaluar_una_prediccion(p_frec, u_ref, preguntas)
    return base_unif, base_frec, sin_frec


def evaluar_prediccion(
    materia: str,
    examen: str,
    *,
    raiz_trabajo: Path | None = None,
    raiz_predicciones: Path | None = None,
    ruta_prediccion: Path | None = None,
) -> dict[str, Any]:
    """Puntúa una predicción congelada contra el examen real etiquetado (H.4).

    Fuente: `docs/ROADMAP.md` §H.4 y `docs/METODOLOGIA_ESTADISTICA.md` §5 (Brier 1950; líneas
    base uniforme y frecuencia empírica en material previo). Con `n = 1` examen real, toda
    evaluación puntual se etiqueta `exploratorio = True` y se acompaña del rango [mín, máx].
    """
    base = (raiz_trabajo or Path("trabajo")) / materia
    cfg = leer_config_materia(base) if base.is_dir() else {"arquetipos": {}, "unidades": {}}
    ruta_pred = _resolver_ruta_prediccion(materia, base, ruta_prediccion, raiz_predicciones)
    pred = json.loads(ruta_pred.read_text(encoding="utf-8"))

    ex_id, preguntas, frec_previa, meta_extra, fecha_examen = _cargar_examen_real(
        examen, base, cfg
    )
    n_preg = len(preguntas)
    unidades_cfg: dict[str, list[str]] = cfg.get("unidades") or {}
    avisos: list[str] = ["Evaluación sobre n=1 examen real (exploratorio)."]
    fecha_pred = _fecha_prediccion(pred)
    if fecha_pred and fecha_examen and fecha_pred > fecha_examen:
        raise ValueError(
            f"La predicción {ruta_pred} está fechada {fecha_pred}, después del examen "
            f"({fecha_examen}): no es una predicción previa y no se puede evaluar. "
            "Usa una predicción congelada antes del examen (`--prediccion <archivo.json>`)."
        )
    if not fecha_pred:
        avisos.append(
            "La predicción no trae `fecha_prediccion` ni `fecha_emision`: no se puede verificar "
            "que sea anterior al examen."
        )
    elif not fecha_examen:
        avisos.append(
            f"No se pudo determinar la fecha del examen; no se verificó que la predicción "
            f"({fecha_pred}) sea anterior."
        )
    sin_frec = False

    corridas_raw = pred.get("corridas")
    corridas_res: dict[str, dict[str, Any]] = {}
    if isinstance(corridas_raw, Mapping) and corridas_raw:
        mapa_u = pred.get("mapa_unidades") or {}
        unifs_c: list[dict[str, Any]] = []
        frecs_c: list[dict[str, Any]] = []
        for nom_c, info_c in corridas_raw.items():
            p_c = {str(k): float(v) for k, v in (info_c.get("p_base") or {}).items()}
            u_c = mapa_u.get(nom_c) or unidades_cfg
            m_c = _evaluar_una_prediccion(
                p_c, u_c, preguntas, p_presencia=_leer_p_presencia(info_c)
            )
            bu_c, bf_c, sf_c = _baselines_para_esquema(
                sorted(p_c), u_c, preguntas, frec_previa, n_preg
            )
            sin_frec = sin_frec or sf_c
            m_c["baselines"] = {"uniforme": bu_c, "solo_frecuencia": bf_c}
            corridas_res[str(nom_c)] = m_c
            unifs_c.append(bu_c)
            frecs_c.append(bf_c)

        esp_u_media = {
            str(u): float(v["media"])
            for u, v in (pred.get("preguntas_esperadas_por_unidad") or {}).items()
            if isinstance(v, Mapping) and "media" in v
        }
        u_ref = unidades_cfg or (next(iter(mapa_u.values()), {}) if mapa_u else {})
        p_ref = {
            str(k): float(v)
            for k, v in (next(iter(corridas_raw.values())).get("p_base") or {}).items()
        }
        cons = _evaluar_una_prediccion(
            p_ref,
            u_ref,
            preguntas,
            esp_unidades_override=esp_u_media or None,
            p_presencia=_leer_p_presencia(next(iter(corridas_raw.values()))),
        )
        cons["n_corridas"] = len(corridas_res)
        cons["brier_arquetipos"] = round(
            sum(c["brier_arquetipos"] for c in corridas_res.values()) / len(corridas_res), 6
        )
        cons["brier_unidades"] = round(
            sum(c["brier_unidades"] for c in corridas_res.values()) / len(corridas_res), 6
        )
        metricas_modelo = cons
        base_unif = {
            "brier_arquetipos": round(
                sum(b["brier_arquetipos"] for b in unifs_c) / len(unifs_c), 6
            ),
            "brier_unidades": round(
                sum(b["brier_unidades"] for b in unifs_c) / len(unifs_c), 6
            ),
            "mae_preguntas_unidad": round(
                sum(b["mae_preguntas_unidad"] for b in unifs_c) / len(unifs_c), 4
            ),
        }
        base_frec = {
            "brier_arquetipos": round(
                sum(b["brier_arquetipos"] for b in frecs_c) / len(frecs_c), 6
            ),
            "brier_unidades": round(
                sum(b["brier_unidades"] for b in frecs_c) / len(frecs_c), 6
            ),
            "mae_preguntas_unidad": round(
                sum(b["mae_preguntas_unidad"] for b in frecs_c) / len(frecs_c), 4
            ),
        }
    else:
        p_base = {str(k): float(v) for k, v in (pred.get("p_base") or {}).items()}
        if not p_base:
            raise ValueError(f"La predicción {ruta_pred} no contiene `p_base` ni `corridas`.")
        metricas_modelo = _evaluar_una_prediccion(
            p_base,
            unidades_cfg,
            preguntas,
            p_grupos_pred=pred.get("p_grupos") or {},
            p_presencia=_leer_p_presencia(pred),
        )
        k_referencia = sorted(set(p_base) | set(cfg.get("arquetipos") or {}))
        base_unif, base_frec, sin_frec = _baselines_para_esquema(
            k_referencia, unidades_cfg, preguntas, frec_previa, n_preg
        )

    if sin_frec:
        avisos.append(
            "Sin conteos históricos en 05_etiquetas.csv; 'solo frecuencia' iguala uniforme."
        )
    if metricas_modelo["n_unidades"] == 0:
        avisos.append("Sin [unidades] configuradas; Brier y error por unidad quedan en 0.0.")

    comparacion = {
        "mejora_brier_arq_vs_uniforme": round(
            base_unif["brier_arquetipos"] - metricas_modelo["brier_arquetipos"], 6
        ),
        "mejora_brier_arq_vs_frecuencia": round(
            base_frec["brier_arquetipos"] - metricas_modelo["brier_arquetipos"], 6
        ),
        "mejora_brier_unid_vs_uniforme": round(
            base_unif["brier_unidades"] - metricas_modelo["brier_unidades"], 6
        ),
        "mejora_brier_unid_vs_frecuencia": round(
            base_frec["brier_unidades"] - metricas_modelo["brier_unidades"], 6
        ),
    }

    afirmaciones = _evaluar_afirmaciones(
        pred.get("afirmaciones_verificables") or [],
        preguntas,
        unidades_cfg,
        meta_extra,
    )

    limpio_ex = "".join(c if c.isalnum() or c in "-_." else "_" for c in ex_id)
    salida: dict[str, Any] = {
        "materia": materia,
        "examen": ex_id,
        "n_preguntas_examen": n_preg,
        "fecha_examen": fecha_examen or None,
        "fecha_prediccion": fecha_pred or None,
        "exploratorio": True,
        "prediccion": str(ruta_pred),
        "avisos": avisos,
        "metricas_modelo": metricas_modelo,
        "baselines": {"uniforme": base_unif, "solo_frecuencia": base_frec},
        "comparacion_baselines": comparacion,
        "afirmaciones": afirmaciones,
        "corridas": corridas_res,
        "procedencia": construir_procedencia(
            base, ("materia.toml", "materia.json", "05_etiquetas.csv")
        ),
    }
    destino = base / f"14_evaluacion_{limpio_ex}.json"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(salida, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return salida


__all__ = ["evaluar_prediccion"]
