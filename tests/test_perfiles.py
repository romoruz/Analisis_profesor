import csv
import json
import shutil
from pathlib import Path

import pytest

from analisis_profesor.cli import main
from analisis_profesor.config import (
    RASGOS_LEGACY_SD2,
    RASGOS_POR_DEFECTO,
    leer_config_materia,
)
from analisis_profesor.dificultad import calcular_dificultad, score_item
from analisis_profesor.esquemas import Etiqueta, Item, escribir_jsonl
from analisis_profesor.etiquetas import (
    escribir_etiquetas,
    generar_plantilla_etiquetas,
    leer_etiquetas,
)
from analisis_profesor.modelo import calcular_modelo

RAIZ = Path(__file__).resolve().parents[1]


def test_perfil_probabilidad_estadistica_agrega_rasgos_y_plantilla_etiquetas(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    cfg_estmat = leer_config_materia(RAIZ / "materias" / "estmat" / "materia.toml")
    assert cfg_estmat["perfil"] == "probabilidad_estadistica"
    esperados = {
        **RASGOS_POR_DEFECTO,
        "soporte": (0.8, 0, 2),
        "distribucion": (0.8, 0, 2),
        "asintotico": (0.8, 0, 2),
    }
    assert cfg_estmat["rasgos"] == esperados

    raiz = tmp_path / "trabajo"
    carpeta = raiz / "prob"
    carpeta.mkdir(parents=True)
    (carpeta / "materia.toml").write_text(
        'id = "prob"\n'
        'nombre = "Probabilidad"\n'
        'perfil = "probabilidad_estadistica"\n'
        "[rasgos]\n",
        encoding="utf-8",
    )
    escribir_jsonl(
        carpeta / "03_items.jsonl",
        [
            Item(
                id="T1:1",
                documento_id="T1",
                tipo_doc="tarea",
                numero="1",
                texto="Calcular EMV",
            ),
            Item(
                id="P1_2026-04-01:Q1",
                documento_id="P1_2026-04-01",
                tipo_doc="examen",
                numero="1",
                texto="Prueba UMP",
            ),
        ],
    )

    ruta_csv = generar_plantilla_etiquetas("prob", raiz_trabajo=raiz)
    with open(ruta_csv, encoding="utf-8", newline="") as f:
        lector = csv.DictReader(f)
        cols = list(lector.fieldnames or [])
    for col in ("soporte", "distribucion", "asintotico"):
        assert col in cols
    for col in RASGOS_POR_DEFECTO:
        assert col in cols

    ets = leer_etiquetas(ruta_csv, rasgos=esperados)
    assert len(ets) == 2

    # También vía CLI con materia en CWD relativo
    monkeypatch.chdir(tmp_path)
    (ruta_csv).unlink()
    assert main(["plantilla-etiquetas", "prob"]) == 0
    with open(ruta_csv, encoding="utf-8", newline="") as f:
        cols_cli = list(csv.DictReader(f).fieldnames or [])
    assert cols_cli == cols


@pytest.mark.parametrize(
    ("perfil", "extras"),
    [
        ("analisis", {"epsilon_delta": (0.8, 0, 2), "contraejemplo": (0.8, 0, 2)}),
        ("algebra", {"abstraccion": (0.8, 0, 3), "construccion": (0.8, 0, 2)}),
        (
            "probabilidad_estadistica",
            {
                "soporte": (0.8, 0, 2),
                "distribucion": (0.8, 0, 2),
                "asintotico": (0.8, 0, 2),
            },
        ),
        ("optimizacion", {"modelado": (0.8, 0, 2), "sensibilidad": (0.8, 0, 2)}),
        (
            "ecuaciones_diferenciales",
            {"no_hiperbolico": (0.8, 0, 1), "global": (0.8, 0, 1)},
        ),
        ("computacional", {"algoritmo": (0.8, 0, 2), "complejidad": (0.8, 0, 2)}),
    ],
)
def test_todos_los_perfiles_anexo_a(
    tmp_path: Path, perfil: str, extras: dict[str, tuple[float, int, int]]
):
    carpeta = tmp_path / f"mat_{perfil}"
    carpeta.mkdir()
    (carpeta / "materia.toml").write_text(
        f'id = "mat_{perfil}"\nperfil = "{perfil}"\n',
        encoding="utf-8",
    )
    cfg = leer_config_materia(carpeta)
    assert cfg["perfil"] == perfil
    assert cfg["rasgos"] == {**RASGOS_POR_DEFECTO, **extras}


def test_rasgos_explicito_anula_perfil_y_perfil_desconocido_falla(tmp_path: Path):
    raiz = tmp_path / "trabajo"
    carpeta = raiz / "custom"
    carpeta.mkdir(parents=True)
    (carpeta / "materia.toml").write_text(
        'id = "custom"\n'
        'perfil = "probabilidad_estadistica"\n'
        "[rasgos]\n"
        "propio = [1.5, 0, 3]\n",
        encoding="utf-8",
    )
    cfg = leer_config_materia(carpeta)
    assert cfg["rasgos"] == {"propio": (1.5, 0, 3)}

    escribir_jsonl(
        carpeta / "03_items.jsonl",
        [Item(id="T1:1", documento_id="T1", tipo_doc="tarea", numero="1", texto="Demo")],
    )
    ruta_csv = generar_plantilla_etiquetas("custom", raiz_trabajo=raiz)
    with open(ruta_csv, encoding="utf-8", newline="") as f:
        cols = list(csv.DictReader(f).fieldnames or [])
    assert "propio" in cols
    assert "soporte" not in cols
    assert "entregables" not in cols

    carpeta_json = tmp_path / "json_perfil"
    carpeta_json.mkdir()
    (carpeta_json / "materia.json").write_text(
        json.dumps({"id": "jp", "perfil": "optimizacion"}), encoding="utf-8"
    )
    assert "modelado" in leer_config_materia(carpeta_json)["rasgos"]

    carpeta_mala = tmp_path / "malo"
    carpeta_mala.mkdir()
    (carpeta_mala / "materia.toml").write_text(
        'id = "malo"\nperfil = "astrologia"\n', encoding="utf-8"
    )
    with pytest.raises(ValueError, match="perfil"):
        leer_config_materia(carpeta_mala)


def test_sd2_no_cambia_con_perfiles():
    cfg_sd2 = leer_config_materia(RAIZ / "materias" / "sd2" / "materia.toml")
    assert cfg_sd2["perfil"] == ""
    assert cfg_sd2["rasgos"] == RASGOS_POR_DEFECTO
    assert set(RASGOS_LEGACY_SD2) == {
        "pasos",
        "parametro",
        "dim",
        "tecnica",
        "no_hiperbolico",
        "demostracion",
        "algebra",
        "global",
        "casos",
    }


def _etiquetas_estmat_sinteticas(rasgos_cols: dict[str, tuple[float, int, int]]) -> list[Etiqueta]:
    base_vals = {r: b for r, (_w, b, _mx) in rasgos_cols.items()}
    arqs = ["T", "A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K"]
    etiquetas: list[Etiqueta] = []
    for k in arqs:
        for i in (1, 2):
            vals = dict(base_vals)
            vals["tecnica"] = i
            etiquetas.append(Etiqueta(item_id=f"B1:{k}{i}", arquetipo=k, rasgos=vals))

    moldes = {
        "P1_2022": ["T", "A", "B", "C", "D"],
        "P1_2023": ["T", "A", "C", "E", "H"],
        "P1_2025": ["T", "B", "D", "F", "I"],
        "P1_2026": ["T", "C", "E", "G", "J"],
        "P2_2025": ["T", "F", "G", "H", "K"],
        "P2_2026": ["T", "E", "F", "I", "K", "A"],
    }
    niveles = ("casi copia", "adaptación", "nueva")
    idx_niv = 0
    for doc_id, lista_k in moldes.items():
        for q_idx, k in enumerate(lista_k, 1):
            vals = dict(base_vals)
            vals["parametro"] = 1
            if "soporte" in vals:
                vals["soporte"] = 1
            etiquetas.append(
                Etiqueta(
                    item_id=f"{doc_id}:Q{q_idx}",
                    arquetipo=k,
                    fuente=f"B1:{k}1",
                    nivel=niveles[idx_niv % 3],
                    puntos=20.0 if k == "T" else 16.0,
                    rasgos=vals,
                )
            )
            idx_niv += 1
    return etiquetas


def test_compatibilidad_etiquetas_sin_columnas_extra_de_perfil(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
):
    raiz = tmp_path / "trabajo"
    carpeta = raiz / "estmat"
    carpeta.mkdir(parents=True)
    shutil.copy2(RAIZ / "materias" / "estmat" / "materia.toml", carpeta / "materia.toml")

    # 05_etiquetas.csv previo a G.6: solo rúbrica base (sin soporte/distribucion/asintotico)
    et_viejas = _etiquetas_estmat_sinteticas(RASGOS_POR_DEFECTO)
    escribir_etiquetas(carpeta / "05_etiquetas.csv", et_viejas, RASGOS_POR_DEFECTO)

    dif = calcular_dificultad("estmat", raiz_trabajo=raiz, semilla=2026)
    assert dif["rasgos_ausentes"] == ["soporte", "distribucion", "asintotico"]
    assert dif["avisos"]
    assert "soporte" in dif["avisos"][0]
    assert set(dif["rasgos"]) == set(RASGOS_POR_DEFECTO)
    esperado_q = round(score_item(et_viejas[-1].rasgos, RASGOS_POR_DEFECTO), 2)
    assert dif["todo_el_curso"]["scores"][et_viejas[-1].item_id] == esperado_q

    mod_sin = calcular_modelo(
        "estmat",
        raiz_trabajo=raiz,
        semilla=2026,
        n_simulaciones=300,
        n_rejilla=30,
        n_sorteos=3,
    )
    assert mod_sin["p_base"]["T"] == 1.0

    monkeypatch.chdir(tmp_path)
    assert main(["dificultad", "estmat"]) == 0
    salida_dif = capsys.readouterr().out
    assert "Aviso:" in salida_dif
    assert "soporte" in salida_dif
    rc_mod = main(
        ["modelo", "estmat", "--simulaciones", "200", "--rejilla", "20", "--sorteos", "3"]
    )
    assert rc_mod == 0
    capsys.readouterr()

    # Con todas las columnas presentes: sin aviso y resultado idéntico al esperado con el perfil
    raiz_comp = tmp_path / "completo" / "trabajo"
    carpeta_comp = raiz_comp / "estmat"
    carpeta_comp.mkdir(parents=True)
    shutil.copy2(RAIZ / "materias" / "estmat" / "materia.toml", carpeta_comp / "materia.toml")
    cfg_comp = leer_config_materia(carpeta_comp)
    et_comp = _etiquetas_estmat_sinteticas(cfg_comp["rasgos"])
    escribir_etiquetas(carpeta_comp / "05_etiquetas.csv", et_comp, cfg_comp["rasgos"])

    dif_comp = calcular_dificultad("estmat", raiz_trabajo=raiz_comp, semilla=2026)
    assert dif_comp["rasgos_ausentes"] == []
    assert dif_comp["avisos"] == []
    assert set(dif_comp["rasgos"]) == set(cfg_comp["rasgos"])
    esperado_comp = round(score_item(et_comp[-1].rasgos, cfg_comp["rasgos"]), 2)
    assert dif_comp["todo_el_curso"]["scores"][et_comp[-1].item_id] == esperado_comp

    mod_comp = calcular_modelo(
        "estmat",
        raiz_trabajo=raiz_comp,
        semilla=2026,
        n_simulaciones=300,
        n_rejilla=30,
        n_sorteos=3,
    )
    assert mod_comp["p_base"] == mod_sin["p_base"]

    # modelo no exige columnas de rasgos (solo arquetipo, fuente, nivel y puntos)
    raiz_min = tmp_path / "minimo" / "trabajo"
    carpeta_min = raiz_min / "estmat"
    carpeta_min.mkdir(parents=True)
    shutil.copy2(RAIZ / "materias" / "estmat" / "materia.toml", carpeta_min / "materia.toml")
    with open(carpeta_min / "05_etiquetas.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["item_id", "arquetipo", "fuente", "nivel", "puntos"])
        for et in et_viejas:
            w.writerow([et.item_id, et.arquetipo, et.fuente, et.nivel, et.puntos or ""])
    mod_solo_min = calcular_modelo(
        "estmat",
        raiz_trabajo=raiz_min,
        semilla=2026,
        n_simulaciones=200,
        n_rejilla=20,
        n_sorteos=3,
    )
    assert mod_solo_min["p_base"]["T"] == 1.0


def test_faltar_columna_base_o_rasgos_explicito_sigue_fallando(tmp_path: Path):
    # Falta columna de la rúbrica base con perfil activo -> falla dificultad
    raiz1 = tmp_path / "t1"
    c1 = raiz1 / "estmat"
    c1.mkdir(parents=True)
    shutil.copy2(RAIZ / "materias" / "estmat" / "materia.toml", c1 / "materia.toml")
    sin_entregables = {k: v for k, v in RASGOS_POR_DEFECTO.items() if k != "entregables"}
    escribir_etiquetas(
        c1 / "05_etiquetas.csv", _etiquetas_estmat_sinteticas(sin_entregables), sin_entregables
    )
    with pytest.raises(ValueError, match="entregables"):
        calcular_dificultad("estmat", raiz_trabajo=raiz1)

    # Falta columna de [rasgos] explícito (incluso llamándose soporte con perfil activo) -> falla
    raiz2 = tmp_path / "t2"
    c2 = raiz2 / "explicito"
    c2.mkdir(parents=True)
    (c2 / "materia.toml").write_text(
        'id = "explicito"\n'
        'perfil = "probabilidad_estadistica"\n'
        "[rasgos]\n"
        "entregables = [0.6, 1, 5]\n"
        "soporte = [0.8, 0, 2]\n",
        encoding="utf-8",
    )
    solo_entregables = {"entregables": (0.6, 1, 5)}
    escribir_etiquetas(
        c2 / "05_etiquetas.csv",
        [Etiqueta(item_id="T1:1", arquetipo="A", rasgos={"entregables": 2})],
        solo_entregables,
    )
    with pytest.raises(ValueError, match="soporte"):
        calcular_dificultad("explicito", raiz_trabajo=raiz2)
