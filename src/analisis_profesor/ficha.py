"""Generación determinista de `entregables/FICHA_TECNICA.md` desde los JSON del análisis."""
from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Any

from analisis_profesor.armado import cargar_puntos_molde_respaldo
from analisis_profesor.config import leer_config_materia
from analisis_profesor.esquemas import Etiqueta, Item, leer_jsonl
from analisis_profesor.etiquetas import leer_etiquetas
from analisis_profesor.modelo import calcular_esperadas_por_unidad
from analisis_profesor.plan import calcular_plan

VERSION_PROTOCOLO = 9


def _fmt_num(val: float) -> str:
    return f"{float(val):g}"


def _es_item_examen(et: Etiqueta, items_por_id: Mapping[str, Item]) -> bool:
    if it := items_por_id.get(et.item_id):
        return it.tipo_doc == "examen"
    doc_id, _, resto = et.item_id.partition(":")
    if resto.upper().startswith("Q") or re.match(r"^(?:P[1-9]\d*|final)(?:_|$)", doc_id, re.I):
        return True
    if re.match(r"^(?:T|B|Bloque_?)\d+$", doc_id, re.I):
        return False
    return bool(et.puntos is not None)


def _nivel_tipico_por_arquetipo(
    etiquetas: Sequence[Etiqueta], items_por_id: Mapping[str, Item]
) -> dict[str, str]:
    conteos: dict[str, Counter[str]] = {}
    for et in etiquetas:
        if et.pasada != 1 or not et.arquetipo or et.arquetipo == "-":
            continue
        if not _es_item_examen(et, items_por_id):
            continue
        if not et.nivel:
            continue
        niv = "adaptación" if et.nivel == "adaptacion" else et.nivel
        conteos.setdefault(et.arquetipo, Counter())[niv] += 1
    return {k: cnt.most_common(1)[0][0] for k, cnt in conteos.items() if cnt}


def _evidencia_por_arquetipo(
    etiquetas: Sequence[Etiqueta], items_por_id: Mapping[str, Item], *, limite: int = 5
) -> dict[str, list[str]]:
    examen_ids: dict[str, list[str]] = {}
    otros_ids: dict[str, list[str]] = {}
    vistos: set[str] = set()
    for et in etiquetas:
        if et.pasada != 1 or not et.arquetipo or et.arquetipo == "-" or et.item_id in vistos:
            continue
        vistos.add(et.item_id)
        destino = examen_ids if _es_item_examen(et, items_por_id) else otros_ids
        destino.setdefault(et.arquetipo, []).append(et.item_id)

    resultado: dict[str, list[str]] = {}
    for k in set(examen_ids) | set(otros_ids):
        combinados = examen_ids.get(k, []) + otros_ids.get(k, [])
        resultado[k] = combinados[:limite]
    return resultado


