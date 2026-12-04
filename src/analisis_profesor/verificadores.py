"""Herramientas numéricas reproducibles para bloques `verificacion` (G.7).

Usa únicamente librería estándar, `numpy` y `scipy` a nivel módulo (`sympy` es
opcional dentro de funciones concretas), siguiendo las reglas de portabilidad
del kit (`AGENTS.md`).
"""
from __future__ import annotations

import inspect
import math
import numbers
import random
import warnings
from collections.abc import Callable, Sequence
from typing import Any

try:
    import numpy as np
except ImportError:  # pragma: no cover - entorno puro sin numpy
    np = None  # type: ignore[assignment]

try:
    from scipy import integrate, optimize
except ImportError:  # pragma: no cover - entorno puro sin scipy
    integrate = None  # type: ignore[assignment]
    optimize = None  # type: ignore[assignment]

from analisis_profesor.estadistica import intervalo_jeffreys


def _es_escalar_real(val: Any) -> bool:
    return isinstance(val, numbers.Real) and not isinstance(val, bool)


def _requiere_scipy(nombre: str) -> tuple[Any, Any, Any]:
    if np is None or integrate is None or optimize is None:
        raise ImportError(
            f"`{nombre}` requiere numpy y scipy instalados "
            "(ejecuta en el entorno completo o sandbox mínimo)."
        )
    return np, integrate, optimize


def _validar_intervalo_quad(a: float, b: float) -> tuple[float, float]:
    lo, hi = float(a), float(b)
    if math.isnan(lo) or math.isnan(hi):
        raise ValueError(f"Intervalo inválido con NaN: a={a}, b={b}")
    if lo > hi:
        raise ValueError(f"Intervalo inválido: a={lo} > b={hi}")
    return lo, hi


def _integrar_quad(
    sci_int: Any,
    func: Callable[[float], float],
    lo: float,
    hi: float,
    *,
    etiqueta: str,
) -> float:
    avisos_int = getattr(sci_int, "IntegrationWarning", Warning)
    with warnings.catch_warnings(record=True) as registro:
        warnings.simplefilter("always", avisos_int)
        val, err = sci_int.quad(func, lo, hi)
    hubo_aviso_quad = any(issubclass(w.category, avisos_int) for w in registro)
    if (
        hubo_aviso_quad
        or not math.isfinite(float(val))
        or not math.isfinite(float(err))
        or float(err) > max(1e-2, 1e-2 * abs(float(val)))
    ):
        raise ValueError(
            f"{etiqueta}: la integral no convergió con precisión suficiente "
            f"(val={val}, err={err})"
        )
    return float(val)


def _a_lista_floats(val: float | Sequence[float] | Any) -> list[float]:
    if np is not None and isinstance(val, np.ndarray):
        return [float(x) for x in val.ravel()]
    if isinstance(val, Sequence) and not isinstance(val, (str, bytes)):
        out: list[float] = []
        for el in val:
            out.extend(_a_lista_floats(el))
        return out
    return [float(val)]


def cerca(
    a: float | Sequence[float] | Any,
    b: float | Sequence[float] | Any,
    tol: float = 1e-4,
) -> bool:
    """Comprueba que `a` y `b` difieran a lo más en `tol` componente a componente.

    Fuente: comparación numérica estándar con tolerancia absoluta (`abs(a - b) <= tol`).
    """
    if tol < 0 or math.isnan(float(tol)):
        raise ValueError(f"tol debe ser >= 0 y finito (llegó {tol})")
    va = _a_lista_floats(a)
    vb = _a_lista_floats(b)
    if len(va) != len(vb):
        return False
    return all(
        math.isfinite(x) and math.isfinite(y) and abs(x - y) <= tol
        for x, y in zip(va, vb, strict=True)
    )


