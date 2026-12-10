"""Backtesting temporal sin fuga de información sobre exámenes históricos (H.5 / U.8).

Ordena los exámenes etiquetados por fecha y, para cada examen objetivo desde el tercero,
ajusta el modelo bayesiano Dirichlet-multinomial usando únicamente los exámenes estrictamente
anteriores como molde (las tareas/clase se mantienen completas bajo el supuesto de repetición
entre semestres).

Fórmulas y fuentes de referencia:
- Puntaje de Brier sobre presencia binaria por arquetipo: Brier (1950), *Monthly Weather
  Review* 78(1):1-3; `docs/METODOLOGIA_ESTADISTICA.md` §5.
- Log score binario orientado (entropía cruzada promedio con recorte en ``[1e-3, 1 - 1e-3]``,
  menor = mejor): Good (1952), *JRSS-B* 14(1):107-114; Gneiting & Raftery (2007), *JASA*
  102(477):359-378; contrastable con ``sklearn.metrics.log_loss``.
- Línea base uniforme (``p = min(1, N/K)``), frecuencia multinomial con suavizado de Laplace
  ``(c_k + 1) / (T_prev + K)`` sobre exámenes previos y repetición del último examen previo.
- Incertidumbre promedio sobre exámenes mediante bootstrap BCa: Efron (1987); Efron &
  Tibshirani (1993, cap. 14.3), vía `estadistica.bootstrap_bca` (`exploratorio = n < 10`).
"""
from __future__ import annotations

import copy
import json
import math
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from analisis_profesor.config import leer_config_materia
from analisis_profesor.esquemas import Item, leer_jsonl
from analisis_profesor.estadistica import bootstrap_bca
from analisis_profesor.etiquetas import Etiqueta, leer_etiquetas
from analisis_profesor.modelo import construir_cfg_desde_etiquetas, corre
from analisis_profesor.procedencia import construir_procedencia

_RE_FECHA = re.compile(r"((?:19|20)\d{2}-\d{2}-\d{2})")
_RECORTES_LOG_DEFECTO = 1e-3
_PREDICTORES = ("modelo", "uniforme", "frecuencia_laplace", "ultimo_examen")
_BASELINES = ("uniforme", "frecuencia_laplace", "ultimo_examen")
_METRICAS_BASE = ("brier_arquetipos", "log_score")
_METRICAS_UNIDADES = ("mae_preguntas_unidad", "error_absoluto_total_unidades")


def _doc_y_tipo_de_etiqueta(
    et: Etiqueta, items_por_id: Mapping[str, Item]
) -> tuple[str, str, str, str]:
    """Obtiene `(documento_id, tipo_doc, fecha, parcial)` para una etiqueta."""
    if (it := items_por_id.get(et.item_id)) is not None:
        return it.documento_id, it.tipo_doc, it.fecha, it.parcial
    doc_id, _, resto = et.item_id.partition(":")
    m_f = _RE_FECHA.search(doc_id)
    fecha = m_f.group(1) if m_f else ""
    m_par = re.match(r"^(P[1-9]\d*|final)(?:_|$)", doc_id, re.I)
    parcial = m_par.group(1) if m_par else ""
    if resto.upper().startswith("Q") or parcial or et.fuente or et.nivel:
        return doc_id, "examen", fecha, parcial
    return doc_id, "tarea" if re.match(r"^T\d+$", doc_id, re.I) else "clase", fecha, parcial


