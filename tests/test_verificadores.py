import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from analisis_profesor.cli import main


def test_distribuciones_cerradas_integra_momento_cuantil():
    from analisis_profesor.verificadores import cerca, cuantil, integra_a_uno, momento

    # 1. Exponencial(lambda = 2.5) en [0, inf)
    lam = 2.5
    pdf_exp = lambda x: lam * math.exp(-lam * x) if x >= 0 else 0.0  # noqa: E731
    cdf_exp = lambda x: 1.0 - math.exp(-lam * x) if x >= 0 else 0.0  # noqa: E731
    assert integra_a_uno(pdf_exp, 0.0, math.inf)
    assert cerca(momento(pdf_exp, 1, 0.0, math.inf), 1.0 / lam, 1e-4)
    assert cerca(momento(pdf_exp, 2, 0.0, math.inf), 2.0 / (lam**2), 1e-4)
    assert cerca(cuantil(cdf_exp, 0.8), -math.log(0.2) / lam, 1e-5)

    # 2. Normal(mu = 3.0, sigma = 2.0) en (-inf, inf)
    mu, sigma = 3.0, 2.0
    pdf_norm = (  # noqa: E731
        lambda x: math.exp(-0.5 * ((x - mu) / sigma) ** 2) / (sigma * math.sqrt(2.0 * math.pi))
    )
    cdf_norm = lambda x: 0.5 * (1.0 + math.erf((x - mu) / (sigma * math.sqrt(2.0))))  # noqa: E731
    assert integra_a_uno(pdf_norm, -math.inf, math.inf)
    assert cerca(momento(pdf_norm, 1, -math.inf, math.inf), mu, 1e-4)
    assert cerca(momento(pdf_norm, 2, -math.inf, math.inf), mu**2 + sigma**2, 1e-3)
    assert cerca(cuantil(cdf_norm, 0.975), mu + 1.95996398454 * sigma, 1e-4)

    # 3. Gamma(alpha = 3.0, beta = 2.0) en [0, inf)
    alpha, beta = 3.0, 2.0
    norm_g = (beta**alpha) / math.gamma(alpha)
    pdf_gamma = (  # noqa: E731
        lambda x: norm_g * (x ** (alpha - 1.0)) * math.exp(-beta * x) if x > 0 else 0.0
    )
    assert integra_a_uno(pdf_gamma, 0.0, math.inf)
    assert cerca(momento(pdf_gamma, 1, 0.0, math.inf), alpha / beta, 1e-4)
    assert cerca(momento(pdf_gamma, 2, 0.0, math.inf), alpha * (alpha + 1.0) / (beta**2), 1e-4)
    assert cerca(momento(pdf_gamma, -1, 0.0, math.inf), beta / (alpha - 1.0), 1e-4)

    # 4. Beta(a = 2.0, b = 5.0) en [0, 1]
    a_p, b_p = 2.0, 5.0
    norm_b = math.gamma(a_p + b_p) / (math.gamma(a_p) * math.gamma(b_p))
    pdf_beta = (  # noqa: E731
        lambda x: norm_b * (x ** (a_p - 1.0)) * ((1.0 - x) ** (b_p - 1.0)) if 0 < x < 1 else 0.0
    )
    assert integra_a_uno(pdf_beta, 0.0, 1.0)
    assert cerca(momento(pdf_beta, 1, 0.0, 1.0), a_p / (a_p + b_p), 1e-5)
    assert not cerca(momento(pdf_beta, 1, 0.0, 1.0), 0.5, 1e-3)

    # 5. Lognormal estándar con CDF que falla en x <= 0 (soporte estrictamente positivo)
    cdf_ln = lambda x: 0.5 * (1.0 + math.erf(math.log(x) / math.sqrt(2.0)))  # noqa: E731
    assert cerca(cuantil(cdf_ln, 0.5), 1.0, 1e-5)
    assert cerca(cuantil(cdf_ln, 0.841344746), math.e, 1e-4)

    # 6. Intervalos con NaN, divergencias (Cauchy) o cotas invertidas deben fallar explícitamente
    with pytest.raises(ValueError):
        integra_a_uno(pdf_exp, math.nan, 1.0)
    with pytest.raises(ValueError):
        integra_a_uno(pdf_exp, 2.0, 1.0)
    with pytest.raises(ValueError):
        momento(lambda x: 1.0 / (math.pi * (1.0 + x**2)), 1, -math.inf, math.inf)


def test_emv_numerico_exponencial_normal_y_errores():
    from analisis_profesor.verificadores import cerca, emv_numerico

    # Exponencial: MLE exacto = n / sum(x) (también con escalar numpy)
    datos_exp = [0.4, 0.8, 1.2, 0.6, 1.0]
    n_exp = len(datos_exp)
    sum_exp = sum(datos_exp)

    def ll_exp(lam: float) -> float:
        if lam <= 0:
            return float("-inf")
        return n_exp * math.log(lam) - lam * sum_exp

    lam_hat = emv_numerico(ll_exp, np.int64(1))
    assert cerca(lam_hat, n_exp / sum_exp, 1e-4)

    # Normal: MLE exacto = [media, desviacion_mle]
    datos_norm = [2.0, 4.0, 5.0, 5.0, 6.0, 8.0]
    mu_exacto = sum(datos_norm) / len(datos_norm)
    sigma_exacto = math.sqrt(sum((x - mu_exacto) ** 2 for x in datos_norm) / len(datos_norm))

    def ll_norm(params) -> float:
        mu_p, sig_p = float(params[0]), float(params[1])
        if sig_p <= 0:
            return float("-inf")
        return sum(
            -math.log(sig_p) - 0.5 * math.log(2.0 * math.pi) - 0.5 * ((x - mu_p) / sig_p) ** 2
            for x in datos_norm
        )

    theta_hat = emv_numerico(ll_norm, [4.0, 1.0])
    assert cerca(theta_hat, [mu_exacto, sigma_exacto], 1e-3)

    with pytest.raises(ValueError, match="no es finita en x0"):
        emv_numerico(ll_exp, -1.0)
    with pytest.raises(ValueError, match="no convergió"):
        emv_numerico(lambda x: float(x), 0.0)


