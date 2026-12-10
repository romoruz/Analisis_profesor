"""Tests para U.8 / H.5: backtesting temporal sin fuga de información."""
from __future__ import annotations

import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from analisis_profesor.cli import main

RAIZ = Path(__file__).resolve().parents[1]
RUTA_ESTMAT_REAL = Path.home() / "Descargas" / "trabajo" / "estmat"
RUTA_SD2_LEGACY_CSV = (
    RAIZ
    / "legacy"
    / "estudio_parciales"
    / "cursos"
    / "sistemas_dinamicos_ii"
    / "rasgos_dificultad.csv"
)


def _preparar_mini_4_examenes(mini_dir: Path, carp: Path, *, con_restriccion_final: bool = False):
    shutil.copytree(mini_dir, carp)
    txt_extra = (
        "\n# Examen - P1 - 2024-04-10\ntipo: examen\nduracion_min: 90\n\n"
        "## Pregunta 1 (25 puntos)\nProblema A sobre grafos.\n\n"
        "## Pregunta 2 (25 puntos)\nProblema C sobre árboles.\n\n"
        "## Pregunta 3 (25 puntos)\nProblema D sobre flujo.\n\n"
        "## Pregunta 4 (25 puntos)\nProblema F sobre coloración.\n"
    )
    (carp / "02_texto" / "P1_2024-04-10.md").write_text(txt_extra, encoding="utf-8")
    txt_futuro = (
        "\n# Examen - P1 - 2027-04-20\ntipo: examen\nduracion_min: 90\n\n"
        "## Pregunta 1 (25 puntos)\nProblema E1.\n\n"
        "## Pregunta 2 (25 puntos)\nProblema E2.\n\n"
        "## Pregunta 3 (25 puntos)\nProblema E3.\n\n"
        "## Pregunta 4 (25 puntos)\nProblema E4.\n"
    )
    (carp / "02_texto" / "P1_2027-04-20.md").write_text(txt_futuro, encoding="utf-8")

    from analisis_profesor.segmentacion import segmentar_carpeta

    segmentar_carpeta(carp.name, raiz_trabajo=carp.parent)

    csv_extra = (
        "P1_2024-04-10:Q1,A,,nueva,1,0,1,0,0,0,0,1,aplicar,2,25,,1\n"
        "P1_2024-04-10:Q2,C,,adaptación,1,0,2,0,0,1,0,1,aplicar,2,25,,1\n"
        "P1_2024-04-10:Q3,D,,adaptación,1,0,2,1,0,0,0,1,analizar,2,25,,1\n"
        "P1_2024-04-10:Q4,F,,nueva,1,0,2,0,1,1,0,1,evaluar,3,25,,1\n"
        "P1_2027-04-20:Q1,E,,nueva,1,0,1,0,0,0,0,1,aplicar,2,25,,1\n"
        "P1_2027-04-20:Q2,E,,nueva,1,0,1,0,0,0,0,1,aplicar,2,25,,1\n"
        "P1_2027-04-20:Q3,E,,nueva,1,0,1,0,0,0,0,1,aplicar,2,25,,1\n"
        "P1_2027-04-20:Q4,E,,nueva,1,0,1,0,0,0,0,1,aplicar,2,25,,1\n"
    )
    ruta_csv = carp / "05_etiquetas.csv"
    ruta_csv.write_text(ruta_csv.read_text(encoding="utf-8") + csv_extra, encoding="utf-8")

    toml_txt = (carp / "materia.toml").read_text(encoding="utf-8")
    if con_restriccion_final:
        toml_txt = toml_txt.replace('parcial = "P1"', 'parcial = "final"')
        toml_txt += '\n[restricciones]\nobligatorios = ["C"]\n'
    toml_txt += '\n[unidades]\nu_ab = ["A", "B"]\nu_cd = ["C", "D"]\nu_ef = ["E", "F"]\n'
    (carp / "materia.toml").write_text(toml_txt, encoding="utf-8")