def _extraer_examenes_ordenados(
    items: Sequence[Item],
    etiquetas: Sequence[Etiqueta],
) -> list[dict[str, Any]]:
    """Extrae exámenes con sus etiquetas de pasada 1 ordenados por `(fecha, doc_id)`."""
    items_por_id = {it.id: it for it in items}
    primera: list[Etiqueta] = []
    vistos: set[str] = set()
    for et in etiquetas:
        if et.pasada != 1 or et.item_id in vistos:
            continue
        vistos.add(et.item_id)
        primera.append(et)

    examenes_map: dict[str, dict[str, Any]] = {}
    for et in primera:
        it = items_por_id.get(et.item_id)
        if it is not None and it.padre_id:
            continue
        doc_id, tipo_doc, fecha, parcial = _doc_y_tipo_de_etiqueta(et, items_por_id)
        if tipo_doc != "examen":
            continue
        if not fecha:
            m_f = _RE_FECHA.search(doc_id)
            fecha = m_f.group(1) if m_f else ""
        entrada = examenes_map.setdefault(
            doc_id,
            {"doc_id": doc_id, "fecha": fecha, "parcial": parcial, "etiquetas": []},
        )
        if not entrada["fecha"] and fecha:
            entrada["fecha"] = fecha
        if not entrada["parcial"] and parcial:
            entrada["parcial"] = parcial
        entrada["etiquetas"].append(et)

    sin_fecha = [d for d, info in examenes_map.items() if not info["fecha"]]
    if sin_fecha:
        raise ValueError(
            f"Exámenes sin fecha parseable (AAAA-MM-DD) para orden temporal: {sorted(sin_fecha)}"
        )

    return sorted(examenes_map.values(), key=lambda ex: (ex["fecha"], ex["doc_id"]))


def _puntuar_prediccion(
    p_arq: Mapping[str, float],
    mu_unidades: Mapping[str, float],
    arqs_observados: Sequence[str],
    unidades: Mapping[str, Sequence[str]],
    *,
    eps: float = _RECORTES_LOG_DEFECTO,
) -> dict[str, Any]:
    """Calcula Brier de presencia, log score con recorte `[eps, 1-eps]` y MAE por unidad."""
    k_lista = list(p_arq)
    obs_set = set(arqs_observados)
    briers: list[float] = []
    logs: list[float] = []
    for k in k_lista:
        p = float(p_arq[k])
        y = 1.0 if k in obs_set else 0.0
        briers.append((p - y) ** 2)
        pc = min(1.0 - eps, max(eps, p))
        logs.append(-(y * math.log(pc) + (1.0 - y) * math.log(1.0 - pc)))

    n_k = len(k_lista) or 1
    detalle_u: dict[str, dict[str, Any]] = {}
    aes: list[float] = []
    for nom_u, arqs_u in unidades.items():
        arqs_u_set = {str(a) for a in arqs_u}
        obs_n = sum(1 for a in arqs_observados if a in arqs_u_set)
        esp_n = float(mu_unidades.get(str(nom_u), 0.0))
        ae = abs(esp_n - float(obs_n))
        aes.append(ae)
        detalle_u[str(nom_u)] = {
            "esperadas": round(esp_n, 4),
            "observadas": obs_n,
            "error_absoluto": round(ae, 4),
        }

    res: dict[str, Any] = {
        "brier_arquetipos": round(sum(briers) / n_k, 6),
        "log_score": round(sum(logs) / n_k, 6),
    }
    if unidades:
        res["mae_preguntas_unidad"] = round(sum(aes) / len(aes), 4)
        res["error_absoluto_total_unidades"] = round(sum(aes), 4)
        res["detalle_unidades"] = detalle_u
    return res


