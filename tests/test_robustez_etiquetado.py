import csv
import json
import math
import shutil
from pathlib import Path

import pytest

from analisis_profesor.esquemas import Etiqueta
from analisis_profesor.modelo import calcular_modelo, construir_cfg_desde_etiquetas, corre
from analisis_profesor.robustez_etiquetado import etiquetas_con_pasada, ids_con_segunda_pasada

N_SIM = 3000


def _mini(mini_dir: Path, tmp_path: Path) -> tuple[Path, Path]:
    raiz = tmp_path / "trabajo"
    carpeta = raiz / "mini"
    shutil.copytree(mini_dir, carpeta)
    texto = (carpeta / "materia.toml").read_text(encoding="utf-8")
    texto += '\n[unidades]\nu_ab = ["A", "B"]\nu_cd = ["C", "D"]\nu_ef = ["E", "F"]\n'
    (carpeta / "materia.toml").write_text(texto, encoding="utf-8")
    return raiz, carpeta


def _agregar_segunda_pasada(carpeta: Path, cambios: dict[str, str]) -> None:
    """Segunda pasada de los ítems de examen; `cambios` = {item_id: arquetipo nuevo}."""
    ruta = carpeta / "05_etiquetas.csv"
    with open(ruta, encoding="utf-8", newline="") as f:
        lector = csv.DictReader(f)
        campos = list(lector.fieldnames or [])
        filas = list(lector)
    nuevas = []
    for fila in filas:
        if ":Q" not in fila["item_id"]:
            continue
        copia = dict(fila)
        copia["pasada"] = "2"
        if copia["item_id"] in cambios:
            copia["arquetipo"] = cambios[copia["item_id"]]
        nuevas.append(copia)
    with open(ruta, "a", encoding="utf-8", newline="") as f:
        esc = csv.DictWriter(f, fieldnames=campos, lineterminator="\n")
        for fila in nuevas:
            esc.writerow(fila)


def _modelo(raiz: Path) -> dict:
    return calcular_modelo(
        "mini",
        raiz_trabajo=raiz,
        semilla=2026,
        n_simulaciones=N_SIM,
        n_rejilla=40,
        n_sorteos=2,
        fecha_prediccion="2026-01-01",
    )


def test_4_6_sin_segunda_pasada_no_hay_robustez(mini_dir: Path, tmp_path: Path):
    raiz, _ = _mini(mini_dir, tmp_path)
    rob = _modelo(raiz)["robustez_etiquetado"]
    assert rob["disponible"] is False
    assert "pasada = 2" in rob["motivo"]


def test_4_6_segunda_pasada_identica_da_diferencias_cero(mini_dir: Path, tmp_path: Path):
    raiz, carpeta = _mini(mini_dir, tmp_path)
    _agregar_segunda_pasada(carpeta, {})
    rob = _modelo(raiz)["robustez_etiquetado"]
    assert rob["disponible"] is True
    assert rob["n_items_con_arquetipo_distinto"] == 0
    assert rob["dif_max_p_arquetipo"] == 0.0
    assert rob["dif_max_p_unidad"] == 0.0
    assert set(rob["dif_p_por_unidad"]) == {"u_ab", "u_cd", "u_ef"}


def test_4_6_diferencias_por_arquetipo_y_unidad_coinciden_con_corrida_independiente(
    mini_dir: Path, tmp_path: Path
):
    from analisis_profesor.config import leer_config_materia
    from analisis_profesor.etiquetas import leer_etiquetas

    raiz, carpeta = _mini(mini_dir, tmp_path)
    # En la segunda pasada, P1_2026-04-15:Q1 pasa de su arquetipo a A y Q3 pasa a C.
    cambios = {"P1_2026-04-15:Q1": "A", "P1_2026-04-15:Q3": "C"}
    _agregar_segunda_pasada(carpeta, cambios)
    res = _modelo(raiz)
    rob = res["robustez_etiquetado"]
    en_disco = json.loads((carpeta / "07_modelo.json").read_text(encoding="utf-8"))
    assert en_disco["robustez_etiquetado"] == rob

    assert rob["disponible"] is True
    assert rob["n_simulaciones"] == N_SIM
    assert rob["n_items_con_segunda_pasada"] == 8
    assert set(rob["items_con_arquetipo_distinto"]) <= set(cambios)
    assert rob["n_items_con_arquetipo_distinto"] == len(rob["items_con_arquetipo_distinto"]) >= 1
    assert rob["ruido_mc_aprox"] == pytest.approx(1.96 * math.sqrt(0.25 / N_SIM), abs=1e-4)
    assert set(rob["dif_p_por_arquetipo"]) == set(res["K"])
    assert rob["dif_max_p_arquetipo"] == max(rob["dif_p_por_arquetipo"].values())
    assert rob["dif_p_por_arquetipo"][rob["arquetipo_dif_max"]] == rob["dif_max_p_arquetipo"]
    assert rob["dif_max_p_arquetipo"] > 0.0

    # Referencia independiente: etiquetas de pasada 2 armadas a mano y modelo corrido aparte.
    cfg_mat = leer_config_materia(carpeta)
    todas = leer_etiquetas(carpeta / "05_etiquetas.csv")
    p2_por_id = {e.item_id: e for e in todas if e.pasada == 2}
    et_p2 = []
    for e in todas:
        if e.pasada != 1:
            continue
        base = p2_por_id.get(e.item_id, e)
        et_p2.append(Etiqueta(**{**base.__dict__, "pasada": 1}))
    cfg2, _ = construir_cfg_desde_etiquetas(cfg_mat, et_p2)
    r2 = corre(
        cfg2, R=N_SIM, R_rejilla=0, semilla=2026, malla=None, incluir_intervalos=False
    )
    for k in res["K"]:
        esperado = round(abs(r2["p_base"][k] - res["p_base"][k]), 4)
        assert rob["dif_p_por_arquetipo"][k] == pytest.approx(esperado, abs=1e-9), k
    for u, arqs in (("u_ab", "AB"), ("u_cd", "CD"), ("u_ef", "EF")):
        esperado_u = round(
            abs(sum(r2["p_base"][k] for k in arqs) - sum(res["p_base"][k] for k in arqs)), 4
        )
        assert rob["dif_p_por_unidad"][u] == pytest.approx(esperado_u, abs=1e-9), u


def test_etiquetas_con_pasada_prefiere_la_pedida_y_cae_a_la_primera():
    e1a = Etiqueta(item_id="X:1", arquetipo="A", pasada=1)
    e1b = Etiqueta(item_id="X:2", arquetipo="B", pasada=1)
    e2a = Etiqueta(item_id="X:1", arquetipo="C", pasada=2)
    todas = [e1a, e1b, e2a]
    assert ids_con_segunda_pasada(todas) == {"X:1"}
    p1 = etiquetas_con_pasada(todas, 1)
    p2 = etiquetas_con_pasada(todas, 2)
    assert [(e.item_id, e.arquetipo, e.pasada) for e in p1] == [("X:1", "A", 1), ("X:2", "B", 1)]
    assert [(e.item_id, e.arquetipo, e.pasada) for e in p2] == [("X:1", "C", 1), ("X:2", "B", 1)]
