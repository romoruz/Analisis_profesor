"""Armado optimizado de simulacros desde el banco verificado (paso 8 de PROTOCOLO.md).

Fuente: `legacy/estudio_parciales/cursos/sistemas_dinamicos_ii/src/05_armar_simulacros.py`
y `docs/METODOLOGIA_ESTADISTICA.md` §7-8 (banda de dificultad ±tol respecto al objetivo y
penalización por repetición de familia con desempate aleatorio reproducible).
"""
from __future__ import annotations

import itertools
import json
import math
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from analisis_profesor.banco import (
    EjercicioBanco,
    leer_banco,
    normalizar_nivel,
    verificar_banco,
)
from analisis_profesor.config import leer_config_materia
from analisis_profesor.dificultad import score_item
from analisis_profesor.esquemas import Item, leer_jsonl
from analisis_profesor.etiquetas import leer_etiquetas
from analisis_profesor.modelo import calcular_modelo, derivar_puntos_molde
from analisis_profesor.procedencia import construir_procedencia
from analisis_profesor.salida import escribir_entregables

try:
    import numpy as np
except ImportError:  # pragma: no cover - entorno sin numpy
    np = None  # type: ignore[assignment]


@dataclass
class _CandidatoArmado:
    ej: EjercicioBanco
    score: float


def _crear_rng_armado(semilla: int, *, usar_numpy: bool | None = None):
    if usar_numpy is not False and np is not None:
        return np.random.default_rng(semilla)
    return random.Random(semilla)


def _cargar_verificacion(
    materia: str,
    raiz_trabajo: Path | None,
    base: Path,
) -> dict:
    ruta_verif = base / "08_verificacion.json"
    if ruta_verif.is_file():
        return json.loads(ruta_verif.read_text(encoding="utf-8"))
    return verificar_banco(materia, raiz_trabajo=raiz_trabajo)


def _repartir_mayor_residuo(crudos: Sequence[float], resto: float, paso: float) -> list[float]:
    """Reparte `resto` en múltiplos de `paso` mediante el método del mayor residuo (Hamilton, 1792).

    Conserva exactamente la suma objetivo dentro de múltiplos de `paso` cuando `resto` es
    múltiplo exacto de `paso`.
    """
    n_libres = len(crudos)
    if n_libres == 0:
        return []
    if resto <= 0.0:
        return [0.0] * n_libres
    k_total = int(round(resto / paso))
    unidades = [max(0.0, float(v)) / paso for v in crudos]
    bases = [math.floor(u + 1e-12) for u in unidades]
    residuos = [max(0.0, u - b) for u, b in zip(unidades, bases, strict=True)]
    faltan = k_total - sum(bases)
    if faltan > 0:
        orden = sorted(range(n_libres), key=lambda i: (-residuos[i], i))
        for j in range(faltan):
            bases[orden[j % n_libres]] += 1
    while sum(bases) > k_total and any(b > 0 for b in bases):
        candidatos = [i for i, b in enumerate(bases) if b > 0]
        idx_min = min(candidatos, key=lambda i: (residuos[i], -i))
        bases[idx_min] -= 1
    return [round(b * paso, 2) for b in bases]


def detectar_paso_puntos(
    total_molde: float | None,
    *,
    puntos_molde: Mapping[str, object] | None = None,
    puntos_formato: Sequence[float] = (),
    restricciones_puntos: Mapping[str, float] | None = None,
) -> float | None:
    """Determina si el armado redondea a enteros (`1.0`), múltiplos de 5 (`5.0`) o decimales."""
    rest = {str(k): float(v) for k, v in (restricciones_puntos or {}).items()}
    if any(abs(float(x) - round(float(x))) > 1e-6 for x in puntos_formato):
        return None
    if any(abs(v - round(v)) > 1e-6 for v in rest.values()):
        return None
    pm = puntos_molde or {}
    todos_enteros = pm.get("todos_enteros")
    if todos_enteros is False:
        return None
    med_raw = pm.get("por_arquetipo")
    med_vals = [float(v) for v in med_raw.values()] if isinstance(med_raw, Mapping) else []
    if todos_enteros is None and any(abs(v - round(v)) > 1e-6 for v in med_vals):
        return None

    if total_molde is not None and total_molde > 0:
        total_obj = float(total_molde)
    elif puntos_formato:
        total_obj = float(sum(puntos_formato))
    elif rest:
        total_obj = 100.0 if max(rest.values()) > 10.0 else 10.0
    else:
        return None

    if abs(total_obj - round(total_obj)) > 1e-6:
        return None
    if todos_enteros is None and total_obj < 20.0:
        return None

    rest_mult5 = all(abs(v / 5.0 - round(v / 5.0)) <= 1e-6 for v in rest.values())
    total_mult5 = abs(total_obj / 5.0 - round(total_obj / 5.0)) <= 1e-6
    if pm.get("todos_multiplos_5") is True and rest_mult5 and total_mult5:
        return 5.0
    return 1.0


