import json
from pathlib import Path

import pytest
from scipy import stats

from analisis_profesor.cli import main


def _construir_28_cuantiles_correctos() -> str:
    # 28 enunciados de cuantiles exactos (7 t, 7 chi2, 6 F, 4 z, 4 Phi) redondeados a 4 decimales
    lineas = ["# Simulacros de prueba", ""]
    t_specs = [(0.025, 19), (0.05, 14), (0.01, 24), (0.005, 9), (0.975, 12), (0.025, 8), (0.05, 29)]
    for p, df in t_specs:
        v = stats.t.isf(p, df) if p < 0.5 else stats.t.ppf(p, df)
        lineas.append(f"- Valor crítico $t_{{{p}, {df}}} = {v:.4f}$.")

    chi_specs = [
        (0.05, 10), (0.95, 12), (0.025, 10), (0.975, 10), (0.01, 15), (0.05, 12), (0.99, 8)
    ]
    for i, (p, df) in enumerate(chi_specs):
        v = stats.chi2.isf(p, df) if i % 2 == 0 else stats.chi2.ppf(p, df)
        lineas.append(f"- Cuantil $\\chi^2_{{{df}, {p}}} = {v:.4f}$.")

    f_specs = [
        (0.05, 4, 10), (0.01, 5, 12), (0.95, 3, 15), (0.025, 6, 8), (0.05, 2, 20), (0.99, 4, 9)
    ]
    for p, d1, d2 in f_specs:
        v = stats.f.isf(p, d1, d2) if p < 0.5 else stats.f.ppf(p, d1, d2)
        lineas.append(f"- Tabla $F_{{{d1}, {d2}; {p}}} = {v:.4f}$.")

    z_specs = [0.025, 0.05, 0.975, 0.005]
    for p in z_specs:
        v = stats.norm.isf(p) if p < 0.5 else stats.norm.ppf(p)
        lineas.append(f"- Cuantil normal $z_{{{p}}} = {v:.4f}$.")

    phi_xs = [-1.96, 0.0, 1.28, 1.96]
    for x in phi_xs:
        v = stats.norm.cdf(x)
        lineas.append(f"- $\\Phi({x}) = {v:.4f}$.")

    return "\n".join(lineas) + "\n"


def test_verificar_enunciados_28_cuantiles_gemini_y_distribuciones_pasan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from analisis_profesor.enunciados import verificar_enunciados

    raiz = tmp_path / "trabajo"
    entregables = raiz / "estmat" / "entregables"
    entregables.mkdir(parents=True)

    sim_md = _construir_28_cuantiles_correctos()
    sim_md += (
        "\n## Probabilidades en enunciados\n"
        f"- Sea $X \\sim \\text{{Binomial}}(10, 0.5)$: "
        f"$P(X = 5) = {stats.binom.pmf(5, 10, 0.5):.4f}$, "
        f"$P(X \\ge 8) = {stats.binom.sf(7, 10, 0.5):.4f}$.\n"
        f"- Sea $Y \\sim \\text{{Poisson}}(3.5)$: "
        f"$P(Y \\le 2) = {stats.poisson.cdf(2, 3.5):.4f}$, "
        f"$P(Y > 5) = {stats.poisson.sf(5, 3.5):.4f}$.\n"
        f"- Sea $W \\sim \\chi^2_{{10}}$: "
        f"$P(W > 18.307) = {stats.chi2.sf(18.307, 10):.4f}$.\n"
    )
    (entregables / "SIMULACROS.md").write_text(sim_md, encoding="utf-8")

    # También lee la guía completa o parcial
    lo_cp = stats.beta.ppf(0.025, 10, 16)
    hi_cp = stats.beta.ppf(0.975, 11, 15)
    lo_pe = stats.chi2.ppf(0.025, 16) / 2.0
    hi_pe = stats.chi2.ppf(0.975, 18) / 2.0
    (entregables / "GUIA_PARCIAL.md").write_text(
        f"IC de Clopper-Pearson (95 %) para n = 25, s = 10: ({lo_cp:.4f}, {hi_cp:.4f}).\n"
        f"IC de Poisson exacto (95 %) con k = 8: ({lo_pe:.4f}, {hi_pe:.4f}).\n",
        encoding="utf-8",
    )

    res = verificar_enunciados("estmat", raiz_trabajo=raiz)
    assert res["valido"] is True
    assert res["n_fallidos"] == 0
    assert res["n_verificados"] >= 35

    monkeypatch.chdir(tmp_path)
    assert main(["verificar-enunciados", "estmat"]) == 0
    assert (raiz / "estmat" / "13_verificacion_enunciados.json").is_file()


def test_verificar_enunciados_detecta_clopper_pearson_gemini_y_errores(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
):
    raiz = tmp_path / "trabajo"
    entregables = raiz / "estmat" / "entregables"
    entregables.mkdir(parents=True)

    # Caso exacto de la bitácora / ROADMAP H.3: Clopper-Pearson n=25, s=10 dice (0.2105, 0.6138)
    # Exactos: (0.2113, 0.6133). Además un cuantil t incorrecto y Poisson erróneo.
    (entregables / "SIMULACROS.md").write_text(
        "# Simulacro 4-P1\n"
        "Para n = 25 y s = 10 éxitos, el intervalo exacto de Clopper-Pearson al 95 % es "
        "(0.2105, 0.6138).\n"
        "Además $t_{0.025, 19} = 2.1500$.\n"
        "Si $X \\sim \\text{Poisson}(4)$, entonces $P(X = 2) = 0.2500$.\n"
        "Con Poisson exacto (95 %) para k = 6 eventos, límites (1.9000, 13.0000).\n",
        encoding="utf-8",
    )

    monkeypatch.chdir(tmp_path)
    rc = main(["verificar-enunciados", "estmat"])
    assert rc == 1
    salida = capsys.readouterr().out
    assert "clopper_pearson" in salida.lower() or "clopper" in salida.lower()

    reporte = json.loads(
        (raiz / "estmat" / "13_verificacion_enunciados.json").read_text(encoding="utf-8")
    )
    assert reporte["valido"] is False
    fallidos = [it for it in reporte["items"] if not it["ok"]]
    tipos_fallo = {it["tipo"] for it in fallidos}
    assert {"clopper_pearson", "cuantil_t", "prob_poisson", "poisson_exacto"} <= tipos_fallo
    cp = next(it for it in fallidos if it["tipo"] == "clopper_pearson")
    assert cp["esperado"][0] == pytest.approx(0.2113, abs=1e-4)
    assert cp["esperado"][1] == pytest.approx(0.6133, abs=1e-4)
