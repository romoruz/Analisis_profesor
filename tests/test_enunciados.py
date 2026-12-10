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


def test_fixture_real_gemini_cuatro_formatos_y_criterio_relativo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from analisis_profesor.enunciados import verificar_enunciados

    ruta_fixture = (
        Path(__file__).resolve().parents[1]
        / "tests"
        / "fixtures"
        / "enunciados"
        / "simulacros_gemini.md"
    )
    raiz = tmp_path / "trabajo"
    entregables = raiz / "estmat" / "entregables"
    entregables.mkdir(parents=True)
    (entregables / "SIMULACROS.md").write_text(
        ruta_fixture.read_text(encoding="utf-8"), encoding="utf-8"
    )

    res = verificar_enunciados("estmat", raiz_trabajo=raiz)
    assert res["n_verificados"] == 23
    assert res["n_ok"] == 21
    assert res["n_fallidos"] == 2
    assert res["sin_verificar"] == []
    assert res["valido"] is False

    # Acepta 1: las 2 colas binomiales salen incorrectas (0.2105 por ambos, 0.6138 por relativo)
    fallidos = [it for it in res["items"] if not it["ok"]]
    assert len(fallidos) == 2
    assert all(it["tipo"] == "prob_binomial" for it in fallidos)
    f_lo = next(it for it in fallidos if "0.2105" in it["expresion"])
    f_hi = next(it for it in fallidos if "0.6138" in it["expresion"])
    assert f_lo["esperado"] == pytest.approx(0.024417, abs=1e-4)
    assert f_lo["criterio_fallo"] == "absoluto y relativo"
    assert f_hi["esperado"] == pytest.approx(0.024722, abs=1e-4)
    assert f_hi["error_relativo"] == pytest.approx(0.01126, abs=1e-3)
    assert f_hi["criterio_fallo"] == "relativo"

    # Acepta 2: 6 cuantiles F, 2 acumuladas Poisson y 1 de chi2_10 salen correctos
    oks = [it for it in res["items"] if it["ok"]]
    assert sum(1 for it in oks if it["tipo"] == "cuantil_F") == 6
    assert sum(1 for it in oks if it["tipo"] == "prob_poisson") == 2
    assert sum(1 for it in oks if it["tipo"] == "prob_chi2") == 1

    monkeypatch.chdir(tmp_path)
    assert main(["verificar-enunciados", "estmat"]) == 1


def test_reporta_posibles_valores_sin_verificar_y_tol_relativa_probabilidades():
    from analisis_profesor.enunciados import analizar_enunciados_texto

    texto = (
        "## Pregunta 1\n"
        "- Formato raro: $f_{\\alpha; 2, 3} = 4.1234$ y $\\chi^2_{\\text{raro}} = 9.4877$.\n"
        "- Expresión simbólica (no numérica): $\\mathbb{P}_\\lambda(X = 0) = e^{-\\lambda}$.\n"
        "- Cuantil válido: $t_{12; 0.95} = 1.7823$.\n"
    )
    analisis = analizar_enunciados_texto(texto, fuente="prueba.md")
    assert len(analisis["items"]) == 1
    assert analisis["items"][0]["ok"] is True
    sin_ver = analisis["sin_verificar"]
    assert len(sin_ver) == 2
    assert all(s["linea"] == 2 for s in sin_ver)


def test_r3_1_tres_falsos_positivos_ronda3_pasan():
    """Criterio Acepta R3.1 / U.6: los 3 casos de la bitácora de ronda 3 pasan como correctos."""
    from analisis_profesor.enunciados import analizar_enunciados_texto

    texto = (
        "## Pregunta 1\n"
        "- Unicode: 1 − Φ(5.5023) ≈ 1.87 × 10⁻⁸ y 1 − Φ(1.8985) = 0.0288.\n"
        "- LaTeX: $1 - \\Phi(5.5023) \\approx 1.87 \\times 10^{-8}$ y "
        "$1 - \\Phi(1.8985) = 0.0288$.\n"
        "- Redondeo cola chi2: P(χ²₈₀ ≤ 40) = 0.0001 y "
        "$\\mathbb{P}(\\chi^2_{80} \\le 40) = 0.0001$.\n"
    )
    res = analizar_enunciados_texto(texto, fuente="ronda3.md")
    assert len(res["items"]) == 6
    assert all(it["ok"] for it in res["items"]), [it for it in res["items"] if not it["ok"]]
    assert res["sin_verificar"] == []


def test_u6_factores_financieros_y_errores():
    """Criterio Acepta U.6: a_{10|0.05} = 7.7217 OK y = 7.80 incorrecto, más v^n y (1+i)^n."""
    from analisis_profesor.enunciados import analizar_enunciados_texto

    texto = (
        "## Pregunta 1 (Actuaría)\n"
        "Con tasa efectiva $i = 0.05$:\n"
        "- Anualidad vencida correcta: $a_{\\overline{10}|0.05} = 7.7217$.\n"
        "- Anualidad vencida errónea: $a_{\\overline{10}|0.05} = 7.80$.\n"
        "- Anualidad anticipada correcta: $\\ddot{a}_{\\overline{10}|0.05} = 8.1078$.\n"
        "- Acumulación correcta: $(1 + 0.05)^{10} = 1.6289$.\n"
        "- Acumulación errónea: $(1 + 0.05)^{10} = 1.7000$.\n"
        "- Factor de descuento correcto: $v^{10} = 0.6139$.\n"
        "- Factor de descuento erróneo: $v^{10} = 0.6500$.\n"
    )
    res = analizar_enunciados_texto(texto, fuente="finanzas.md")
    por_linea = {it["linea"]: it for it in res["items"]}
    assert por_linea[3]["ok"] is True
    assert por_linea[3]["tipo"] == "anualidad"
    assert por_linea[4]["ok"] is False
    assert por_linea[4]["tipo"] == "anualidad"
    assert por_linea[5]["ok"] is True
    assert por_linea[6]["ok"] is True
    assert por_linea[7]["ok"] is False
    assert por_linea[8]["ok"] is True
    assert por_linea[9]["ok"] is False


