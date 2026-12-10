"""Chequeos predictivos posteriores del modelo (4.5).

Compara cada examen del molde (lo observado) con la distribución simulada por el modelo:
número de preguntas, minutos totales y mezcla de reciclaje (fracción de preguntas por `nivel`:
casi copia, adaptación, nueva). Para cada medida reporta el percentil de lo observado dentro
de las `n` simulaciones y avisa si cae fuera de [5, 95].

Fuente: `docs/METODOLOGIA_ESTADISTICA.md` §5 ("chequeos predictivos posteriores", Gelman et al.,
*Bayesian Data Analysis*, cap. 6). Solo librería estándar, sin dependencias.
"""
from __future__ import annotations

import bisect
import random
from collections.abc import Mapping, Sequence

PERCENTIL_BAJO = 5.0
PERCENTIL_ALTO = 95.0


def percentil_medio(ordenados: Sequence[float], x: float) -> float:
    """Percentil (0-100) de `x` en una muestra ordenada, con rango medio para los empates.

    `100 * (#{s < x} + 0.5 * #{s == x}) / n`. Con `x` igual a un valor constante de la muestra
    da 50; fuera del rango simulado da 0 o 100.
    """
    n = len(ordenados)
    if n == 0:
        raise ValueError("La muestra simulada está vacía.")
    menores = bisect.bisect_left(ordenados, x)
    hasta = bisect.bisect_right(ordenados, x)
    return 100.0 * (menores + 0.5 * (hasta - menores)) / n


def _medida(observado: float, ordenados: Sequence[float]) -> dict:
    pct = percentil_medio(ordenados, observado)
    return {
        "observado": round(float(observado), 4),
        "percentil": round(pct, 1),
        "n": len(ordenados),
        "fuera_5_95": not (PERCENTIL_BAJO <= pct <= PERCENTIL_ALTO),
    }


def simular_fracciones_nivel(
    longitudes: Sequence[int],
    niveles_probs: Mapping[str, float],
    semilla: int,
) -> dict[str, list[float]]:
    """Fracción de preguntas por nivel en cada examen simulado (multinomial por examen)."""
    rng = random.Random(semilla)
    nombres = list(niveles_probs)
    pesos = [float(niveles_probs[n]) for n in nombres]
    fracs: dict[str, list[float]] = {n: [] for n in nombres}
    for q in longitudes:
        cuenta = dict.fromkeys(nombres, 0)
        for nv in rng.choices(nombres, weights=pesos, k=q):
            cuenta[nv] += 1
        for nv in nombres:
            fracs[nv].append(cuenta[nv] / q if q else 0.0)
    return fracs


def chequeo_predictivo(
    examenes_simulados: Sequence[Sequence[str]],
    minutos_por_arquetipo: Mapping[str, float],
    observados: Mapping[str, Mapping],
    niveles_probs: Mapping[str, float],
    *,
    semilla: int,
) -> dict:
    """Percentil de cada examen del molde dentro de la distribución simulada.

    `observados[doc] = {"q": int, "minutos": float | None, "niveles": {nivel: n_preguntas}}`
    (las fracciones por nivel se calculan sobre las preguntas del examen que traen nivel).
    `examenes_simulados` son los exámenes aceptados por `corre` (listas de arquetipos).
    """
    n = len(examenes_simulados)
    if n == 0:
        return {"n_simulaciones": 0, "examenes": {}, "avisos": []}
    longitudes = [len(e) for e in examenes_simulados]
    q_ord = sorted(float(q) for q in longitudes)
    min_ord = sorted(sum(float(minutos_por_arquetipo.get(k, 0.0)) for k in e)
                     for e in examenes_simulados)
    fracs = simular_fracciones_nivel(longitudes, niveles_probs, semilla)
    fracs_ord = {nv: sorted(v) for nv, v in fracs.items()}

    examenes: dict[str, dict] = {}
    avisos: list[str] = []
    for doc, obs in sorted(observados.items()):
        q_obs = int(obs.get("q", 0))
        fila: dict = {"q": _medida(q_obs, q_ord)}
        min_obs = obs.get("minutos")
        if min_obs is not None and float(min_obs) > 0:
            fila["minutos"] = _medida(float(min_obs), min_ord)
        con_nivel = sum(int(v) for v in (obs.get("niveles") or {}).values())
        if con_nivel > 0:
            fila["niveles"] = {
                nv: _medida(int(obs["niveles"].get(nv, 0)) / con_nivel, fracs_ord[nv])
                for nv in niveles_probs
            }
        examenes[doc] = fila
        medidas: list[tuple[str, dict]] = [("número de preguntas", fila["q"])]
        if "minutos" in fila:
            medidas.append(("minutos", fila["minutos"]))
        for nv, med in (fila.get("niveles") or {}).items():
            medidas.append((f"fracción «{nv}»", med))
        for nombre, med in medidas:
            if med["fuera_5_95"]:
                avisos.append(
                    f"{doc}: {nombre} = {med['observado']:g} cae en el percentil "
                    f"{med['percentil']:g} de la distribución simulada (n = {n}), fuera de "
                    f"[{PERCENTIL_BAJO:g}, {PERCENTIL_ALTO:g}]: el modelo no reproduce bien "
                    "este aspecto del examen."
                )
    return {
        "n_simulaciones": n,
        "umbral_percentil": [PERCENTIL_BAJO, PERCENTIL_ALTO],
        "semilla_niveles": semilla,
        "nota": (
            "Con varias medidas por examen se espera que ~10 % caiga fuera de [5, 95] solo por "
            "azar: es una alerta descriptiva, no una prueba de bondad de ajuste."
        ),
        "examenes": examenes,
        "avisos": avisos,
    }


__all__ = ["chequeo_predictivo", "percentil_medio", "simular_fracciones_nivel"]