def _predicciones_baselines(
    k_lista: Sequence[str],
    unidades: Mapping[str, Sequence[str]],
    prev_examenes: Sequence[Mapping[str, Any]],
    n_esp: float,
) -> dict[str, tuple[dict[str, float], dict[str, float]]]:
    """Construye `(p_arq, mu_unidades)` de uniforme, Laplace previa y último examen."""
    k_set = set(k_lista)
    n_k = max(1, len(k_lista))

    p_unif = {k: min(1.0, n_esp / n_k) for k in k_lista}
    mu_unif = {
        str(u): sum(n_esp / n_k for a in arqs if str(a) in k_set)
        for u, arqs in unidades.items()
    }

    conteo_prev: Counter[str] = Counter()
    for ex in prev_examenes:
        for et in ex["etiquetas"]:
            if et.arquetipo in k_set:
                conteo_prev[et.arquetipo] += 1
    tot_prev = sum(conteo_prev.values())
    theta_lap = {k: (conteo_prev[k] + 1.0) / (tot_prev + n_k) for k in k_lista}
    p_lap = {k: min(1.0, n_esp * theta_lap[k]) for k in k_lista}
    mu_lap = {
        str(u): sum(n_esp * theta_lap[str(a)] for a in arqs if str(a) in k_set)
        for u, arqs in unidades.items()
    }

    ult_ex = prev_examenes[-1]
    conteo_ult = Counter(et.arquetipo for et in ult_ex["etiquetas"] if et.arquetipo in k_set)
    p_ult = {k: 1.0 if conteo_ult.get(k, 0) > 0 else 0.0 for k in k_lista}
    mu_ult = {
        str(u): float(sum(conteo_ult.get(str(a), 0) for a in arqs if str(a) in k_set))
        for u, arqs in unidades.items()
    }
    return {
        "uniforme": (p_unif, mu_unif),
        "frecuencia_laplace": (p_lap, mu_lap),
        "ultimo_examen": (p_ult, mu_ult),
    }