def integra_a_uno(
    f: Callable[[float], float],
    a: float = -math.inf,
    b: float = math.inf,
    *,
    tol: float = 1e-3,
) -> bool:
    """Verifica numéricamente si $\\int_a^b f(x)\\,dx = 1$ dentro de `tol`.

    Fuente: cuadratura adaptativa de Gauss-Kronrod (`scipy.integrate.quad`, Piessens et al. 1983).
    """
    _, sci_int, _ = _requiere_scipy("integra_a_uno")
    lo, hi = _validar_intervalo_quad(a, b)
    val = _integrar_quad(sci_int, lambda x: float(f(x)), lo, hi, etiqueta="integra_a_uno")
    return abs(val - 1.0) <= tol


def momento(
    f: Callable[[float], float],
    k: int | float,
    a: float = -math.inf,
    b: float = math.inf,
) -> float:
    """Calcula el momento crudo $E[X^k] = \\int_a^b x^k f(x)\\,dx$.

    Fuente: cuadratura adaptativa (`scipy.integrate.quad`, Piessens et al. 1983).
    """
    _, sci_int, _ = _requiere_scipy("momento")
    lo, hi = _validar_intervalo_quad(a, b)
    if not _es_escalar_real(k) or not math.isfinite(float(k)):
        raise ValueError(f"k debe ser un número real finito (llegó {k!r})")

    def _integrando(x: float) -> float:
        y = (float(x) ** k) * float(f(x))
        if isinstance(y, complex) or not _es_escalar_real(y):
            raise ValueError(f"Integrando no real en x={x} para k={k}")
        return float(y)

    if lo < 0.0 < hi and (math.isinf(lo) or math.isinf(hi)):
        # Para integrales impropias bilaterales exige convergencia en ambas colas (evita valor
        # principal simétrico 0 en momentos inexistentes como Cauchy).
        izq = _integrar_quad(sci_int, _integrando, lo, 0.0, etiqueta="momento")
        der = _integrar_quad(sci_int, _integrando, 0.0, hi, etiqueta="momento")
        return float(izq + der)

    return _integrar_quad(sci_int, _integrando, lo, hi, etiqueta="momento")


def emv_numerico(
    loglik: Callable[[Any], float],
    x0: float | Sequence[float],
    *,
    bounds: Sequence[tuple[float | None, float | None]] | None = None,
) -> float | Any:
    """Maximiza numéricamente `loglik(theta)` partiendo de `x0`.

    Fuente: optimización Nelder-Mead / L-BFGS-B sobre `-loglik` (`scipy.optimize.minimize`,
    Nelder & Mead 1965; Byrd et al. 1995).
    """
    np_mod, _, sci_opt = _requiere_scipy("emv_numerico")
    es_escalar = _es_escalar_real(x0)
    x0_arr = np_mod.asarray([float(x0)] if es_escalar else x0, dtype=float)
    if x0_arr.ndim != 1 or x0_arr.size == 0:
        raise ValueError("x0 debe ser un escalar o vector 1D no vacío.")

    try:
        ll_inicial = float(loglik(float(x0_arr[0]) if es_escalar else x0_arr))
    except (ValueError, ZeroDivisionError, OverflowError) as exc:
        raise ValueError(f"emv_numerico: loglik falló en x0={x0}: {exc}") from exc
    if not math.isfinite(ll_inicial):
        raise ValueError(f"emv_numerico: loglik no es finita en x0={x0} (dio {ll_inicial})")

    def _neg_ll(theta: Any) -> float:
        arg = float(theta[0]) if es_escalar else theta
        try:
            val = float(loglik(arg))
        except (ValueError, ZeroDivisionError, OverflowError):
            return 1e30
        if not math.isfinite(val):
            return 1e30
        return -val

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        if bounds is not None:
            res = sci_opt.minimize(_neg_ll, x0_arr, method="L-BFGS-B", bounds=list(bounds))
        else:
            res = sci_opt.minimize(
                _neg_ll,
                x0_arr,
                method="Nelder-Mead",
                options={"xatol": 1e-8, "fatol": 1e-8, "maxiter": 2000 * len(x0_arr)},
            )
    escala_x0 = max(1.0, float(np_mod.max(np_mod.abs(x0_arr))))
    if (
        not res.success
        or not bool(np_mod.all(np_mod.isfinite(res.x)))
        or float(np_mod.max(np_mod.abs(res.x))) > 1e30 * escala_x0
        or not math.isfinite(float(res.fun))
        or float(res.fun) >= 1e29
    ):
        raise ValueError(f"emv_numerico no convergió: {res.message}")
    return float(res.x[0]) if es_escalar else res.x