def test_es_optimo_lp_problema_de_libro_y_variantes():
    from analisis_profesor.verificadores import es_optimo_lp

    # Problema clásico de Hillier & Lieberman:
    # max 3*x1 + 5*x2 (min -3*x1 - 5*x2) s.a. x1 <= 4, 2*x2 <= 12, 3*x1 + 2*x2 <= 18, x >= 0
    c = [-3.0, -5.0]
    a_ub = [
        [1.0, 0.0],
        [0.0, 2.0],
        [3.0, 2.0],
    ]
    b_ub = [4.0, 12.0, 18.0]

    assert es_optimo_lp(c, a_ub, b_ub, [2.0, 6.0]) is True
    assert es_optimo_lp(c, a_ub, b_ub, [0.0, 6.0]) is False  # factible, no óptimo (-30 vs -36)
    assert es_optimo_lp(c, a_ub, b_ub, [4.0, 6.0]) is False  # infactible (3*4 + 2*6 = 24 > 18)

    # Igualdades + cotas específicas
    assert es_optimo_lp(
        [1.0, 2.0], None, None, [2.0, 1.0], A_eq=[[1.0, 1.0]], b_eq=[3.0], bounds=[(0, 2), (1, 5)]
    ) is True
    assert es_optimo_lp(
        [1.0, 2.0], None, None, [1.5, 1.5], A_eq=[[1.0, 1.0]], b_eq=[3.0], bounds=[(0, 2), (1, 5)]
    ) is False

    with pytest.raises(ValueError):
        es_optimo_lp(c, a_ub, None, [2.0, 6.0])


def test_edo_numerica_escalar_t0_y_sistema():
    from analisis_profesor.verificadores import cerca, edo_numerica

    # EDO escalar con entero numpy: y'(t) = -2*y(t), y(0) = 3 -> y(1) = 3*exp(-2)
    y_t = edo_numerica(lambda _t, y: -2.0 * y, 3.0, np.int64(1))
    assert cerca(y_t, 3.0 * math.exp(-2.0), 1e-4)

    # Secuencia que NO inicia en t0=0 debe integrar desde t0=0 hasta [1.0, 2.0]
    y_seq = edo_numerica(lambda _t, y: y, 1.0, [1.0, 2.0])
    assert len(y_seq) == 2
    assert cerca(y_seq, [math.e, math.e**2], 1e-4)

    # Punto único igual a t0
    y_cero = edo_numerica(lambda _t, y: y, 5.0, [0.0])
    assert cerca(y_cero, [5.0], 1e-8)

    # Oscilador armónico: y1' = y2, y2' = -y1, y(0) = [1, 0] -> y(t) = [cos(t), -sin(t)]
    sol = edo_numerica(lambda _t, y: [y[1], -y[0]], [1.0, 0.0], [0.0, 0.5, 1.0])
    assert len(sol) == 3
    assert cerca(sol[-1], [math.cos(1.0), -math.sin(1.0)], 1e-4)


def test_prob_mc_reproducible_y_cobertura_200_replicas():
    from analisis_profesor.verificadores import prob_mc

    r1 = prob_mc(lambda rng: rng.exponential(1.0), lambda x: x > 1.0, n=500, semilla=2026)
    r2 = prob_mc(lambda rng: rng.exponential(1.0), lambda x: x > 1.0, n=500, semilla=2026)
    assert r1["estimacion"] == r2["estimacion"]
    assert r1["ic"] == r2["ic"]

    p_real = 0.3
    cubiertos = 0
    n_replicas = 200
    for sem in range(1, n_replicas + 1):
        res = prob_mc(
            lambda rng: rng.random(),
            lambda u: u < p_real,
            n=200,
            semilla=sem,
        )
        lo, hi = res["ic"]
        if lo <= p_real <= hi:
            cubiertos += 1

    cobertura = cubiertos / n_replicas
    assert 0.85 <= cobertura <= 0.95, f"Cobertura fuera de [0.85, 0.95]: {cobertura:.3f}"


def test_importable_desde_ap_verificar_en_subproceso(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from analisis_profesor.banco import EjercicioBanco, escribir_banco

    carpeta = tmp_path / "trabajo" / "verif_g7"
    carpeta.mkdir(parents=True)
    bloque = (
        "import math\n"
        "from analisis_profesor.verificadores import cerca, integra_a_uno, momento\n"
        "pdf = lambda x: 2.0 * math.exp(-2.0 * x) if x >= 0 else 0.0\n"
        "assert integra_a_uno(pdf, 0.0, math.inf)\n"
        "assert cerca(momento(pdf, 1, 0.0, math.inf), 0.5, 1e-4)\n"
    )
    escribir_banco(
        [
            EjercicioBanco(
                id="EJ-1",
                arquetipo="A",
                nivel="nueva",
                enunciado="Verifica Exp(2).",
                verificacion=bloque,
            )
        ],
        carpeta / "08_banco.md",
    )

    monkeypatch.chdir(tmp_path)
    assert main(["verificar", "verif_g7"]) == 0

    raiz_repo = Path(__file__).resolve().parents[1]
    proc = subprocess.run(
        [sys.executable, "-I", str(raiz_repo / "ap.py"), "verificar", "verif_g7"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