def _resumir_con_bootstrap(
    filas_examen: Sequence[Mapping[str, Any]],
    metricas: Sequence[str],
    *,
    n_remuestras: int,
    semilla: int,
    usar_numpy: bool | None,
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Resume promedios con IC bootstrap BCa sobre exámenes objetivo y diferencias."""
    n_eval = len(filas_examen)
    resumen: dict[str, dict[str, Any]] = {}
    for idx_p, pred in enumerate(_PREDICTORES):
        res_p: dict[str, Any] = {}
        for idx_m, met in enumerate(metricas):
            vals = [float(f["metricas"][pred][met]) for f in filas_examen]
            ic = bootstrap_bca(
                vals,
                estadistico="media",
                nivel=0.95,
                n_remuestras=n_remuestras,
                semilla=semilla + 100 * idx_p + idx_m,
                usar_numpy=usar_numpy,
            )
            res_p[met] = {
                "n": ic["n"],
                "media": round(float(ic["estimador"]), 6),
                "ic_bootstrap": [round(float(v), 6) for v in ic["ic"]],
                "exploratorio": bool(ic["exploratorio"]),
            }
        resumen[pred] = res_p

    comparacion: dict[str, dict[str, Any]] = {}
    no_gana_a: list[dict[str, Any]] = []
    for idx_b, base_nom in enumerate(_BASELINES):
        comp_b: dict[str, Any] = {}
        for idx_m, met in enumerate(metricas):
            difs = [
                float(f["metricas"][base_nom][met]) - float(f["metricas"]["modelo"][met])
                for f in filas_examen
            ]
            ic_dif = bootstrap_bca(
                difs,
                estadistico="media",
                nivel=0.95,
                n_remuestras=n_remuestras,
                semilla=semilla + 1000 + 100 * idx_b + idx_m,
                usar_numpy=usar_numpy,
            )
            media_dif = round(float(ic_dif["estimador"]), 6)
            gana = media_dif > 0.0
            comp_b[met] = {
                "n": n_eval,
                "mejora_media": media_dif,
                "ic_bootstrap": [round(float(v), 6) for v in ic_dif["ic"]],
                "modelo_gana": gana,
                "exploratorio": n_eval < 10,
            }
            if not gana:
                no_gana_a.append(
                    {
                        "baseline": base_nom,
                        "metrica": met,
                        "modelo_media": resumen["modelo"][met]["media"],
                        "baseline_media": resumen[base_nom][met]["media"],
                        "mejora_media": media_dif,
                    }
                )
        comparacion[base_nom] = comp_b
    return resumen, comparacion, no_gana_a


def backtesting_materia(
    materia: str,
    *,
    raiz_trabajo: Path | None = None,
    semilla: int | None = None,
    n_simulaciones: int = 10_000,
    n_rejilla: int = 2_000,
    n_remuestras: int = 10_000,
    usar_numpy: bool | None = None,
    respetar_restricciones_fuera_objetivo: bool = False,
    escribir_salida: bool = True,
) -> dict[str, Any]:
    """Ejecuta backtesting temporal sin fuga sobre los exámenes reales de `materia`."""
    base = (raiz_trabajo or Path("trabajo")) / materia
    cfg_materia = leer_config_materia(base)
    arquetipos_cfg = cfg_materia.get("arquetipos") or {}
    if not arquetipos_cfg:
        raise ValueError(f"{base / 'materia.toml'} no define [arquetipos].")
    k_lista = list(arquetipos_cfg)
    k_set = set(k_lista)
    unidades = cfg_materia.get("unidades") or {}

    ruta_items = base / "03_items.jsonl"
    items = list(leer_jsonl(ruta_items, Item)) if ruta_items.is_file() else []
    etiquetas = leer_etiquetas(base / "05_etiquetas.csv")
    ruta_sim = base / "04_similitud.json"
    sim_cruda = json.loads(ruta_sim.read_text(encoding="utf-8")) if ruta_sim.is_file() else None
    sim_solo_tareas = (
        {"tareas_entre_si": sim_cruda.get("tareas_entre_si") or {}}
        if isinstance(sim_cruda, Mapping)
        else None
    )

    examenes = _extraer_examenes_ordenados(items, etiquetas)
    if len(examenes) < 3:
        raise ValueError(
            f"Se requieren al menos 3 exámenes con fecha para backtesting (hay {len(examenes)})."
        )

    preg_cfg = (cfg_materia.get("formato") or {}).get("preguntas") or {"4": 1.0}
    tot_w = sum(float(w) for w in preg_cfg.values()) or 1.0
    n_esp = sum(float(n_p) * float(w) for n_p, w in preg_cfg.items()) / tot_w

    sem_base = int(cfg_materia["modelo"]["semilla"] if semilla is None else semilla)
    parcial_cfg = str((cfg_materia.get("objetivo") or {}).get("parcial") or "").strip().lower()
    items_por_id = {it.id: it for it in items}

    filas_examen: list[dict[str, Any]] = []
    for idx in range(2, len(examenes)):
        ex_obj = examenes[idx]
        prev_ex = examenes[:idx]
        prev_docs = [ex["doc_id"] for ex in prev_ex]
        ex_excl = {ex["doc_id"] for ex in examenes[idx:]}

        ets_prev = [
            et for et in etiquetas if _doc_y_tipo_de_etiqueta(et, items_por_id)[0] not in ex_excl
        ]
        items_prev = [it for it in items if it.documento_id not in ex_excl]

        cfg_t = copy.deepcopy(cfg_materia)
        # Se despeja `semestre` fijo de la corrida objetivo para inferirlo desde la fecha histórica.
        cfg_t["semestre"] = ""
        cfg_t["objetivo"]["inicio_semestre"] = ""
        cfg_t["objetivo"]["parcial"] = ex_obj["parcial"] or cfg_materia["objetivo"]["parcial"]
        cfg_t["objetivo"]["fecha"] = ex_obj["fecha"]
        cfg_t["objetivo"]["molde"] = prev_docs
        cfg_t["objetivo"]["ya_examinado_este_semestre"] = []

        par_obj_low = str(ex_obj["parcial"] or "").strip().lower()
        rest_aplicadas = (
            respetar_restricciones_fuera_objetivo
            or not parcial_cfg
            or par_obj_low == parcial_cfg
        )
        if not rest_aplicadas:
            cfg_t["restricciones"] = {
                "obligatorios": [],
                "al_menos_uno_de": [],
                "a_lo_mas": {},
                "puntos": {},
            }

        cfg_modelo, _ = construir_cfg_desde_etiquetas(
            cfg_t, ets_prev, items=items_prev, similitud=sim_solo_tareas
        )
        res_m = corre(
            cfg_modelo,
            R=n_simulaciones,
            R_rejilla=n_rejilla,
            semilla=sem_base + idx,
            usar_numpy=usar_numpy,
            incluir_intervalos=False,
        )

        p_esp = {k: float(res_m["p_base"][k]) for k in k_lista}
        mu_mod = {
            str(u): sum(p_esp[str(a)] for a in arqs if str(a) in k_set)
            for u, arqs in unidades.items()
        }
        # U.10.7.1: con `max_por_arquetipo > 1` el Brier/log score usan la probabilidad de
        # aparecer al menos una vez; `p_base` (preguntas esperadas) solo alimenta el MAE por unidad.
        if res_m.get("p_al_menos_uno"):
            p_mod = {k: float(res_m["p_al_menos_uno"][k]) for k in k_lista}
        else:
            p_mod = p_esp
        preds: dict[str, tuple[dict[str, float], dict[str, float]]] = {
            "modelo": (p_mod, mu_mod),
            **_predicciones_baselines(k_lista, unidades, prev_ex, n_esp),
        }

        arqs_total = [et.arquetipo for et in ex_obj["etiquetas"]]
        arqs_alcance = [a for a in arqs_total if a in k_set]
        metricas_ex = {
            nom: _puntuar_prediccion(p_p, mu_p, arqs_alcance, unidades)
            for nom, (p_p, mu_p) in preds.items()
        }
        filas_examen.append(
            {
                "examen": ex_obj["doc_id"],
                "fecha": ex_obj["fecha"],
                "parcial": ex_obj["parcial"],
                "n_examenes_previos": len(prev_docs),
                "examenes_previos": prev_docs,
                "n_preguntas_examen": len(arqs_total),
                "n_en_alcance": len(arqs_alcance),
                "arquetipos_observados": arqs_alcance,
                "restricciones_aplicadas": rest_aplicadas,
                "metricas": metricas_ex,
            }
        )

    metricas_activas = list(_METRICAS_BASE) + (list(_METRICAS_UNIDADES) if unidades else [])
    resumen, comparacion, no_gana_a = _resumir_con_bootstrap(
        filas_examen,
        metricas_activas,
        n_remuestras=n_remuestras,
        semilla=sem_base,
        usar_numpy=usar_numpy,
    )

    n_eval = len(filas_examen)
    salida: dict[str, Any] = {
        "materia": materia,
        "semilla": sem_base,
        "n_examenes_totales": len(examenes),
        "n_examenes_evaluados": n_eval,
        "n_arquetipos": len(k_lista),
        "n_unidades": len(unidades),
        "n_esperadas_formato": round(n_esp, 4),
        "exploratorio": n_eval < 10,
        "orientacion": "menor_es_mejor",
        "recorte_log_score": [_RECORTES_LOG_DEFECTO, 1.0 - _RECORTES_LOG_DEFECTO],
        "supuestos": [
            "Las tareas y notas de clase se conservan completas en todos los cortes bajo el "
            "supuesto del protocolo de repetición de problemarios entre semestres.",
            "Para cada examen objetivo desde el tercero se excluyen el examen objetivo y "
            "cualquier examen posterior, y no se filtran estadísticas futuras.",
        ],
        "examenes": filas_examen,
        "resumen": resumen,
        "comparacion_vs_baselines": comparacion,
        "modelo_no_gana_a": no_gana_a,
        "procedencia": construir_procedencia(
            base, ("materia.toml", "materia.json", "03_items.jsonl", "05_etiquetas.csv")
        ),
    }
    if escribir_salida:
        destino = base / "13_backtesting.json"
        destino.write_text(
            json.dumps(salida, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    return salida


__all__ = ["backtesting_materia"]