def _acepta_rng(fn: Callable[..., Any]) -> bool:
    try:
        params = inspect.signature(fn).parameters.values()
    except (TypeError, ValueError):
        return True
    pos = [
        p
        for p in params
        if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    ]
    has_var = any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in params)
    return bool(pos or has_var)


def prob_mc(
    simular: Callable[..., Any],
    evento: Callable[[Any], bool],
    n: int = 1000,
    semilla: int = 2026,
    *,
    nivel: float = 0.90,
) -> dict[str, Any]:
    """Estima $P(\\text{evento})$ por Monte Carlo e intervalo creíble de Jeffreys.

    Fuente: intervalo binomial de Jeffreys con prior $\\text{Beta}(x+1/2, n-x+1/2)$
    (Brown, Cai & DasGupta 2001; `docs/METODOLOGIA_ESTADISTICA.md` §1). Nivel por defecto 90 %.
    """
    if n <= 0:
        raise ValueError(f"n debe ser > 0 (llegó {n})")
    if not (0.0 < nivel < 1.0):
        raise ValueError(f"nivel debe estar en (0, 1) (llegó {nivel})")

    pasa_rng = _acepta_rng(simular)
    if np is not None:
        rng: Any = np.random.default_rng(semilla)
    else:
        rng = random.Random(semilla)

    exitos = 0
    for _ in range(n):
        muestra = simular(rng) if pasa_rng else simular()
        if evento(muestra):
            exitos += 1

    est = exitos / n
    ic_res = intervalo_jeffreys(exitos, n, nivel=nivel)
    return {
        "estimacion": float(est),
        "p": float(est),
        "ic": [float(ic_res["ic"][0]), float(ic_res["ic"][1])],
        "nivel": float(nivel),
        "exitos": int(exitos),
        "n": int(n),
    }


def _evaluar_cdf_seguro(
    f_cdf: Callable[[float], float], p: float, x: float
) -> float | None:
    try:
        val = float(f_cdf(x))
    except (ValueError, ZeroDivisionError, OverflowError):
        return None
    if not math.isfinite(val):
        return None
    return val - float(p)


def cuantil(
    f_cdf: Callable[[float], float],
    p: float,
    *,
    a: float = -100.0,
    b: float = 100.0,
    tol: float = 1e-7,
) -> float:
    """Invierte numéricamente la función de distribución $F(x) = p$ con `brentq`.

    Fuente: método de Brent (1973) implementado en `scipy.optimize.brentq`.
    """
    _, _, sci_opt = _requiere_scipy("cuantil")
    if not (0.0 < p < 1.0):
        raise ValueError(f"p debe estar en (0, 1) (llegó {p})")

    lo = float(a)
    hi = float(b)
    if math.isnan(lo) or math.isnan(hi) or lo >= hi:
        raise ValueError(f"Corchete inválido: a={a}, b={b}")

    # Si F(0) <= p conviene usar 0 como base; si la CDF no está definida en <= 0
    # (p. ej. lognormal con math.log(x)), probar puntos pequeños dentro del soporte positivo.
    candidatos_pos = (0.0, 1e-12, 1e-9, 1e-6, 1e-4, 1e-2, 0.1, 0.5, 1.0)
    g_lo = _evaluar_cdf_seguro(f_cdf, p, lo)
    if g_lo is None or g_lo > 0.0:
        for cand in candidatos_pos:
            if cand > hi:
                break
            g_cand = _evaluar_cdf_seguro(f_cdf, p, cand)
            if g_cand is not None and g_cand <= 0.0:
                lo, g_lo = cand, g_cand
                break

    if g_lo is not None and g_lo > 0.0:
        for _ in range(40):
            cand = -1.0 if lo >= 0.0 else lo * 2.0
            g_cand = _evaluar_cdf_seguro(f_cdf, p, cand)
            if g_cand is None:
                break
            lo, g_lo = cand, g_cand
            if g_lo <= 0.0:
                break

    if g_lo is None or g_lo > 0.0:
        raise ValueError(f"No se pudo acotar límite inferior para p={p}.")

    g_hi = _evaluar_cdf_seguro(f_cdf, p, hi)
    for _ in range(40):
        if g_hi is not None and g_hi >= 0.0:
            break
        hi = 1.0 if hi <= 0.0 else hi * 2.0
        g_hi = _evaluar_cdf_seguro(f_cdf, p, hi)
    if g_hi is None or g_hi < 0.0:
        raise ValueError(f"No se pudo acotar límite superior para p={p}.")

    return float(sci_opt.brentq(lambda x: float(f_cdf(x)) - float(p), lo, hi, xtol=tol))


