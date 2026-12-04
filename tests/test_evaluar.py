import json
import shutil
from pathlib import Path

import pytest

from analisis_profesor.cli import main

RAIZ = Path(__file__).resolve().parents[1]


def test_evaluar_mini_contra_examen_etiquetado_y_cli(
    mini_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
):
    from analisis_profesor.evaluar import evaluar_prediccion

    raiz_trab = tmp_path / "trabajo"
    carp = raiz_trab / "mini"
    shutil.copytree(mini_dir, carp)
    toml_txt = (carp / "materia.toml").read_text(encoding="utf-8")
    toml_txt += '\n[unidades]\nu_ab = ["A", "B"]\nu_cd = ["C", "D"]\nu_ef = ["E", "F"]\n'
    (carp / "materia.toml").write_text(toml_txt, encoding="utf-8")

    # Predicción congelada en predicciones/mini/
    # P1_2026-04-15 en mini tiene arquetipos reales: B, D, E, F (A=0, C=0)
    dir_pred = tmp_path / "predicciones" / "mini"
    dir_pred.mkdir(parents=True)
    p_base = {"A": 0.1, "B": 0.9, "C": 0.1, "D": 0.9, "E": 0.9, "F": 0.9}
    pred = {
        "materia": "mini",
        "examen": "P1_2026-04-15",
        "fecha_emision": "2026-04-14",
        "p_base": p_base,
        "afirmaciones_verificables": [
            {
                "texto": "Habrá al menos una pregunta de F",
                "tipo": "presencia_arquetipo",
                "arquetipos": ["F"],
            },
            {
                "texto": "Habrá al menos una pregunta de A",
                "tipo": "presencia_arquetipo",
                "arquetipos": ["A"],
            },
        ],
    }
    ruta_pred = dir_pred / "P1_2026-04-14.json"
    ruta_pred.write_text(json.dumps(pred), encoding="utf-8")

    res = evaluar_prediccion(
        "mini",
        "P1_2026-04-15",
        raiz_trabajo=raiz_trab,
        raiz_predicciones=tmp_path / "predicciones",
    )

    # Brier exacto por arquetipo = media de (p_k - y_k)^2 para y = {A:0, B:1, C:0, D:1, E:1, F:1}
    esp_brier = 0.1**2
    assert res["metricas_modelo"]["brier_arquetipos"] == pytest.approx(esp_brier, abs=1e-4)
    assert res["metricas_modelo"]["brier_unidades"] < res["baselines"]["uniforme"]["brier_unidades"]
    assert (
        res["metricas_modelo"]["brier_arquetipos"]
        < res["baselines"]["uniforme"]["brier_arquetipos"]
    )
    assert (
        res["metricas_modelo"]["brier_arquetipos"]
        < res["baselines"]["solo_frecuencia"]["brier_arquetipos"]
    )

    # Error por unidad: u_ab |1.0-1|=0.0, u_cd |1.0-1|=0.0, u_ef |1.8-2|=0.2 -> MAE = 0.2/3
    err_u = res["metricas_modelo"]["error_preguntas_por_unidad"]
    assert err_u["u_ab"]["error_absoluto"] == pytest.approx(0.0, abs=1e-4)
    assert err_u["u_cd"]["error_absoluto"] == pytest.approx(0.0, abs=1e-4)
    assert err_u["u_ef"]["error_absoluto"] == pytest.approx(0.2, abs=1e-4)
    assert res["metricas_modelo"]["mae_preguntas_unidad"] == pytest.approx(0.2 / 3.0, abs=1e-3)

    # Afirmaciones: F presente (True), A ausente (False)
    af = res["afirmaciones"]
    assert af["cumplidas"] == 1
    assert af["incumplidas"] == 1

    monkeypatch.chdir(tmp_path)
    assert main(["evaluar", "mini", "P1_2026-04-15"]) == 0
    salida = capsys.readouterr().out
    assert "Brier" in salida
    assert (carp / "14_evaluacion_P1_2026-04-15.json").is_file()


def test_evaluar_estmat_prediccion_congelada_multicorrida(tmp_path: Path):
    from analisis_profesor.evaluar import evaluar_prediccion

    raiz_trab = tmp_path / "trabajo"
    carp = raiz_trab / "estmat"
    carp.mkdir(parents=True)
    shutil.copy2(RAIZ / "materias" / "estmat" / "materia.toml", carp / "materia.toml")

    # Registro sintético del examen final real para probar el esquema multi-corrida de estmat
    eval_final = {
        "examen": "final_2026-12-10",
        "preguntas": [
            {"id": "final:Q1", "arquetipo": "T", "unidad": "teoria", "nivel": "casi copia"},
            {
                "id": "final:Q2",
                "arquetipo": "B",
                "unidad": "muestreo_suficiencia",
                "nivel": "nueva",
            },
            {
                "id": "final:Q3",
                "arquetipo": "C",
                "unidad": "estimacion_puntual",
                "nivel": "adaptación",
            },
            {
                "id": "final:Q4",
                "arquetipo": "E",
                "unidad": "cicr_rao_blackwell",
                "nivel": "casi copia",
            },
            {"id": "final:Q5", "arquetipo": "F", "unidad": "intervalos", "nivel": "nueva"},
            {"id": "final:Q6", "arquetipo": "J", "unidad": "contraste", "nivel": "adaptación"},
        ],
    }
    ruta_examen = tmp_path / "evaluacion_final.json"
    ruta_examen.write_text(json.dumps(eval_final), encoding="utf-8")

    res = evaluar_prediccion(
        "estmat",
        str(ruta_examen),
        raiz_trabajo=raiz_trab,
        ruta_prediccion=RAIZ / "predicciones" / "estmat" / "final_2026-12-01.json",
    )
    assert set(res["corridas"]) == {"claude", "gemini"}
    assert "baselines" in res["corridas"]["gemini"]
    mm = res["metricas_modelo"]
    assert mm["mae_preguntas_unidad"] >= 0.0
    assert mm["brier_unidades_rango"][0] <= mm["brier_unidades_rango"][1]
    c_cl = res["corridas"]["claude"]
    lo_a, hi_a = c_cl["brier_arquetipos_rango"]
    assert lo_a <= c_cl["brier_arquetipos"] <= hi_a
    assert set(res["metricas_modelo"]["error_preguntas_por_unidad"]) == {
        "teoria",
        "muestreo_suficiencia",
        "estimacion_puntual",
        "cicr_rao_blackwell",
        "intervalos",
        "contraste",
    }
    assert res["afirmaciones"]["cumplidas"] >= 3
    assert res["comparacion_baselines"]["mejora_brier_unid_vs_uniforme"] is not None