def asignar_puntos_examen(
    arquetipos: Sequence[str],
    *,
    restricciones_puntos: Mapping[str, float] | None = None,
    puntos_formato: Sequence[float] = (),
    mediana_por_arquetipo: Mapping[str, float] | None = None,
    total_molde: float | None = None,
    paso: float | None = None,
) -> list[float]:
    """Asigna puntos respetando restricciones, medianas y opcionalmente mayor residuo (`paso`).

    Cuando `paso` es `1.0` o `5.0`, redondea los huecos libres con el método del mayor residuo
    (Hamilton, 1792) conservando el total objetivo y `restricciones_puntos`.
    """
    n = len(arquetipos)
    if n == 0:
        return []
    rest = {str(k): float(v) for k, v in (restricciones_puntos or {}).items()}
    med = {str(k): float(v) for k, v in (mediana_por_arquetipo or {}).items() if float(v) > 0}
    if not rest and len(puntos_formato) == n:
        return [round(float(x), 2) for x in puntos_formato]

    if total_molde is not None and total_molde > 0:
        total_obj = float(total_molde)
    elif puntos_formato:
        total_obj = float(sum(puntos_formato))
    elif rest:
        total_obj = 100.0 if max(rest.values()) > 10.0 else 10.0
    else:
        total_obj = 10.0

    pts = [float(rest[k]) if k in rest else 0.0 for k in arquetipos]
    libres = [i for i, k in enumerate(arquetipos) if k not in rest]
    if not libres:
        return [round(v, 2) for v in pts]

    suma_fijas = sum(pts[i] for i in range(n) if i not in libres)
    resto = max(0.0, total_obj - suma_fijas)

    meds_presentes = [med[arquetipos[i]] for i in libres if arquetipos[i] in med]
    if meds_presentes:
        media_def = sum(meds_presentes) / len(meds_presentes)
        pesos = [med.get(arquetipos[i], media_def) for i in libres]
    else:
        pesos = [1.0] * len(libres)

    suma_pesos = sum(pesos)
    crudos = (
        [resto * (w / suma_pesos) for w in pesos]
        if suma_pesos > 0
        else [0.0] * len(libres)
    )

    paso_ef = paso
    if (
        paso_ef is not None
        and paso_ef > 0
        and (
            abs(resto / paso_ef - round(resto / paso_ef)) > 1e-6
            or resto + 1e-6 < paso_ef * len(libres)
        )
    ):
        paso_ef = (
            1.0
            if abs(resto - round(resto)) <= 1e-6 and resto + 1e-6 >= len(libres)
            else None
        )

    pts_red = [round(v, 2) for v in pts]
    if paso_ef is not None and paso_ef > 0:
        asignados = _repartir_mayor_residuo(crudos, resto, paso_ef)
        for idx_l, val_r in zip(libres, asignados, strict=True):
            pts_red[idx_l] = val_r
        return pts_red

    asignados_libres = [round(val, 2) for val in crudos[:-1]]
    for idx_l, val_r in zip(libres[:-1], asignados_libres, strict=True):
        pts_red[idx_l] = val_r
    pts_red[libres[-1]] = round(max(0.0, resto - sum(asignados_libres)), 2)
    return pts_red


def cargar_puntos_molde_respaldo(
    base: Path, mod: Mapping, cfg_materia: Mapping
) -> dict:
    """Obtiene los puntos del molde desde `07_modelo.json` o `03_items.jsonl`."""
    puntos_molde = mod.get("parametros_derivados", {}).get("puntos_molde")
    if isinstance(puntos_molde, dict) and (
        puntos_molde.get("por_arquetipo") or puntos_molde.get("total")
    ):
        return puntos_molde
    ruta_items = base / "03_items.jsonl"
    ruta_etiq = base / "05_etiquetas.csv"
    if not ruta_items.is_file() or not ruta_etiq.is_file():
        return {}
    items = list(leer_jsonl(ruta_items, Item))
    etiquetas = leer_etiquetas(ruta_etiq)
    molde_docs = [m for m in cfg_materia.get("objetivo", {}).get("molde", []) if m]
    return derivar_puntos_molde(items, etiquetas, molde_docs, cfg_materia.get("arquetipos", {}))