def test_puntuacion_y_log_score_contra_sklearn():
    """Verifica Brier, log score con recorte [1e-3, 1-1e-3] y MAE contra cálculo directo."""
    metrics = pytest.importorskip("sklearn.metrics")
    from analisis_profesor.backtesting import _puntuar_prediccion

    p_arq = {"A": 0.0, "B": 1.0, "C": 0.25, "D": 0.8}
    mu_u = {"u1": 1.0, "u2": 1.05}
    unidades = {"u1": ["A", "B"], "u2": ["C", "D"]}
    obs = ["A", "D", "D"]  # y = [1, 0, 0, 1], obs_u = {"u1": 1, "u2": 2}

    res = _puntuar_prediccion(p_arq, mu_u, obs, unidades)

    # Brier exacto: ((0-1)^2 + (1-0)^2 + (0.25-0)^2 + (0.8-1)^2) / 4
    brier_esp = (1.0 + 1.0 + 0.0625 + 0.04) / 4.0
    assert res["brier_arquetipos"] == pytest.approx(brier_esp, abs=1e-6)

    # Log score con recorte [1e-3, 1-1e-3] contrastado contra sklearn.metrics.log_loss
    y_vec = [1, 0, 0, 1]
    p_clip = [0.001, 0.999, 0.25, 0.8]
    ll_sk = float(metrics.log_loss(y_vec, [[1 - p, p] for p in p_clip], labels=[0, 1]))
    assert res["log_score"] == pytest.approx(ll_sk, abs=1e-6)
    assert math.isfinite(res["log_score"])

    # Error absoluto por unidad: |1.0 - 1| = 0.0, |1.05 - 2| = 0.95 -> MAE = 0.475
    assert res["mae_preguntas_unidad"] == pytest.approx(0.475, abs=1e-4)
    assert res["error_absoluto_total_unidades"] == pytest.approx(0.95, abs=1e-4)


def test_backtesting_sin_fuga_reproducible_y_restricciones(mini_dir: Path, tmp_path: Path):
    """Prueba ausencia estricta de fuga hacia atrás, reproducibilidad e incertidumbre."""
    from analisis_profesor.backtesting import backtesting_materia

    raiz = tmp_path / "trabajo"
    _preparar_mini_4_examenes(mini_dir, raiz / "mini", con_restriccion_final=True)

    res1 = backtesting_materia(
        "mini",
        raiz_trabajo=raiz,
        semilla=2026,
        n_simulaciones=400,
        n_rejilla=80,
        n_remuestras=300,
    )
    bytes1 = (raiz / "mini" / "13_backtesting.json").read_bytes()

    res2 = backtesting_materia(
        "mini",
        raiz_trabajo=raiz,
        semilla=2026,
        n_simulaciones=400,
        n_rejilla=80,
        n_remuestras=300,
    )
    bytes2 = (raiz / "mini" / "13_backtesting.json").read_bytes()
    assert bytes1 == bytes2
    assert res1 == res2

    assert res1["n_examenes_totales"] == 4
    assert res1["n_examenes_evaluados"] == 2
    assert res1["exploratorio"] is True
    assert res1["recorte_log_score"] == [0.001, 0.999]
    assert res1["examenes"][0]["examen"] == "P1_2026-04-15"
    assert res1["examenes"][0]["restricciones_aplicadas"] is False

    # Mutar severamente el 4o examen (2027) NO debe cambiar en lo mínimo el corte del 3o (2026)
    raiz_mut = tmp_path / "trabajo_mut"
    _preparar_mini_4_examenes(mini_dir, raiz_mut / "mini", con_restriccion_final=True)
    csv_mut = (raiz_mut / "mini" / "05_etiquetas.csv").read_text(encoding="utf-8").replace(
        "P1_2027-04-20:Q1,E", "P1_2027-04-20:Q1,A"
    ).replace("P1_2027-04-20:Q2,E", "P1_2027-04-20:Q2,B")
    (raiz_mut / "mini" / "05_etiquetas.csv").write_text(csv_mut, encoding="utf-8")

    res_mut = backtesting_materia(
        "mini",
        raiz_trabajo=raiz_mut,
        semilla=2026,
        n_simulaciones=400,
        n_rejilla=80,
        n_remuestras=300,
    )
    assert res_mut["examenes"][0] == res1["examenes"][0]
    assert res_mut["examenes"][1] != res1["examenes"][1]

    # Verificar bandera --restricciones-siempre / parámetro explícito
    res_rest = backtesting_materia(
        "mini",
        raiz_trabajo=raiz,
        semilla=2026,
        n_simulaciones=400,
        n_rejilla=80,
        n_remuestras=300,
        respetar_restricciones_fuera_objetivo=True,
        escribir_salida=False,
    )
    assert res_rest["examenes"][0]["restricciones_aplicadas"] is True