def _ejercicios_prioritarios(
    k_lista: Sequence[str],
    etiquetas: Sequence[Etiqueta],
    items_por_id: Mapping[str, Item],
    similitud: Mapping[str, Any] | None,
) -> dict[str, dict[str, list[str]]]:
    sim_examen = (similitud or {}).get("preguntas_examen") or {}
    umbral_copia = float((similitud or {}).get("umbral_copia", 0.5))
    p95_raw = ((similitud or {}).get("linea_base") or {}).get("p95")
    p95_base = float(p95_raw) if p95_raw is not None and float(p95_raw) > 0 else None

    max_sim_tarea: dict[str, float] = {}
    for info in sim_examen.values():
        if not isinstance(info, Mapping):
            continue
        for pareja in info.get("mas_parecidos") or ():
            if not isinstance(pareja, Sequence) or isinstance(pareja, str) or len(pareja) < 2:
                continue
            cand_id = str(pareja[0])
            sim_val = float(pareja[1])
            if sim_val > max_sim_tarea.get(cand_id, -1.0):
                max_sim_tarea[cand_id] = sim_val

    et_pasada1 = [
        et for et in etiquetas if et.pasada == 1 and et.arquetipo not in ("", "-")
    ]
    por_k: dict[str, list[Etiqueta]] = {k: [] for k in k_lista}
    for et in et_pasada1:
        if et.arquetipo in por_k:
            por_k[et.arquetipo].append(et)

    salida: dict[str, dict[str, list[str]]] = {}
    for k in k_lista:
        fuentes: list[str] = []
        casi_copias: list[str] = []
        adaptaciones: list[str] = []
        resto: list[str] = []
        vistos: set[str] = set()

        def _agregar(lista: list[str], item_id: str, vistos_k: set[str] = vistos) -> None:
            if item_id and item_id not in vistos_k:
                vistos_k.add(item_id)
                lista.append(item_id)

        ets_k = por_k.get(k, [])
        for et in ets_k:
            if _es_item_examen(et, items_por_id):
                f_id = et.fuente.strip()
                if f_id and f_id.lower() not in ("clase", "ninguna", "-"):
                    _agregar(fuentes, f_id)

        tareas_k = [et for et in ets_k if not _es_item_examen(et, items_por_id)]
        candidatos_sim: list[tuple[float, str, str]] = []
        for et in tareas_k:
            if et.item_id in max_sim_tarea:
                sim_val = max_sim_tarea[et.item_id]
                if sim_val > umbral_copia:
                    candidatos_sim.append((sim_val, "casi copia", et.item_id))
                elif p95_base is not None and sim_val > p95_base:
                    candidatos_sim.append((sim_val, "adaptación", et.item_id))
            elif et.nivel:
                niv = "adaptación" if et.nivel == "adaptacion" else et.nivel
                if niv in ("casi copia", "adaptación"):
                    candidatos_sim.append((0.0, niv, et.item_id))

        for _, niv, item_id in sorted(
            candidatos_sim, key=lambda par: (-par[0], par[2])
        ):
            if niv == "casi copia":
                _agregar(casi_copias, item_id)
            elif niv == "adaptación":
                _agregar(adaptaciones, item_id)

        for et in tareas_k:
            _agregar(resto, et.item_id)

        salida[k] = {
            "fuentes_examen": fuentes,
            "casi_copias": casi_copias,
            "adaptaciones": adaptaciones,
            "resto": resto,
        }
    return salida


def _formatear_lista_ids(ids: Sequence[str], *, limite: int = 8) -> str:
    if not ids:
        return "—"
    cortados = ids[:limite]
    txt = ", ".join(f"`{cid}`" for cid in cortados)
    return f"{txt}, ..." if len(ids) > limite else txt


