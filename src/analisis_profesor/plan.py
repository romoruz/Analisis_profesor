"""Plan de cobertura de estudio (`11_plan.json`) con evidencia cognitiva (G.4 + H.6)."""
from __future__ import annotations

import json
import math
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from analisis_profesor.armado import (
    asignar_puntos_examen,
    cargar_puntos_molde_respaldo,
    detectar_paso_puntos,
)
from analisis_profesor.config import leer_config_materia
from analisis_profesor.esquemas import Item, leer_jsonl
from analisis_profesor.estadistica import intervalo_jeffreys
from analisis_profesor.etiquetas import leer_etiquetas
from analisis_profesor.modelo import _crear_rng, construir_cfg_desde_etiquetas, simula
from analisis_profesor.procedencia import construir_procedencia


def _resolver_n_dias(
    n_arquetipos: int,
    horas_totales: float,
    *,
    dias: int | None = None,
    fecha_inicio: str = "",
    fecha_objetivo: str = "",
) -> int:
    """Determina determinísticamente el número de días del calendario (mínimo 3)."""
    if dias is not None:
        d = int(dias)
        if d < 3:
            raise ValueError(
                f"Se requieren al menos 3 días para repaso espaciado (>= 2 días), llegó dias={d}."
            )
        return d
    ini = fecha_inicio.strip()
    obj = fecha_objetivo.strip()
    if ini and obj:
        try:
            delta = (date.fromisoformat(obj) - date.fromisoformat(ini)).days
        except ValueError as exc:
            raise ValueError(f"Fechas inválidas en calendario: {ini!r} -> {obj!r}") from exc
        if delta >= 3:
            return delta
        raise ValueError(
            f"Entre fecha_inicio={ini} y objetivo.fecha={obj} hay {delta} días (< 3 requeridos)."
        )
    return max(6, min(14, max(n_arquetipos + 2, math.ceil(horas_totales / 2.0))))


def _dias_expanding_con_espaciado(d0: int, n_dias: int, d_fin: int) -> list[int]:
    """Genera secuencia `[d0, ..., d_fin]` con saltos crecientes ≥ 2 días."""
    dias = [d0]
    paso = 2
    actual = d0
    while True:
        siguiente = actual + paso
        if siguiente > d_fin - 2:
            break
        dias.append(siguiente)
        actual = siguiente
        paso += 2
    if d_fin not in dias:
        dias.append(d_fin)
    return dias