def es_optimo_lp(
    c: Sequence[float] | Any,
    A: Sequence[Sequence[float]] | Any | None,
    b: Sequence[float] | Any | None,
    x: Sequence[float] | Any,
    *,
    A_eq: Sequence[Sequence[float]] | Any | None = None,
    b_eq: Sequence[float] | Any | None = None,
    bounds: Any = (0, None),
    tol: float = 1e-5,
) -> bool:
    """Verifica si `x` es factible y óptimo para $\\min c^\\top x$ sujeto a $Ax \\le b$.

    Fuente: programación lineal con método símplex/HiGHS (`scipy.optimize.linprog`,
    Huangfu & Hall 2018).
    """
    np_mod, _, sci_opt = _requiere_scipy("es_optimo_lp")
    if (A is None) != (b is None):
        raise ValueError("Si proporcionas `A`, también debes proporcionar `b` (y viceversa).")
    if (A_eq is None) != (b_eq is None):
        raise ValueError("Si proporcionas `A_eq`, también debes proporcionar `b_eq` (y viceversa).")

    c_arr = np_mod.asarray(c, dtype=float)
    x_arr = np_mod.asarray(x, dtype=float)
    if c_arr.ndim != 1 or x_arr.shape != c_arr.shape:
        return False
    if not bool(np_mod.all(np_mod.isfinite(x_arr))):
        return False

    if bounds is not None:
        if (
            isinstance(bounds, tuple)
            and len(bounds) == 2
            and not isinstance(bounds[0], (tuple, list, np_mod.ndarray))
        ):
            pares = [bounds] * len(x_arr)
        else:
            pares = list(bounds)
        if len(pares) != len(x_arr):
            return False
        for xi, (lo, hi) in zip(x_arr, pares, strict=True):
            if lo is not None and xi < float(lo) - tol:
                return False
            if hi is not None and xi > float(hi) + tol:
                return False

    a_ub = np_mod.asarray(A, dtype=float) if A is not None and len(A) > 0 else None
    b_ub = np_mod.asarray(b, dtype=float) if b is not None and len(b) > 0 else None
    if a_ub is not None and b_ub is not None and not bool(np_mod.all(a_ub @ x_arr <= b_ub + tol)):
        return False

    a_eq_arr = np_mod.asarray(A_eq, dtype=float) if A_eq is not None and len(A_eq) > 0 else None
    b_eq_arr = np_mod.asarray(b_eq, dtype=float) if b_eq is not None and len(b_eq) > 0 else None
    if (
        a_eq_arr is not None
        and b_eq_arr is not None
        and not bool(np_mod.all(np_mod.abs(a_eq_arr @ x_arr - b_eq_arr) <= tol))
    ):
        return False

    res = sci_opt.linprog(
        c_arr, A_ub=a_ub, b_ub=b_ub, A_eq=a_eq_arr, b_eq=b_eq_arr, bounds=bounds, method="highs"
    )
    if not res.success or res.fun is None:
        return False
    obj_x = float(c_arr @ x_arr)
    obj_opt = float(res.fun)
    return abs(obj_x - obj_opt) <= tol * max(1.0, abs(obj_opt))