def _calcular_meta_dificultad(
    cfg_materia: Mapping,
    dif: Mapping,
    objetivos: Mapping[str, float],
    n_preguntas_defecto: int,
) -> float:
    totales = dif.get("dificultad_total_examen", {})
    molde_ids = list(cfg_materia.get("objetivo", {}).get("molde", []))
    valores = [float(totales[m]) for m in molde_ids if m in totales]
    if not valores:
        valores = [float(v) for v in totales.values()]
    if valores:
        return sum(valores) / len(valores)
    if objetivos:
        return (sum(objetivos.values()) / len(objetivos)) * max(1, n_preguntas_defecto)
    return 0.0


def _seleccionar_pool_pregunta(
    cands: Sequence[_CandidatoArmado],
    arquetipo: str,
    nivel: str,
    objetivo_k: float,
    usados: set[str],
    tolerancia: float,
    num_simulacro: int,
) -> tuple[list[_CandidatoArmado], str | None, str | None]:
    niv_norm = normalizar_nivel(nivel)
    estricto = [
        c
        for c in cands
        if c.ej.arquetipo == arquetipo
        and normalizar_nivel(c.ej.nivel) == niv_norm
        and c.ej.id not in usados
        and abs(c.score - objetivo_k) <= tolerancia
    ]
    if estricto:
        return estricto, None, None

    aviso = (
        f"simulacro {num_simulacro}, arquetipo {arquetipo} nivel {nivel}: "
        "se relajó el filtro"
    )
    sin_nivel = [
        c
        for c in cands
        if c.ej.arquetipo == arquetipo
        and c.ej.id not in usados
        and abs(c.score - objetivo_k) <= tolerancia
    ]
    if sin_nivel:
        return sin_nivel, f"{aviso} (sin nivel)", "nivel"

    sin_banda = [c for c in cands if c.ej.arquetipo == arquetipo and c.ej.id not in usados]
    if sin_banda:
        return sin_banda, f"{aviso} (sin nivel ni banda)", "nivel_y_banda"

    mismo_arq = [c for c in cands if c.ej.arquetipo == arquetipo]
    if mismo_arq:
        return mismo_arq, f"{aviso} (reutilizado)", "reutilizado"
    raise ValueError(f"No hay ejercicios verificados disponibles para el arquetipo {arquetipo!r}")


