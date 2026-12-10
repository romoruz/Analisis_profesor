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


def _preparar_mini_para_evaluar(mini_dir: Path, tmp_path: Path) -> Path:
    raiz_trab = tmp_path / "trabajo"
    carp = raiz_trab / "mini"
    shutil.copytree(mini_dir, carp)
    texto = (carp / "materia.toml").read_text(encoding="utf-8")
    texto += '\n[unidades]\nu_ab = ["A", "B"]\nu_cd = ["C", "D"]\nu_ef = ["E", "F"]\n'
    (carp / "materia.toml").write_text(texto, encoding="utf-8")
    return raiz_trab


def test_4_4_modelo_guarda_fecha_prediccion_y_version_y_evaluar_la_usa(
    mini_dir: Path, tmp_path: Path
):
    """4.4: `07_modelo.json` trae `fecha_prediccion` y versión; `evaluar` las respeta."""
    from analisis_profesor.evaluar import evaluar_prediccion
    from analisis_profesor.modelo import calcular_modelo
    from analisis_profesor.procedencia import VERSION_PROTOCOLO

    raiz = _preparar_mini_para_evaluar(mini_dir, tmp_path)
    mod = calcular_modelo(
        "mini",
        raiz_trabajo=raiz,
        semilla=2026,
        n_simulaciones=500,
        n_rejilla=40,
        n_sorteos=2,
        fecha_prediccion="2026-04-14",
    )
    en_disco = json.loads((raiz / "mini" / "07_modelo.json").read_text(encoding="utf-8"))
    assert en_disco["fecha_prediccion"] == mod["fecha_prediccion"] == "2026-04-14"
    assert en_disco["version_protocolo"] == VERSION_PROTOCOLO
    assert f"Versión del protocolo: {VERSION_PROTOCOLO}" in (RAIZ / "PROTOCOLO.md").read_text(
        encoding="utf-8"
    )

    # Predicción del 14-abr contra el examen del 15-abr: se evalúa y deja ambas fechas.
    res = evaluar_prediccion(
        "mini",
        "P1_2026-04-15",
        raiz_trabajo=raiz,
        ruta_prediccion=raiz / "mini" / "07_modelo.json",
    )
    assert res["fecha_prediccion"] == "2026-04-14"
    assert res["fecha_examen"] == "2026-04-15"
    assert not any("fecha" in a for a in res["avisos"])

    # Misma fecha que el examen: se acepta (solo se rechaza lo posterior).
    mod_mismo_dia = dict(en_disco, fecha_prediccion="2026-04-15")
    ruta = tmp_path / "mismo_dia.json"
    ruta.write_text(json.dumps(mod_mismo_dia), encoding="utf-8")
    assert evaluar_prediccion(
        "mini", "P1_2026-04-15", raiz_trabajo=raiz, ruta_prediccion=ruta
    )["fecha_prediccion"] == "2026-04-15"


def test_4_4_evaluar_rechaza_prediccion_posterior_al_examen(
    mini_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
):
    from analisis_profesor.evaluar import evaluar_prediccion
    from analisis_profesor.modelo import calcular_modelo

    raiz = _preparar_mini_para_evaluar(mini_dir, tmp_path)
    calcular_modelo(
        "mini",
        raiz_trabajo=raiz,
        semilla=2026,
        n_simulaciones=500,
        n_rejilla=40,
        n_sorteos=2,
        fecha_prediccion="2026-04-16",
    )
    ruta = raiz / "mini" / "07_modelo.json"
    with pytest.raises(ValueError, match="después del examen"):
        evaluar_prediccion("mini", "P1_2026-04-15", raiz_trabajo=raiz, ruta_prediccion=ruta)
    assert not list((raiz / "mini").glob("14_evaluacion_*.json"))

    # También por CLI: error y código 1, sin escribir evaluación.
    monkeypatch.chdir(tmp_path)
    assert main(["evaluar", "mini", "P1_2026-04-15", "--prediccion", str(ruta)]) == 1
    assert "después del examen" in capsys.readouterr().err

    # Sin fecha en la predicción: se evalúa pero con aviso (predicciones antiguas).
    pred = json.loads(ruta.read_text(encoding="utf-8"))
    pred.pop("fecha_prediccion")
    ruta_sin = tmp_path / "sin_fecha.json"
    ruta_sin.write_text(json.dumps(pred), encoding="utf-8")
    res = evaluar_prediccion("mini", "P1_2026-04-15", raiz_trabajo=raiz, ruta_prediccion=ruta_sin)
    assert res["fecha_prediccion"] is None
    assert any("fecha_prediccion" in a for a in res["avisos"])

    # Fecha mal formada
    pred["fecha_prediccion"] = "ayer"
    ruta_mala = tmp_path / "mala.json"
    ruta_mala.write_text(json.dumps(pred), encoding="utf-8")
    with pytest.raises(ValueError, match="AAAA-MM-DD"):
        evaluar_prediccion("mini", "P1_2026-04-15", raiz_trabajo=raiz, ruta_prediccion=ruta_mala)