def _resolver_rama_ivp(
    sci_int: Any,
    rhs: Callable[[float, Any], Any],
    y0_arr: Any,
    t0_f: float,
    puntos: Sequence[float],
    *,
    rtol: float,
    atol: float,
) -> Any:
    if not puntos:
        return []
    ordenadas = sorted(puntos, reverse=puntos[0] < t0_f)
    t_fin = float(ordenadas[-1])
    if t_fin == t0_f:
        return [y0_arr.copy() for _ in puntos]
    sol = sci_int.solve_ivp(
        rhs, (t0_f, t_fin), y0_arr, t_eval=ordenadas, rtol=rtol, atol=atol
    )
    if not sol.success:
        raise RuntimeError(f"edo_numerica falló: {sol.message}")
    por_t = {val_t: sol.y[:, idx] for idx, val_t in enumerate(ordenadas)}
    return [por_t[val_t] for val_t in puntos]


def edo_numerica(
    f: Callable[[float, Any], Any],
    y0: float | Sequence[float] | Any,
    t: float | Sequence[float],
    *,
    t0: float = 0.0,
    rtol: float = 1e-7,
    atol: float = 1e-9,
) -> float | Any:
    """Integra numéricamente la EDO $y'(t) = f(t, y)$ desde $y(t_0) = y_0$.

    Fuente: método explícito de Runge-Kutta Dormand-Prince RK45 (`scipy.integrate.solve_ivp`,
    Dormand & Prince 1980).
    """
    np_mod, sci_int, _ = _requiere_scipy("edo_numerica")
    es_y_escalar = _es_escalar_real(y0)
    y0_arr = np_mod.asarray([float(y0)] if es_y_escalar else y0, dtype=float)
    if y0_arr.ndim != 1 or y0_arr.size == 0:
        raise ValueError("y0 debe ser un escalar o vector 1D no vacío.")

    def _rhs(tau: float, y: Any) -> Any:
        val = f(float(tau), float(y[0]) if es_y_escalar else y)
        if es_y_escalar:
            return [float(val)]
        return [float(v) for v in val]

    t0_f = float(t0)
    es_t_escalar = _es_escalar_real(t)
    t_eval = [float(t)] if es_t_escalar else [float(v) for v in t]
    if len(t_eval) == 0:
        raise ValueError("La secuencia de tiempos `t` no puede estar vacía.")

    adelante = [v for v in t_eval if v >= t0_f]
    atras = [v for v in t_eval if v < t0_f]
    mapa: dict[float, Any] = {}
    if adelante:
        vals_ad = _resolver_rama_ivp(
            sci_int, _rhs, y0_arr, t0_f, adelante, rtol=rtol, atol=atol
        )
        for tv, yv in zip(adelante, vals_ad, strict=True):
            mapa[tv] = yv
    if atras:
        vals_at = _resolver_rama_ivp(
            sci_int, _rhs, y0_arr, t0_f, atras, rtol=rtol, atol=atol
        )
        for tv, yv in zip(atras, vals_at, strict=True):
            mapa[tv] = yv

    salida = np_mod.vstack([mapa[tv] for tv in t_eval])
    if es_t_escalar:
        return float(salida[0, 0]) if es_y_escalar else salida[0]
    return salida[:, 0] if es_y_escalar else salida


def simplificar_simbolico(expr: str | Any) -> str | None:
    """Simplifica simbólicamente `expr` si `sympy` está instalado; si no, devuelve `None`."""
    try:
        import sympy as sp
    except ImportError:
        return None
    return str(sp.simplify(sp.sympify(expr)))


__all__ = [
    "cerca",
    "cuantil",
    "edo_numerica",
    "emv_numerico",
    "es_optimo_lp",
    "integra_a_uno",
    "momento",
    "prob_mc",
    "simplificar_simbolico",
]