def armar_simulacros(
    materia: str,
    raiz_trabajo: Path | None = None,
    *,
    n_simulacros: int = 5,
    semilla: int = 2026,
    tolerancia: float = 1.0,
    usar_numpy: bool | None = None,
    compilar_pdf: bool = True,
) -> dict:
    """Selecciona `n_simulacros` del banco verificado y genera entregables."""
    base = (raiz_trabajo or Path("trabajo")) / materia
    cfg_materia = leer_config_materia(base)

    ruta_dif = base / "06_dificultad.json"
    if not ruta_dif.is_file():
        raise FileNotFoundError(f"Falta {ruta_dif}; ejecuta antes `dificultad`.")
    dif = json.loads(ruta_dif.read_text(encoding="utf-8"))

    ruta_mod = base / "07_modelo.json"
    if not ruta_mod.is_file():
        raise FileNotFoundError(f"Falta {ruta_mod}; ejecuta antes `modelo`.")
    mod = json.loads(ruta_mod.read_text(encoding="utf-8"))

    verif = _cargar_verificacion(materia, raiz_trabajo, base)
    ids_ok = {r["id"] for r in verif.get("resultados", []) if r.get("verificado")}

    ejercicios = leer_banco(base / "08_banco.md")
    ejercicios_por_id = {ej.id: ej for ej in ejercicios}

    rasgos_cfg = cfg_materia["rasgos"]
    cands: list[_CandidatoArmado] = []
    for ej in ejercicios:
        if ej.id in ids_ok:
            cands.append(_CandidatoArmado(ej=ej, score=round(score_item(ej.rasgos, rasgos_cfg), 2)))
    if not cands:
        raise ValueError(f"No hay ejercicios verificados en {base / '08_banco.md'}")

    objetivos = {k: float(v["objetivo"]) for k, v in dif.get("objetivo", {}).items()}
    sorteos = list(mod.get("sorteos", []))
    if len(sorteos) != n_simulacros:
        if (base / "05_etiquetas.csv").is_file() and (
            n_simulacros > len(sorteos) or mod.get("sorteos") is None
        ):
            mod = calcular_modelo(
                materia,
                raiz_trabajo=raiz_trabajo,
                n_sorteos=n_simulacros,
                usar_numpy=usar_numpy,
            )
            sorteos = list(mod["sorteos"])
        else:
            sorteos = sorteos[:n_simulacros]

    n_preg_ref = len(sorteos[0]["preguntas"]) if sorteos else 4
    meta = _calcular_meta_dificultad(cfg_materia, dif, objetivos, n_preg_ref)

    puntos_cfg = [float(x) for x in cfg_materia["formato"].get("puntos_por_pregunta", [])]
    rest_puntos = {
        str(k): float(v)
        for k, v in (cfg_materia.get("restricciones", {}).get("puntos") or {}).items()
    }
    puntos_molde = cargar_puntos_molde_respaldo(base, mod, cfg_materia)
    mediana_por_arq = puntos_molde.get("por_arquetipo") or {}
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
    rng = _crear_rng_armado(semilla, usar_numpy=usar_numpy)
    usados: set[str] = set()
    familias: set[str] = set()
    avisos: list[str] = []
    relajaciones_tipo: dict[str, int] = {"nivel": 0, "nivel_y_banda": 0, "reutilizado": 0}
    n_huecos_totales = 0
    examenes: list[dict] = []

    for num, sorteo in enumerate(sorteos, 1):
        opciones: list[list[_CandidatoArmado]] = []
        for q in sorteo["preguntas"]:
            n_huecos_totales += 1
            k = str(q["arquetipo"])
            niv = str(q.get("nivel", ""))
            obj_k = objetivos.get(k, 0.0)
            pool, aviso, tipo_rel = _seleccionar_pool_pregunta(
                cands, k, niv, obj_k, usados, tolerancia, num
            )
            if aviso:
                avisos.append(aviso)
            if tipo_rel:
                relajaciones_tipo[tipo_rel] = relajaciones_tipo.get(tipo_rel, 0) + 1
            opciones.append(pool)

        mejor: tuple[_CandidatoArmado, ...] | None = None
        mejor_costo = float("inf")
        for combo in itertools.product(*opciones):
            if len({c.ej.id for c in combo}) < len(combo):
                continue
            tot = sum(c.score for c in combo)
            pen_fam = 0.5 * sum(c.ej.familia_efectiva in familias for c in combo)
            ruido = float(rng.uniform(0.0, 0.3))
            costo = abs(tot - meta) + pen_fam + ruido
            if costo < mejor_costo:
                mejor = combo
                mejor_costo = costo

        if mejor is None:
            raise RuntimeError(
                f"No fue posible combinar ejercicios sin repetición para el simulacro {num}."
            )

        for cand in mejor:
            usados.add(cand.ej.id)
            familias.add(cand.ej.familia_efectiva)

        pts_lista = asignar_puntos_examen(
            [cand.ej.arquetipo for cand in mejor],
            restricciones_puntos=rest_puntos,
            puntos_formato=puntos_cfg,
            mediana_por_arquetipo=mediana_por_arq,
            total_molde=total_molde,
            paso=paso_puntos,
        )

        preguntas_out: list[dict] = []
        for idx, cand in enumerate(mejor):
            obj_k = objetivos.get(cand.ej.arquetipo, 0.0)
            pts = pts_lista[idx]
            preguntas_out.append(
                {
                    "id": cand.ej.id,
                    "banco_id": cand.ej.id,
                    "arq": cand.ej.arquetipo,
                    "arquetipo": cand.ej.arquetipo,
                    "nivel": cand.ej.nivel,
                    "puntos": pts,
                    "score": cand.score,
                    "dificultad": cand.score,
                    "objetivo": obj_k,
                    "verificado": True,
                    "tex": cand.ej.enunciado,
                }
            )

        examenes.append(
            {
                "numero": num,
                "semilla": semilla,
                "minutos": int(sorteo["minutos"]),
                "puntos_total": round(sum(q["puntos"] for q in preguntas_out), 2),
                "dificultad_total": round(sum(c.score for c in mejor), 2),
                "preguntas": preguntas_out,
            }
        )

    n_relajados = len(avisos)
    salida = {
        "materia": materia,
        "semilla": semilla,
        "meta_dificultad_total": round(meta, 2),
        "tolerancia": tolerancia,
        "n_candidatos_verificados": len(cands),
        "n_huecos_totales": n_huecos_totales,
        "n_huecos_relajados": n_relajados,
        "n_huecos_nivel_relajado": relajaciones_tipo["nivel"] + relajaciones_tipo["nivel_y_banda"],
        "relajaciones_por_tipo": relajaciones_tipo,
        "avisos_relajacion": avisos,
        "examenes": examenes,
        "procedencia": construir_procedencia(
            base,
            (
                "materia.toml",
                "materia.json",
                "06_dificultad.json",
                "07_modelo.json",
                "08_banco.md",
                "08_verificacion.json",
            ),
        ),
    }
    (base / "simulacros.json").write_text(
        json.dumps(salida, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    entregables = escribir_entregables(
        cfg_materia,
        salida,
        ejercicios_por_id,
        base / "entregables",
        compilar_pdf=compilar_pdf,
    )
    salida["entregables"] = entregables
    return salida


__all__ = ["armar_simulacros", "asignar_puntos_examen", "detectar_paso_puntos"]