def generar_ficha_tecnica(
    materia: str,
    raiz_trabajo: Path | None = None,
    *,
    fecha: str | None = None,
) -> Path:
    """Genera `trabajo/<materia>/entregables/FICHA_TECNICA.md` solo desde los JSON/entradas.

    Fuente: `docs/ROADMAP.md` §G.5, `PROTOCOLO.md` §9.1 y `plantillas/FICHA_TECNICA.md`.
    """
    base = (raiz_trabajo or Path("trabajo")) / materia
    ruta_mod = base / "07_modelo.json"
    ruta_dif = base / "06_dificultad.json"
    for req in (ruta_mod, ruta_dif):
        if not req.is_file():
            raise FileNotFoundError(f"Falta {req}; ejecuta antes el paso correspondiente.")

    ruta_plan = base / "11_plan.json"
    if not ruta_plan.is_file():
        calcular_plan(materia, raiz_trabajo=raiz_trabajo)

    cfg = leer_config_materia(base)
    mod = json.loads(ruta_mod.read_text(encoding="utf-8"))
    dif = json.loads(ruta_dif.read_text(encoding="utf-8"))
    plan = json.loads(ruta_plan.read_text(encoding="utf-8"))

    ruta_sim = base / "04_similitud.json"
    similitud = json.loads(ruta_sim.read_text(encoding="utf-8")) if ruta_sim.is_file() else None
    ruta_etiq = base / "05_etiquetas.csv"
    etiquetas = leer_etiquetas(ruta_etiq) if ruta_etiq.is_file() else []
    ruta_items = base / "03_items.jsonl"
    items_por_id = (
        {it.id: it for it in leer_jsonl(ruta_items, Item)} if ruta_items.is_file() else {}
    )

    nombre_mat = str(cfg.get("nombre") or materia)
    parcial = str(cfg.get("objetivo", {}).get("parcial") or "examen")
    fecha_txt = fecha or date.today().isoformat()
    n_molde = int(mod.get("n_examenes_molde", 0))
    expl_txt = "exploratorio" if mod.get("exploratorio", True) else "confirmatorio"
    n_sim = int(mod.get("n_simulaciones", 0))
    semilla = int(mod.get("semilla", 2026))

    lineas: list[str] = [
        f"# Ficha técnica: {nombre_mat}, {parcial}",
        "",
        (
            f"Generada el {fecha_txt} · protocolo v{VERSION_PROTOCOLO} · "
            f"{n_molde} exámenes molde · modelo {expl_txt}. "
            f"Las probabilidades salen de {n_sim} exámenes simulados "
            f"(semilla {semilla})."
        ),
        "",
        "## 1. Formato esperado del examen",
        "| Parte | Preguntas | Puntos | Minutos | Obligatorio |",
        "|---|---|---|---|---|",
    ]

    preg_keys = sorted(int(k) for k in cfg.get("formato", {}).get("preguntas", {"4": 1.0}))
    preg_txt = str(preg_keys[0]) if len(preg_keys) == 1 else f"{preg_keys[0]}–{preg_keys[-1]}"
    pts_total = plan.get("total_puntos_esperados")
    pts_txt = _fmt_num(pts_total) if pts_total is not None else "—"
    vent = mod.get("ventana_minutos") or []
    min_txt = (
        f"{_fmt_num(vent[0])}–{_fmt_num(vent[-1])}" if len(vent) >= 2 else "—"
    )
    rest = (
        mod.get("parametros_derivados", {}).get("restricciones")
        or cfg.get("restricciones")
        or {}
    )
    partes_ob: list[str] = []
    if rest.get("obligatorios"):
        obs_str = ", ".join(
            f"{k} ({_fmt_num(rest['puntos'][k])} pts)" if k in (rest.get("puntos") or {}) else k
            for k in rest["obligatorios"]
        )
        partes_ob.append(f"obligatorios: {obs_str}")
    if rest.get("al_menos_uno_de"):
        grps = "; ".join(", ".join(g) for g in rest["al_menos_uno_de"])
        partes_ob.append(f"al menos uno de: {grps}")
    if rest.get("a_lo_mas"):
        topes = "; ".join(f"{nom} <= {lim}" for nom, lim in rest["a_lo_mas"].items())
        partes_ob.append(f"a lo más: {topes}")
    ob_txt = "; ".join(partes_ob) if partes_ob else "—"
    lineas.append(f"| Examen completo | {preg_txt} | {pts_txt} | {min_txt} | {ob_txt} |")

    pts_total_cfg = cfg.get("formato", {}).get("puntos_total")
    mediana_molde = cargar_puntos_molde_respaldo(base, mod, cfg).get("total")
    if (
        pts_total_cfg is None
        and mediana_molde is not None
        and abs(float(mediana_molde) - 10.0) > 1e-6
        and abs(float(mediana_molde) - 100.0) > 1e-6
    ):
        lineas.extend(
            [
                "",
                (
                    f"> Aviso: los moldes suman {_fmt_num(float(mediana_molde))}; "
                    "¿hay preguntas optativas? Márcalas con `(optativa)` o fija "
                    "`formato.puntos_total` en `materia.toml`."
                ),
            ]
        )

    lineas.extend(
        [
            "",
            "## 2. Temas",
        ]
    )
    esp_unidades = mod.get("esperadas_por_unidad") or {}
    if not esp_unidades and cfg.get("unidades"):
        esp_unidades = calcular_esperadas_por_unidad(mod, cfg["unidades"])
    if esp_unidades:
        lineas.extend(
            [
                "### Preguntas esperadas por unidad",
                "| Unidad | Tipos | Preguntas esperadas | Intervalo 90 % |",
                "|---|---|---|---|",
            ]
        )
        for nom_u, info_u in esp_unidades.items():
            tipos_u = ", ".join(info_u.get("arquetipos", []))
            ic_u = (
                f"[{float(info_u['q05']):.3f}, {float(info_u['q95']):.3f}]"
                if "q05" in info_u and "q95" in info_u
                else "—"
            )
            lineas.append(
                f"| {nom_u} | {tipos_u} | {float(info_u['media']):.3f} | {ic_u} |"
            )
        lineas.extend(["", "### Por tema (arquetipo)"])

    lineas.extend(
        [
            (
                "| Tipo | Tema | p(sale) | Intervalo 90 % | Sensibilidad | Puntos esperados | "
                "Nivel típico | Dificultad media | Evidencia |"
            ),
            "|---|---|---|---|---|---|---|---|---|",
        ]
    )

    pts_por_k = {
        str(f["arquetipo"]): f["puntos_esperados"] for f in plan.get("filas", [])
    }
    niv_por_k = _nivel_tipico_por_arquetipo(etiquetas, items_por_id)
    evid_por_k = _evidencia_por_arquetipo(etiquetas, items_por_id)
    dif_obj = dif.get("objetivo") or {}
    p_base = mod.get("p_base") or {}
    p_q05 = mod.get("p_q05") or {}
    p_q95 = mod.get("p_q95") or {}
    p_min = mod.get("p_min") or {}
    p_max = mod.get("p_max") or {}
    nombres = mod.get("nombres") or {}
    k_lista = list(mod.get("K") or [])

    for k in sorted(k_lista, key=lambda x: (-float(p_base.get(x, 0.0)), x)):
        ic_txt = f"[{p_q05[k]:.3f}, {p_q95[k]:.3f}]" if k in p_q05 and k in p_q95 else "—"
        sens_txt = f"[{p_min[k]:.3f}, {p_max[k]:.3f}]" if k in p_min and k in p_max else "—"
        pts_k_txt = f"{float(pts_por_k[k]):.1f}" if k in pts_por_k else "—"
        niv_k = niv_por_k.get(k, "—")
        dif_k_txt = (
            _fmt_num(dif_obj[k]["objetivo"])
            if k in dif_obj and dif_obj[k].get("objetivo") is not None
            else "—"
        )
        ev_txt = _formatear_lista_ids(evid_por_k.get(k, []), limite=5)
        lineas.append(
            f"| {k} | {nombres.get(k, k)} | {float(p_base.get(k, 0.0)):.3f} | "
            f"{ic_txt} | {sens_txt} | {pts_k_txt} | {niv_k} | {dif_k_txt} | {ev_txt} |"
        )

    lineas.extend(
        [
            "",
            "## 3. Grupos (al menos una pregunta del grupo)",
        ]
    )
    p_grupos = mod.get("p_grupos") or {}
    if p_grupos:
        lineas.extend(
            [
                "| Grupo | Tipos | p(al menos una) | Intervalo 90 % |",
                "|---|---|---|---|",
            ]
        )
        for nom, info in p_grupos.items():
            tipos_txt = ", ".join(info.get("arquetipos", []))
            ic_g = (
                f"[{info['p_q05']:.3f}, {info['p_q95']:.3f}]"
                if "p_q05" in info and "p_q95" in info
                else "—"
            )
            lineas.append(
                f"| {nom} | {tipos_txt} | {float(info['p_base']):.3f} | {ic_g} |"
            )
    else:
        lineas.append("No hay grupos definidos en `materia.toml`.")

    lineas.extend(
        [
            "",
            "## 4. Exámenes más probables",
            "| Combinación de tipos | Frecuencia en la simulación |",
            "|---|---|",
        ]
    )
    for combo, freq in mod.get("combinaciones_top", []):
        lineas.append(f"| {', '.join(combo)} | {float(freq):.3f} |")

    lineas.extend(
        [
            "",
            "## 5. Plan de cobertura (qué estudiar primero)",
            (
                'Ordenado por puntos esperados por hora de estudio. "P(≥ 50 %)" es la fracción '
                "de exámenes simulados en los que los temas estudiados hasta esa fila suman al "
                "menos la mitad de los puntos."
            ),
            "",
            (
                "| Orden | Tipo | Horas | Horas acumuladas | % de puntos esperado acumulado | "
                "P(≥ 50 % de los puntos) |"
            ),
            "|---|---|---|---|---|---|",
        ]
    )
    for f_row in plan.get("filas", []):
        ic_row = f_row.get("ic_p_al_menos_50_pct")
        p50_txt = f"{float(f_row['p_al_menos_50_pct']):.4f}"
        if ic_row and len(ic_row) == 2:
            p50_txt = f"{p50_txt} [{float(ic_row[0]):.4f}, {float(ic_row[1]):.4f}]"
        lineas.append(
            f"| {f_row['orden']} | {f_row['arquetipo']} | {_fmt_num(f_row['horas'])} | "
            f"{_fmt_num(f_row['horas_acumuladas'])} | "
            f"{_fmt_num(f_row['pct_puntos_acumulado'])} % | {p50_txt} |"
        )

    sesiones_cal = (plan.get("calendario") or {}).get("sesiones") or []
    if sesiones_cal:
        lineas.extend(
            [
                "",
                "### Calendario de estudio (recuperación, repaso espaciado e intercalado)",
                "| Día | Estudio inicial | Recuperación sin solución | Intercalado |",
                "|---|---|---|---|",
            ]
        )
        for ses in sesiones_cal:
            est_ini = [
                str(a)
                for b in ses.get("bloques", [])
                if not b.get("sin_solucion")
                for a in b.get("arquetipos", [])
            ]
            rec_sin = [
                str(a)
                for b in ses.get("bloques", [])
                if b.get("sin_solucion")
                for a in b.get("arquetipos", [])
            ]
            est_txt = ", ".join(dict.fromkeys(est_ini)) if est_ini else "—"
            rec_txt = ", ".join(dict.fromkeys(rec_sin)) if rec_sin else "—"
            inter_txt = "Sí" if ses.get("intercalado") else "No"
            dia_lbl = f"{ses['dia']} ({ses['fecha']})" if ses.get("fecha") else str(ses["dia"])
            lineas.append(f"| {dia_lbl} | {est_txt} | {rec_txt} | {inter_txt} |")

    lineas.extend(
        [
            "",
            "## 6. Ejercicios prioritarios por tema",
        ]
    )
    prior = _ejercicios_prioritarios(k_lista, etiquetas, items_por_id, similitud)
    for k in k_lista:
        pk = prior[k]
        lineas.append(
            f"- **{k}:** fuentes de examen ({_formatear_lista_ids(pk['fuentes_examen'])}), "
            f"casi copias ({_formatear_lista_ids(pk['casi_copias'])}), "
            f"adaptaciones ({_formatear_lista_ids(pk['adaptaciones'])}), "
            f"resto ({_formatear_lista_ids(pk['resto'])})"
        )

    lineas.extend(
        [
            "",
            "## 7. Tu desempeño (si hay calificaciones)",
        ]
    )
    desemp = dif.get("desempeno_por_arquetipo")
    if desemp is None:
        desemp = (dif.get("contra_calificaciones") or {}).get("por_arquetipo") or []
    if desemp:
        lineas.extend(
            [
                "| Tipo | Puntos perdidos | De | % perdido |",
                "|---|---|---|---|",
            ]
        )
        for d_row in desemp:
            lineas.append(
                f"| {d_row['arquetipo']} | {_fmt_num(d_row['puntos_perdidos'])} | "
                f"{_fmt_num(d_row['de'])} | {_fmt_num(d_row['pct_perdido'])} |"
            )
    else:
        lineas.append("No hay calificaciones registradas.")

    destino = base / "entregables" / "FICHA_TECNICA.md"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    return destino


__all__ = ["generar_ficha_tecnica"]