def test_backtesting_cli_y_python_aislado(
    mini_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
):
    """Subcomando `ap.py backtesting` funciona en CLI y en modo `python3 -I -S`."""
    raiz = tmp_path / "trabajo"
    _preparar_mini_4_examenes(mini_dir, raiz / "mini")

    monkeypatch.chdir(tmp_path)
    rc = main(
        [
            "backtesting",
            "mini",
            "--semilla",
            "2026",
            "--simulaciones",
            "300",
            "--rejilla",
            "60",
            "--remuestras",
            "200",
        ]
    )
    import json

    assert rc == 0
    out_cli = capsys.readouterr().out
    assert "exploratorio n=2" in out_cli
    res_cli = json.loads((raiz / "mini" / "13_backtesting.json").read_text(encoding="utf-8"))

    cmd_iso = [
        sys.executable,
        "-I",
        "-S",
        str(RAIZ / "ap.py"),
        "backtesting",
        "mini",
        "--semilla",
        "2026",
        "--simulaciones",
        "300",
        "--rejilla",
        "60",
        "--remuestras",
        "200",
    ]
    proc1 = subprocess.run(cmd_iso, cwd=tmp_path, capture_output=True, text=True, check=False)
    assert proc1.returncode == 0, proc1.stderr
    bytes_iso1 = (raiz / "mini" / "13_backtesting.json").read_bytes()

    proc2 = subprocess.run(cmd_iso, cwd=tmp_path, capture_output=True, text=True, check=False)
    assert proc2.returncode == 0, proc2.stderr
    bytes_iso2 = (raiz / "mini" / "13_backtesting.json").read_bytes()
    assert bytes_iso1 == bytes_iso2

    res_iso = json.loads(bytes_iso1.decode("utf-8"))
    for ex_c, ex_i in zip(res_cli["examenes"], res_iso["examenes"], strict=True):
        for base_nom in ("uniforme", "frecuencia_laplace", "ultimo_examen"):
            assert ex_i["metricas"][base_nom] == ex_c["metricas"][base_nom]
        assert ex_i["metricas"]["modelo"]["brier_arquetipos"] == pytest.approx(
            ex_c["metricas"]["modelo"]["brier_arquetipos"], abs=0.05
        )


