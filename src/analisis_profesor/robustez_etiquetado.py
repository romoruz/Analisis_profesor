"""Robustez del etiquetado (4.6): el modelo corrido con cada pasada de etiquetas.

La segunda pasada de `05_etiquetas.csv` (`pasada = 2`) es una repetición independiente del
etiquetado de algunos ítems. Se usa como perturbación realista: se arma un segundo conjunto de
etiquetas (pasada 2 donde existe, pasada 1 en el resto), se corre el modelo con la misma semilla
y se reporta cuánto cambian las probabilidades por arquetipo y por unidad. Solo librería estándar.
"""
from __future__ import annotations

import dataclasses
import math
from collections.abc import Callable, Mapping, Sequence

from analisis_profesor.esquemas import Etiqueta


def etiquetas_con_pasada(etiquetas: Sequence[Etiqueta], pasada: int) -> list[Etiqueta]:
    """Un conjunto de etiquetas (todas con `pasada = 1`) usando `pasada` donde exista.

    Para cada ítem se toma la etiqueta de la pasada pedida si existe y, si no, la de la pasada 1.
    """
    primera: dict[str, Etiqueta] = {}
    elegida: dict[str, Etiqueta] = {}
    orden: list[str] = []
    for et in etiquetas:
        if et.item_id not in primera and et.pasada == 1:
            primera[et.item_id] = et
            orden.append(et.item_id)
        if et.pasada == pasada and et.item_id not in elegida:
            elegida[et.item_id] = et
    return [
        dataclasses.replace(elegida.get(i, primera[i]), pasada=1) for i in orden
    ]


def ids_con_segunda_pasada(etiquetas: Sequence[Etiqueta]) -> set[str]:
    p1 = {et.item_id for et in etiquetas if et.pasada == 1}
    return {et.item_id for et in etiquetas if et.pasada == 2 and et.item_id in p1}


def robustez_etiquetado(
    etiquetas: Sequence[Etiqueta],
    p_pasada1: Mapping[str, float],
    unidades: Mapping[str, Sequence[str]],
    n_simulaciones: int,
    correr_pasada2: Callable[[list[Etiqueta]], Mapping[str, float]],
) -> dict:
    """Compara `p_pasada1` (modelo con pasada 1) con el modelo con pasada 2.

    `correr_pasada2(etiquetas_p2)` devuelve `p_base` por arquetipo con la misma semilla y R.
    """
    ids2 = ids_con_segunda_pasada(etiquetas)
    if not ids2:
        return {
            "disponible": False,
            "motivo": "05_etiquetas.csv no tiene filas con pasada = 2; etiqueta una segunda "
            "pasada de los exámenes para medir la robustez del etiquetado.",
        }
    et_p1 = etiquetas_con_pasada(etiquetas, 1)
    et_p2 = etiquetas_con_pasada(etiquetas, 2)
    p1_por_id = {et.item_id: et for et in et_p1}
    cambiados = sorted(
        et.item_id
        for et in et_p2
        if et.item_id in ids2 and et.arquetipo != p1_por_id[et.item_id].arquetipo
    )
    p2 = correr_pasada2(et_p2)
    k_lista = sorted(p_pasada1)
    dif_arq = {k: round(abs(float(p2.get(k, 0.0)) - float(p_pasada1[k])), 4) for k in k_lista}
    dif_uni = {
        str(u): round(
            abs(
                sum(float(p2.get(str(k), 0.0)) for k in arqs)
                - sum(float(p_pasada1.get(str(k), 0.0)) for k in arqs)
            ),
            4,
        )
        for u, arqs in unidades.items()
    }
    k_max = max(dif_arq, key=lambda k: (dif_arq[k], k))
    ruido = 1.96 * math.sqrt(0.25 / n_simulaciones)  # error MC máximo de una p (IC 95 %)
    return {
        "disponible": True,
        "n_items_con_segunda_pasada": len(ids2),
        "n_items_con_arquetipo_distinto": len(cambiados),
        "items_con_arquetipo_distinto": cambiados,
        "n_simulaciones": n_simulaciones,
        "ruido_mc_aprox": round(ruido, 4),
        "dif_max_p_arquetipo": dif_arq[k_max],
        "arquetipo_dif_max": k_max,
        "dif_p_por_arquetipo": dif_arq,
        "dif_max_p_unidad": max(dif_uni.values()) if dif_uni else None,
        "dif_p_por_unidad": dif_uni,
        "nota": (
            "Misma semilla en ambas corridas. Diferencias por debajo de `ruido_mc_aprox` "
            "(IC 95 % del error Monte Carlo de una probabilidad) no se distinguen del ruido; "
            "las de unidad suman arquetipos, así que su ruido puede ser mayor."
        ),
    }


__all__ = ["etiquetas_con_pasada", "ids_con_segunda_pasada", "robustez_etiquetado"]