def test_4_4_modelo_con_fecha_por_cli_y_fecha_invalida(
    mini_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from analisis_profesor.modelo import calcular_modelo

    raiz = _preparar_mini_para_evaluar(mini_dir, tmp_path)
    monkeypatch.chdir(tmp_path)
    assert main(
        ["modelo", "mini", "--simulaciones", "300", "--rejilla", "30", "--sorteos", "2",
         "--fecha", "2026-05-01"]
    ) == 0
    en_disco = json.loads((raiz / "mini" / "07_modelo.json").read_text(encoding="utf-8"))
    assert en_disco["fecha_prediccion"] == "2026-05-01"
    for mala in ("01/05/2026", "2026-13-40"):
        with pytest.raises(ValueError, match="fecha_prediccion|month|day"):
            calcular_modelo("mini", raiz_trabajo=raiz, n_simulaciones=300, fecha_prediccion=mala)


def test_u10_7_1_evaluar_usa_p_al_menos_uno_para_brier_y_p_base_para_el_mae(
    mini_dir: Path, tmp_path: Path
):
    from analisis_profesor.evaluar import evaluar_prediccion

    raiz = _preparar_mini_para_evaluar(mini_dir, tmp_path)
    # P1_2026-04-15 en mini tiene arquetipos B, D, E, F (A y C ausentes).
    p_base = {"A": 1.6, "B": 1.5, "C": 0.7, "D": 1.2, "E": 0.9, "F": 1.1}  # preguntas esperadas
    p_pres = {"A": 0.7, "B": 0.8, "C": 0.4, "D": 0.7, "E": 0.6, "F": 0.7}
    base = {"materia": "mini", "examen": "P1_2026-04-15", "fecha_prediccion": "2026-04-14"}
    con = tmp_path / "con.json"
    con.write_text(json.dumps({**base, "p_base": p_base, "p_al_menos_uno": p_pres}), "utf-8")
    sin = tmp_path / "sin.json"
    sin.write_text(json.dumps({**base, "p_base": p_base}), "utf-8")

    r_con = evaluar_prediccion("mini", "P1_2026-04-15", raiz_trabajo=raiz, ruta_prediccion=con)
    y = {"A": 0, "B": 1, "C": 0, "D": 1, "E": 1, "F": 1}
    brier_pres = sum((p_pres[k] - y[k]) ** 2 for k in y) / 6
    brier_base = sum((p_base[k] - y[k]) ** 2 for k in y) / 6
    assert r_con["metricas_modelo"]["brier_arquetipos"] == pytest.approx(brier_pres, abs=1e-6)
    # Sin la clave se usa p_base como hoy.
    r_sin = evaluar_prediccion("mini", "P1_2026-04-15", raiz_trabajo=raiz, ruta_prediccion=sin)
    assert r_sin["metricas_modelo"]["brier_arquetipos"] == pytest.approx(brier_base, abs=1e-6)
    # Error en preguntas por unidad: siempre con las esperadas (p_base), también con la clave.
    for u, arqs in (("u_ab", "AB"), ("u_cd", "CD"), ("u_ef", "EF")):
        esp = sum(p_base[k] for k in arqs)
        assert r_con["metricas_modelo"]["error_preguntas_por_unidad"][u]["esperadas"] == (
            pytest.approx(esp, abs=1e-3)
        )
    # Brier por unidad: P(al menos una) = 1 - prod(1 - p_pres) con la clave.
    p_ab = 1 - (1 - p_pres["A"]) * (1 - p_pres["B"])
    assert r_con["metricas_modelo"]["error_preguntas_por_unidad"]["u_ab"][
        "p_al_menos_una"
    ] == pytest.approx(p_ab, abs=1e-3)
