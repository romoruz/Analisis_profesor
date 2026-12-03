import csv
import json
from pathlib import Path

import pytest

from analisis_profesor.cli import main
from analisis_profesor.config import (
    RASGOS_LEGACY_SD2,
    RASGOS_POR_DEFECTO,
    leer_config_materia,
)
from analisis_profesor.esquemas import Item, escribir_jsonl
from analisis_profesor.etiquetas import generar_plantilla_etiquetas, leer_etiquetas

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