def _construir_calendario_evidencia(
    filas: Sequence[Mapping[str, Any]],
    horas_totales: float,
    *,
    dias: int | None = None,
    fecha_inicio: str = "",
    fecha_objetivo: str = "",
) -> dict[str, Any]:
    """Genera calendario diario con práctica de recuperación, repaso espaciado e intercalado.

    Fuente (H.6 / `docs/INVESTIGACION.md` §5): Dunlosky et al. (2013), *Improving Students'
    Learning With Effective Learning Techniques* (PSPI 14(1):4-58): práctica de recuperación
    diaria (`sin_solucion: true`, Roediger & Karpicke 2006), práctica distribuida con separación
    >= 2 días (Cepeda et al. 2006) e intercalado en las sesiones finales (Rohrer & Taylor 2007).
    """
    orden_k = [str(f["arquetipo"]) for f in filas]
    k_n = len(orden_k)
    n_dias = _resolver_n_dias(
        k_n,
        horas_totales,
        dias=dias,
        fecha_inicio=fecha_inicio,
        fecha_objetivo=fecha_objetivo,
    )

    fecha_base: date | None = None
    if fecha_inicio.strip():
        fecha_base = date.fromisoformat(fecha_inicio.strip())
    elif fecha_objetivo.strip():
        try:
            fecha_base = date.fromisoformat(fecha_objetivo.strip()) - timedelta(days=n_dias)
        except ValueError:
            fecha_base = None

    if k_n == 0:
        return {
            "dias": n_dias,
            "separacion_minima_dias": 2,
            "min_apariciones_tema": 0,
            "min_separacion_real": 0,
            "dias_con_practica_sin_solucion": 0,
            "sesiones": [],
        }

    n_inter = 1 if n_dias == 3 else min(max(2, n_dias // 3), max(1, n_dias - 2))
    d_tail_ini = n_dias - n_inter + 1

    intro_por_dia: dict[int, list[str]] = {d: [] for d in range(1, n_dias + 1)}
    apariciones: dict[str, list[int]] = {}

    if n_dias == 3 or k_n == 1:
        for k in orden_k:
            intro_por_dia[1].append(k)
            d_rep = n_dias
            if k_n == 1:
                dias_k = list(range(1, n_dias + 1, 2))
                if len(dias_k) < 2 and n_dias not in dias_k and n_dias - dias_k[-1] >= 2:
                    dias_k.append(n_dias)
                apariciones[k] = dias_k
            else:
                apariciones[k] = [1, d_rep]
    else:
        d_intro_max = max(2, min(k_n, n_dias - 2))
        for idx, k in enumerate(orden_k):
            d0 = 1 + (idx % d_intro_max)
            intro_por_dia[d0].append(k)
            # Último día de la cola [d_tail_ini..n_dias] con misma paridad que d0 (sep >= 2)
            cands_fin = [d for d in range(d_tail_ini, n_dias + 1) if (d - d0) % 2 == 0]
            d_fin = cands_fin[-1] if cands_fin else (n_dias - (n_dias - d0) % 2)
            apariciones[k] = _dias_expanding_con_espaciado(d0, n_dias, d_fin)

    # Garantiza que todo día 1..n_dias tenga recuperación con temas (respetando separación >= 2)
    temas_por_dia: dict[int, list[str]] = {d: [] for d in range(1, n_dias + 1)}
    for k in orden_k:
        for d in apariciones[k]:
            temas_por_dia[d].append(k)

    for d in range(1, n_dias + 1):
        if temas_por_dia[d]:
            continue
        for k in orden_k:
            ds_k = apariciones[k]
            if ds_k[0] < d and all(abs(d - x) >= 2 for x in ds_k):
                ds_k.append(d)
                ds_k.sort()
                temas_por_dia[d].append(k)
                break

    sesiones: list[dict[str, Any]] = []
    for d in range(1, n_dias + 1):
        intro_d = intro_por_dia[d]
        todos_d = temas_por_dia[d]
        repasos_d = [k for k in todos_d if k not in intro_d]
        es_tail = d >= d_tail_ini

        bloques: list[dict[str, Any]] = []
        if intro_d:
            bloques.append(
                {
                    "tipo": "estudio_inicial",
                    "arquetipos": intro_d,
                    "sin_solucion": False,
                    "descripcion": "Conceptos y ejemplos guiados del bloque.",
                }
            )
        if es_tail:
            bloques.append(
                {
                    "tipo": "practica_intercalada",
                    "arquetipos": todos_d,
                    "sin_solucion": True,
                    "intercalado": True,
                    "descripcion": "Problemas mezclados de varios tipos sin ver solución.",
                }
            )
        elif repasos_d or intro_d:
            lista_rec = repasos_d + [k for k in intro_d if k not in repasos_d]
            bloques.append(
                {
                    "tipo": "repaso_espaciado" if repasos_d else "practica_recuperacion",
                    "arquetipos": lista_rec,
                    "sin_solucion": True,
                    "intercalado": len(lista_rec) > 1,
                    "descripcion": "Práctica de recuperación a libro cerrado sin solución.",
                }
            )
        else:
            bloques.append(
                {
                    "tipo": "practica_recuperacion",
                    "arquetipos": [],
                    "sin_solucion": True,
                    "intercalado": False,
                    "descripcion": "Autoevaluación rápida sin solución de errores previos.",
                }
            )

        sesion: dict[str, Any] = {
            "dia": d,
            "intercalado": bool(es_tail and (len(todos_d) >= 2 or k_n < 2)),
            "bloques": bloques,
        }
        if fecha_base is not None:
            sesion["fecha"] = (fecha_base + timedelta(days=d - 1)).isoformat()
        sesiones.append(sesion)

    min_apariciones = min(len(ds) for ds in apariciones.values())
    seps = [d2 - d1 for ds in apariciones.values() for d1, d2 in zip(ds, ds[1:], strict=False)]
    min_sep = min(seps) if seps else 0
    dias_practica = sum(1 for s in sesiones if any(b["sin_solucion"] for b in s["bloques"]))

    return {
        "dias": n_dias,
        "separacion_minima_dias": 2,
        "min_apariciones_tema": min_apariciones,
        "min_separacion_real": min_sep,
        "dias_con_practica_sin_solucion": dias_practica,
        "dias_intercalados": [s["dia"] for s in sesiones if s["intercalado"]],
        "apariciones_por_tema": apariciones,
        "sesiones": sesiones,
    }


def _resolver_horas_estudio(
    arquetipos: Mapping[str, tuple[str, float] | Sequence[Any]],
    dificultad_por_arquetipo: Mapping[str, float],
    horas_config: Mapping[str, float] | None,
) -> dict[str, tuple[float, float, str]]:
    """Calcula `(horas, dificultad_media, origen)` por arquetipo.

    Fuente: `docs/ROADMAP.md` §G.4 (`[horas_estudio]` en `materia.toml`, o por defecto
    `1 + dificultad_media / 2`).
    """
    cfg_h = {str(k): float(v) for k, v in (horas_config or {}).items()}
    desconocidos = [k for k in cfg_h if k not in arquetipos]
    if desconocidos:
        raise ValueError(f"Arquetipos desconocidos en [horas_estudio]: {desconocidos}")
    salida: dict[str, tuple[float, float, str]] = {}
    for k in arquetipos:
        dif = float(dificultad_por_arquetipo.get(k, 0.0))
        if k in cfg_h:
            h = cfg_h[k]
            if h <= 0:
                raise ValueError(f"horas_estudio[{k!r}] debe ser > 0 (llegó {h})")
            salida[k] = (h, dif, "materia.toml")
        else:
            salida[k] = (max(0.1, 1.0 + dif / 2.0), dif, "defecto")
    return salida


def calcular_plan_desde_examenes(
    examenes_simulados: Sequence[Sequence[str]],
    *,
    arquetipos: Mapping[str, tuple[str, float] | Sequence[Any]],
    dificultad_por_arquetipo: Mapping[str, float] | None = None,
    horas_config: Mapping[str, float] | None = None,
    restricciones_puntos: Mapping[str, float] | None = None,
    puntos_formato: Sequence[float] = (),
    mediana_por_arquetipo: Mapping[str, float] | None = None,
    total_molde: float | None = None,
    paso_puntos: float | None = None,
    fraccion_perdida_por_arquetipo: Mapping[str, float] | None = None,
    ponderar_desempeno: bool = False,
    nivel_ic: float = 0.90,
    usar_scipy: bool | None = None,
    dias: int | None = None,
    fecha_inicio: str = "",
    fecha_objetivo: str = "",
) -> dict[str, Any]:
    """Calcula el plan voraz de cobertura sobre exámenes simulados.

    Fuente: `docs/ROADMAP.md` §G.4 y `plantillas/FICHA_TECNICA.md` §5: orden voraz
    descendente por puntos esperados por hora (`E[puntos_k] / horas_k`), acumulando
    el porcentaje esperado de puntos y `P(>= 50 % de los puntos)` sobre los `R`
    exámenes simulados, con intervalo creíble binomial de Jeffreys.
    """
    n_sim = len(examenes_simulados)
    if n_sim == 0:
        raise ValueError("Se requiere al menos un examen simulado para calcular el plan.")

    conteos = Counter(tuple(ex) for ex in examenes_simulados)
    combos_pts: list[tuple[int, float, dict[str, float]]] = []
    puntos_totales_arq: dict[str, float] = {str(k): 0.0 for k in arquetipos}
    suma_total_examenes = 0.0

    for combo, cnt in conteos.items():
        pts_lista = asignar_puntos_examen(
            list(combo),
            restricciones_puntos=restricciones_puntos,
            puntos_formato=puntos_formato,
            mediana_por_arquetipo=mediana_por_arquetipo,
            total_molde=total_molde,
            paso=paso_puntos,
        )
        pts_combo: dict[str, float] = {}
        for k_q, pts_q in zip(combo, pts_lista, strict=True):
            pts_combo[k_q] = pts_combo.get(k_q, 0.0) + float(pts_q)
            puntos_totales_arq[k_q] = puntos_totales_arq.get(k_q, 0.0) + cnt * float(pts_q)
        total_combo = sum(pts_lista)
        suma_total_examenes += cnt * total_combo
        combos_pts.append((cnt, total_combo, pts_combo))

    puntos_esp = {k: puntos_totales_arq[k] / n_sim for k in arquetipos}
    frac_perd = fraccion_perdida_por_arquetipo or {}
    if ponderar_desempeno:
        pts_efectivos = {
            k: puntos_esp[k] * (1.0 + max(0.0, float(frac_perd.get(k, 0.0))))
            for k in arquetipos
        }
    else:
        pts_efectivos = dict(puntos_esp)
    total_pts_esp = suma_total_examenes / n_sim
    total_pts_efectivos = sum(pts_efectivos.values())
    horas_info = _resolver_horas_estudio(
        arquetipos, dificultad_por_arquetipo or {}, horas_config
    )

    ordenados = sorted(
        arquetipos.keys(),
        key=lambda k: (
            -(pts_efectivos[k] / horas_info[k][0]),
            -pts_efectivos[k],
            k,
        ),
    )

    estudiados: set[str] = set()
    horas_acum = 0.0
    pts_esp_acum = 0.0
    filas: list[dict[str, Any]] = []
    for idx, k in enumerate(ordenados, start=1):
        estudiados.add(k)
        horas_k, dif_k, origen_h = horas_info[k]
        horas_acum += horas_k
        pts_k = pts_efectivos[k]
        pts_esp_acum += pts_k

        if total_pts_efectivos > 0:
            pct_acum = 100.0 if idx == len(ordenados) else round(
                100.0 * pts_esp_acum / total_pts_efectivos, 2
            )
        else:
            pct_acum = 0.0

        exitos_50 = sum(
            cnt
            for cnt, total_c, pts_c in combos_pts
            if total_c > 0
            and sum(pts_c.get(s, 0.0) for s in estudiados) >= 0.5 * total_c - 1e-9
        )
        p_50 = round(exitos_50 / n_sim, 4)
        ic_50 = [
            round(v, 4)
            for v in intervalo_jeffreys(
                exitos_50, n_sim, nivel=nivel_ic, usar_scipy=usar_scipy
            )["ic"]
        ]

        nombre_k = str(arquetipos[k][0]) if arquetipos[k] else str(k)
        filas.append(
            {
                "orden": idx,
                "arquetipo": k,
                "nombre": nombre_k,
                "horas": round(horas_k, 2),
                "horas_acumuladas": round(horas_acum, 2),
                "dificultad_media": round(dif_k, 2),
                "origen_horas": origen_h,
                "puntos_esperados": round(pts_k, 1),
                "puntos_por_hora": round(pts_k / horas_k, 4),
                "puntos_esperados_acumulados": round(pts_esp_acum, 2),
                "pct_puntos_acumulado": pct_acum,
                "p_al_menos_50_pct": p_50,
                "ic_p_al_menos_50_pct": ic_50,
            }
        )

    calendario = _construir_calendario_evidencia(
        filas,
        round(horas_acum, 2),
        dias=dias,
        fecha_inicio=fecha_inicio,
        fecha_objetivo=fecha_objetivo,
    )
    return {
        "n_simulaciones": n_sim,
        "nivel_ic": nivel_ic,
        "ponderado_por_desempeno": bool(ponderar_desempeno),
        "total_puntos_esperados": round(total_pts_esp, 2),
        "horas_totales": round(horas_acum, 2),
        "filas": filas,
        "calendario": calendario,
    }


def _reconstruir_cfg_modelo_desde_json(cfg_materia: Mapping, mod: Mapping) -> dict[str, Any]:
    deriv = mod.get("parametros_derivados")
    if not isinstance(deriv, Mapping) or "material" not in deriv:
        raise ValueError(
            "07_modelo.json no contiene `parametros_derivados` y falta `05_etiquetas.csv` "
            "para reconstruir los exámenes simulados."
        )
    arqs_cfg = cfg_materia.get("arquetipos") or {}
    if not arqs_cfg:
        nombres = mod.get("nombres") or {}
        mins = mod.get("minutos") or {}
        arqs_cfg = {k: (nombres.get(k, k), float(mins.get(k, 20.0))) for k in mod.get("K", [])}

    preg_cfg = cfg_materia.get("formato", {}).get("preguntas") or {"4": 1.0}
    n_dist = {int(k): float(v) for k, v in preg_cfg.items()}
    vent_raw = mod.get("ventana_minutos") or deriv.get("ventana") or [75.0, 100.0]
    modelo_cfg = cfg_materia.get("modelo", {})
    cfg_out: dict[str, Any] = {
        "arquetipos": {k: (v[0], float(v[1])) for k, v in arqs_cfg.items()},
        "material": {k: float(v) for k, v in deriv.get("material", {}).items()},
        "molde": {k: float(v) for k, v in deriv.get("molde", {}).items()},
        "pi_molde": tuple(float(x) for x in deriv.get("pi_molde", (1.0, 1.0))),
        "rotacion": list(deriv.get("rotacion", [])),
        "rho": float(modelo_cfg.get("rho", 0.6)),
        "demostracion": {
            "arquetipos": list(deriv.get("demostracion", {}).get("arquetipos", [])),
            "beta": tuple(float(x) for x in deriv.get("demostracion", {}).get("beta", (1.0, 1.0))),
        },
        "N": n_dist,
        "ventana": (float(vent_raw[0]), float(vent_raw[-1])),
        "beta": float(modelo_cfg.get("beta", 6.0)),
        "suavizado": float(modelo_cfg.get("suavizado", 0.3)),
    }
    if deriv.get("restricciones"):
        cfg_out["restricciones"] = deriv["restricciones"]
    if deriv.get("grupos"):
        cfg_out["grupos"] = deriv["grupos"]
    return cfg_out


def _extraer_fraccion_perdida(dif: Mapping[str, Any]) -> dict[str, float]:
    """Calcula la fracción de puntos perdidos por arquetipo desde `06_dificultad.json`.

    Fuente: especificación G.5 (`--ponderar-desempeno`): usa `puntos_perdidos / de`
    (o `pct_perdido / 100` si falta `de`) para ponderar `puntos_esperados` por
    `(1 + fraccion_perdida)` manteniendo `total_puntos_esperados` del examen real.
    """
    desemp = dif.get("desempeno_por_arquetipo")
    if desemp is None:
        desemp = (dif.get("contra_calificaciones") or {}).get("por_arquetipo") or []
    salida: dict[str, float] = {}
    for row in desemp:
        if not isinstance(row, Mapping):
            continue
        arq = str(row.get("arquetipo", ""))
        if not arq:
            continue
        de_val = float(row.get("de") or 0.0)
        if de_val > 0:
            salida[arq] = max(0.0, float(row.get("puntos_perdidos") or 0.0) / de_val)
        else:
            salida[arq] = max(0.0, float(row.get("pct_perdido") or 0.0) / 100.0)
    return salida


def calcular_plan(
    materia: str,
    raiz_trabajo: Path | None = None,
    *,
    ponderar_desempeno: bool = False,
    usar_numpy: bool | None = None,
    usar_scipy: bool | None = None,
    dias: int | None = None,
    fecha_inicio: str = "",
) -> dict[str, Any]:
    """Calcula y guarda `trabajo/<materia>/11_plan.json` desde modelo y dificultad.

    Fuente: `docs/ROADMAP.md` §G.4 y `plantillas/FICHA_TECNICA.md` §5.
    """
    base = (raiz_trabajo or Path("trabajo")) / materia
    ruta_mod = base / "07_modelo.json"
    if not ruta_mod.is_file():
        raise FileNotFoundError(f"Falta {ruta_mod}; ejecuta antes `modelo`.")

    cfg_materia = leer_config_materia(base)
    mod = json.loads(ruta_mod.read_text(encoding="utf-8"))

    ruta_dif = base / "06_dificultad.json"
    dif = json.loads(ruta_dif.read_text(encoding="utf-8")) if ruta_dif.is_file() else {}
    dificultad_por_arq = {
        str(k): float(v["objetivo"])
        for k, v in (dif.get("objetivo") or {}).items()
        if isinstance(v, Mapping) and v.get("objetivo") is not None
    }

    ruta_etiq = base / "05_etiquetas.csv"
    if ruta_etiq.is_file():
        etiquetas = leer_etiquetas(ruta_etiq)
        ruta_items = base / "03_items.jsonl"
        items = list(leer_jsonl(ruta_items, Item)) if ruta_items.is_file() else None
        ruta_sim = base / "04_similitud.json"
        similitud = json.loads(ruta_sim.read_text(encoding="utf-8")) if ruta_sim.is_file() else None
        cfg_modelo, _ = construir_cfg_desde_etiquetas(
            cfg_materia, etiquetas, items=items, similitud=similitud
        )
    else:
        cfg_modelo = _reconstruir_cfg_modelo_desde_json(cfg_materia, mod)

    semilla = int(mod.get("semilla", cfg_materia["modelo"]["semilla"]))
    n_sim = int(mod.get("n_simulaciones", 20_000))
    rng = _crear_rng(semilla, usar_numpy=usar_numpy)
    _, examenes_sim = simula(cfg_modelo, n_sim, rng, guardar=True)

    puntos_cfg = [float(x) for x in cfg_materia["formato"].get("puntos_por_pregunta", [])]
    rest_puntos = {
        str(k): float(v)
        for k, v in (cfg_materia.get("restricciones", {}).get("puntos") or {}).items()
    }
    puntos_molde = cargar_puntos_molde_respaldo(base, mod, cfg_materia)
    puntos_total_cfg = cfg_materia["formato"].get("puntos_total")
    total_molde = (
        float(puntos_total_cfg) if puntos_total_cfg is not None else puntos_molde.get("total")
    )
    paso_puntos = detectar_paso_puntos(
        total_molde,
        puntos_molde=puntos_molde,
        puntos_formato=puntos_cfg,
        restricciones_puntos=rest_puntos,
    )
    frac_perdida = _extraer_fraccion_perdida(dif) if ponderar_desempeno else {}

    arquetipos = cfg_materia.get("arquetipos") or cfg_modelo["arquetipos"]
    plan_res = calcular_plan_desde_examenes(
        examenes_sim,
        arquetipos=arquetipos,
        dificultad_por_arquetipo=dificultad_por_arq,
        horas_config=cfg_materia.get("horas_estudio"),
        restricciones_puntos=rest_puntos,
        puntos_formato=puntos_cfg,
        mediana_por_arquetipo=puntos_molde.get("por_arquetipo") or {},
        total_molde=total_molde,
        paso_puntos=paso_puntos,
        fraccion_perdida_por_arquetipo=frac_perdida,
        ponderar_desempeno=ponderar_desempeno,
        usar_scipy=usar_scipy,
        dias=dias,
        fecha_inicio=fecha_inicio,
        fecha_objetivo=str((cfg_materia.get("objetivo") or {}).get("fecha") or ""),
    )

    n_molde = int(mod.get("n_examenes_molde", 0))
    avisos: list[str] = []
    if ponderar_desempeno and not frac_perdida:
        avisos.append(
            "No hay calificaciones en 06_dificultad.json; "
            "--ponderar-desempeno no modifica el orden."
        )
    if not ruta_dif.is_file():
        avisos.append("Falta 06_dificultad.json; las horas por defecto usan dificultad_media=0.0.")
    else:
        horas_cfg = cfg_materia.get("horas_estudio") or {}
        sin_dif = [
            k for k in arquetipos if k not in horas_cfg and k not in dificultad_por_arq
        ]
        if sin_dif:
            avisos.append(
                f"Sin dificultad media en 06_dificultad.json para {sin_dif}; "
                "usan dificultad_media=0.0."
            )
    salida = {
        "materia": materia,
        "semilla": semilla,
        "n_examenes_molde": n_molde,
        "exploratorio": n_molde < 10,
        "avisos": avisos,
        **plan_res,
        "procedencia": construir_procedencia(
            base,
            (
                "materia.toml",
                "materia.json",
                "05_etiquetas.csv",
                "06_dificultad.json",
                "07_modelo.json",
            ),
        ),
    }
    (base / "11_plan.json").write_text(
        json.dumps(salida, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return salida


__all__ = ["calcular_plan", "calcular_plan_desde_examenes"]