@pytest.mark.real
def test_acepta_u8_backtesting_real_estmat_y_sd2(tmp_path: Path):
    """Criterio Acepta U.8 sobre datos reales (estmat ronda 3 y SD-II legacy)."""
    from analisis_profesor.backtesting import backtesting_materia
    from analisis_profesor.etiquetas import convertir_legacy_csv
    from analisis_profesor.segmentacion import segmentar_carpeta

    origen_est = Path(os.environ.get("AP_ESTMAT_RONDA3") or RUTA_ESTMAT_REAL)
    if not (origen_est / "05_etiquetas.csv").is_file():
        origen_est = RAIZ / "entrada" / "estmat_backtesting"
    if not (origen_est / "05_etiquetas.csv").is_file():
        pytest.skip(f"No existen datos reales de estmat en {origen_est}")

    sd2_texto = RAIZ / "entrada" / "sd2_paso2" / "02_texto"
    if not sd2_texto.is_dir() or not RUTA_SD2_LEGACY_CSV.is_file():
        pytest.skip("No existen textos de entrada/sd2_paso2 ni rasgos_dificultad.csv")

    raiz = tmp_path / "entrada"
    dest_est = raiz / "estmat"
    shutil.copytree(origen_est, dest_est)
    res_est = backtesting_materia(
        "estmat", raiz_trabajo=raiz, semilla=2026, n_simulaciones=5000, n_rejilla=1000
    )
    assert res_est["n_examenes_totales"] == 7
    assert res_est["n_examenes_evaluados"] == 5
    assert res_est["exploratorio"] is True
    assert all(ex["n_preguntas_examen"] > 0 for ex in res_est["examenes"])
    assert any(
        d["baseline"] == "frecuencia_laplace" and d["metrica"] == "mae_preguntas_unidad"
        for d in res_est["modelo_no_gana_a"]
    )

    dest_sd2 = raiz / "sd2"
    dest_sd2.mkdir(parents=True)
    shutil.copytree(sd2_texto, dest_sd2 / "02_texto")
    shutil.copy2(RAIZ / "materias" / "sd2" / "materia.toml", dest_sd2 / "materia.toml")
    segmentar_carpeta("sd2", raiz_trabajo=raiz)
    convertir_legacy_csv(RUTA_SD2_LEGACY_CSV, dest_sd2 / "05_etiquetas.csv")

    res_sd2 = backtesting_materia(
        "sd2", raiz_trabajo=raiz, semilla=2026, n_simulaciones=5000, n_rejilla=1000
    )
    assert res_sd2["n_examenes_totales"] == 4
    assert res_sd2["n_examenes_evaluados"] == 2
    assert res_sd2["exploratorio"] is True
    assert any(
        d["baseline"] == "frecuencia_laplace" and d["metrica"] == "log_score"
        for d in res_sd2["modelo_no_gana_a"]
    )


def test_u10_7_1_backtesting_usa_p_al_menos_uno_en_brier_y_log_score(
    mini_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from analisis_profesor import backtesting
    from analisis_profesor.backtesting import backtesting_materia

    raiz = tmp_path / "trabajo"
    _preparar_mini_4_examenes(mini_dir, raiz / "mini")
    corre_real = backtesting.corre
    visto: dict[str, dict] = {}

    def _corre_falso(cfg, **kw):
        res = corre_real(cfg, **kw)
        # Preguntas esperadas > 1 y una probabilidad de presencia distinta por arquetipo.
        res["p_base"] = {k: 1.5 for k in res["K"]}
        res["p_al_menos_uno"] = {k: 0.25 + 0.1 * i for i, k in enumerate(res["K"])}
        visto["res"] = res
        return res

    monkeypatch.setattr(backtesting, "corre", _corre_falso)
    res = backtesting_materia(
        "mini", raiz_trabajo=raiz, semilla=2026, n_simulaciones=300, n_rejilla=50,
        n_remuestras=200, escribir_salida=False,
    )
    fila = res["examenes"][0]
    k_lista = visto["res"]["K"]
    pres = visto["res"]["p_al_menos_uno"]
    obs = set(fila["arquetipos_observados"])
    brier = sum((pres[k] - (1.0 if k in obs else 0.0)) ** 2 for k in k_lista) / len(k_lista)
    assert fila["metricas"]["modelo"]["brier_arquetipos"] == pytest.approx(brier, abs=1e-6)
    logs = [
        -(
            (1.0 if k in obs else 0.0) * math.log(pres[k])
            + (0.0 if k in obs else 1.0) * math.log(1.0 - pres[k])
        )
        for k in k_lista
    ]
    assert fila["metricas"]["modelo"]["log_score"] == pytest.approx(
        sum(logs) / len(logs), abs=1e-6
    )
    # El MAE por unidad sigue usando las esperadas (p_base = 1.5 por arquetipo).
    det = fila["metricas"]["modelo"]["detalle_unidades"]
    assert det["u_ab"]["esperadas"] == pytest.approx(3.0, abs=1e-6)