def test_u6_no_regresion_notacion_cientifica_cuantiles_y_falsos_positivos():
    """Cubre los 5 casos borde auditados en U.6."""
    from analisis_profesor.enunciados import analizar_enunciados_texto

    texto = (
        "## Pregunta 1\n"
        "- Cuantiles en notación científica: $\\chi^2_{2; 0.0001} = 2.0001 \\times 10^{-4}$ y "
        "$F_{1, 10; 0.001} = 1.57 \\times 10^{-6}$.\n"
        "- Física/álgebra sin falsos positivos: $v_0^2 = 25$, $v_1^2 = 9$, "
        "y sumas $\\sum_{i=1}^{10} X_i$ con $i = 1, 2$.\n"
        "- Con coeficientes o cadenas aritméticas (no disparan falso positivo): "
        "$VP = 500 a_{\\overline{10}|0.05} = 3860.87$, "
        "$VF = 1000(1 + 0.05)^{10} = 1628.89$, "
        "$1 - v_{0.05}^{10} = 0.3861$, "
        "$0.1 - \\Phi(1.8985) = -0.8712$, "
        "$(1 + 0.05)^{10} = 1 + 0.6289 = 1.6289$.\n"
        "- $\\ddot a_{\\overline{10|}0.05} = 8.1078$.\n"
        "## Pregunta 2\n"
        "- Sin tasa de contexto -> sin_verificar: $a_{\\overline{10}|} = 7.7217$.\n"
        "- Sin verificar con notación científica: "
        "$\\chi^2_{\\text{raro}} = 1.87 \\times 10^{-8}$.\n"
    )
    res = analizar_enunciados_texto(texto, fuente="borde.md")
    assert all(it["ok"] for it in res["items"]), [it for it in res["items"] if not it["ok"]]
    assert len(res["items"]) == 3  # chi2 sci, F sci, \ddot a
    assert len(res["sin_verificar"]) == 2
    assert any("10^{-8}" in s["fragmento"] for s in res["sin_verificar"])

    # Incisos, listas numeradas, negritas, segunda oración, cadenas `1 - P(...)` y `1 - Phi(k-1)`
    texto2 = (
        "## Pregunta 3\n"
        "(a) $a_{\\overline{10}|0.05} = 7.80$.\n"
        "1. **$a_{\\overline{10}|0.05} = 7.80$**\n"
        "* $t_{12; 0.95} = 9.9999$.\n"
        "Con $i = 0.05$. $v^{10} = 0.6500$.\n"
        "Sea $X \\sim \\text{Bin}(10, 0.5)$: $P(X \\ge 1) = 1 - P(X = 0) = 0.9990$.\n"
        "Simbólico: $1 - \\Phi(k - 1) = 0.6388$.\n"
    )
    res2 = analizar_enunciados_texto(texto2, fuente="prosa.md")
    fallidos = [it for it in res2["items"] if not it["ok"]]
    assert len(fallidos) == 4  # (a), 1., *, v^{10}
    assert any("1 - \\Phi(k - 1)" in s["fragmento"] for s in res2["sin_verificar"])


@pytest.mark.parametrize(
    "asignacion",
    ["P_0 = 40", "P_w = 8", "P_f = 8", "t_b = 10", "P_p = 8", "P_{max} = 8"],
)
def test_u10_6_asignaciones_de_variables_no_son_sin_verificar(asignacion: str):
    """U.10.6: variables de potencia/tiempo con subíndice simple no son cuantiles ni p-values."""
    from analisis_profesor.enunciados import analizar_enunciados_texto

    for texto in (
        f"## Pregunta 1\n- Potencia: ${asignacion}$ kW.\n",
        f"## Pregunta 1\n- Datos: {asignacion} y $i = 2$.\n",
    ):
        res = analizar_enunciados_texto(texto, fuente="fisica.md")
        assert res["sin_verificar"] == []
        assert res["items"] == []


def test_u10_6_subindices_de_cuantil_siguen_marcandose():
    from analisis_profesor.enunciados import analizar_enunciados_texto

    texto = (
        "## Pregunta 1\n"
        "- $z_{\\alpha/2} = 1.96$.\n"
        "- $t_{0.975} = 2.26$.\n"
        "- $t_{12} = 1.7$.\n"
        "- $f_{\\alpha; 2, 3} = 4.1234$.\n"
    )
    res = analizar_enunciados_texto(texto, fuente="stats.md")
    assert sorted(s["linea"] for s in res["sin_verificar"]) == [2, 3, 4, 5]
