"""Herramientas numéricas reproducibles para bloques `verificacion` (G.7).

Usa únicamente librería estándar, `numpy` y `scipy` a nivel módulo (`sympy` es
opcional dentro de funciones concretas), siguiendo las reglas de portabilidad
del kit (`AGENTS.md`).
"""
from __future__ import annotations

import ast
import inspect
import math
import numbers
import random
import warnings
from collections.abc import Callable, Mapping, Sequence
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


# ---------------------------------------------------------------------------
# Finanzas y actuaría (100 % librería estándar)
# ---------------------------------------------------------------------------


def _validar_tol(tol: float) -> float:
    if not _es_escalar_real(tol):
        raise ValueError(f"tol debe ser real >= 0 y finito (llegó {tol!r})")
    val = float(tol)
    if not math.isfinite(val) or val < 0.0:
        raise ValueError(f"tol debe ser >= 0 y finito (llegó {tol!r})")
    return val


def _validar_entero_positivo(val: Any, nombre: str) -> int:
    if isinstance(val, bool) or not isinstance(val, numbers.Integral) or int(val) <= 0:
        raise ValueError(f"{nombre} debe ser un entero > 0 (llegó {val!r})")
    return int(val)


def _validar_tasa_efectiva(tasa: float, nombre: str = "tasa") -> float:
    if not _es_escalar_real(tasa):
        raise ValueError(f"{nombre} debe ser un número real > -1 (llegó {tasa!r})")
    val = float(tasa)
    if not math.isfinite(val) or val <= -1.0:
        raise ValueError(f"{nombre} debe ser finita y > -1 (llegó {tasa})")
    return val


def valor_presente(
    flujos: Sequence[float],
    tasa: float,
    *,
    tiempos: Sequence[float] | None = None,
) -> float:
    """Calcula el valor presente $VP = \\sum_k C_k (1 + i)^{-t_k}$.

    Fuente: Kellison (2009), *The Theory of Interest* (3.ª ed.), §1.5–§1.6.
    """
    i = _validar_tasa_efectiva(tasa)
    flujos_l = list(flujos)
    if tiempos is not None:
        ts = [float(t) for t in tiempos]
        if len(ts) != len(flujos_l):
            raise ValueError("`flujos` y `tiempos` deben tener la misma longitud.")
    else:
        ts = [float(k) for k in range(1, len(flujos_l) + 1)]
    if len(flujos_l) == 0:
        return 0.0
    total = 0.0
    for c_k, t_k in zip(flujos_l, ts, strict=True):
        cf, tf = float(c_k), float(t_k)
        if not (math.isfinite(cf) and math.isfinite(tf)):
            raise ValueError("Todos los flujos y tiempos deben ser finitos.")
        total += cf * ((1.0 + i) ** (-tf))
    return float(total)


def anualidad(
    n: int,
    tasa: float,
    *,
    anticipada: bool = False,
    pago: float = 1.0,
) -> float:
    """Calcula el valor presente de una anualidad cierta vencida $a_{\\overline{n}|i}$
    o anticipada $\\ddot{a}_{\\overline{n}|i}$.

    Fuente: Kellison (2009), *The Theory of Interest* (3.ª ed.), §3.2–§3.3:
    $a_{\\overline{n}|i} = (1 - (1+i)^{-n}) / i$ y
    $\\ddot{a}_{\\overline{n}|i} = (1+i) a_{\\overline{n}|i}$.
    """
    if isinstance(n, bool) or not isinstance(n, numbers.Integral) or int(n) < 0:
        raise ValueError(f"n debe ser un entero >= 0 (llegó {n!r})")
    n_int = int(n)
    i = _validar_tasa_efectiva(tasa)
    if not _es_escalar_real(pago):
        raise ValueError(f"pago debe ser un número real finito (llegó {pago!r})")
    p = float(pago)
    if not math.isfinite(p):
        raise ValueError(f"pago debe ser finito (llegó {pago})")
    if n_int == 0:
        return 0.0
    if abs(i) < 1e-12:
        return float(n_int) * p
    a_n = (1.0 - (1.0 + i) ** (-n_int)) / i
    if anticipada:
        a_n *= 1.0 + i
    return float(a_n * p)


def tasa_equivalente(
    tasa: float,
    *,
    de: str = "efectiva",
    a: str = "nominal",
    m: int = 12,
    m_origen: int | None = None,
) -> float:
    """Convierte entre tasas de interés equivalentes ($i$, $i^{(m)}$, $d$, $d^{(m)}$, $\\delta$).

    Fuente: Kellison (2009), *The Theory of Interest* (3.ª ed.), §1.8, ec. (1.24)–(1.28):
    $1 + i = (1 + i^{(m)}/m)^m = (1 - d^{(m)}/m)^{-m} = (1 - d)^{-1} = e^{\\delta}$.
    """
    tipos_validos = {"efectiva", "nominal", "descuento", "descuento_nominal", "fuerza"}
    if de not in tipos_validos or a not in tipos_validos:
        raise ValueError(f"Tipos válidos: {sorted(tipos_validos)} (llegó de={de!r}, a={a!r})")
    m_dest = _validar_entero_positivo(m, "m")
    m_orig = _validar_entero_positivo(m if m_origen is None else m_origen, "m_origen")
    if not _es_escalar_real(tasa):
        raise ValueError(f"tasa debe ser un número real finito (llegó {tasa!r})")
    r = float(tasa)
    if not math.isfinite(r):
        raise ValueError(f"tasa debe ser finita (llegó {tasa})")

    if de == "efectiva":
        if r <= -1.0:
            raise ValueError("La tasa efectiva debe ser > -1.")
        factor = 1.0 + r
    elif de == "nominal":
        if r / m_orig <= -1.0:
            raise ValueError("i^(m)/m debe ser > -1.")
        factor = (1.0 + r / m_orig) ** m_orig
    elif de == "descuento":
        if r >= 1.0:
            raise ValueError("La tasa de descuento efectiva d debe ser < 1.")
        factor = 1.0 / (1.0 - r)
    elif de == "descuento_nominal":
        if r / m_orig >= 1.0:
            raise ValueError("d^(m)/m debe ser < 1.")
        factor = (1.0 - r / m_orig) ** (-m_orig)
    else:  # fuerza
        factor = math.exp(r)

    if a == "efectiva":
        return float(factor - 1.0)
    if a == "nominal":
        return float(m_dest * (factor ** (1.0 / m_dest) - 1.0))
    if a == "descuento":
        return float(1.0 - 1.0 / factor)
    if a == "descuento_nominal":
        return float(m_dest * (1.0 - factor ** (-1.0 / m_dest)))
    return float(math.log(factor))


def _validar_tabla_vida(tabla_lx: Sequence[float], edad: int) -> tuple[list[float], int]:
    vals = [float(x) for x in tabla_lx]
    if len(vals) == 0:
        raise ValueError("`tabla_lx` no puede estar vacía.")
    if any(not math.isfinite(x) or x < 0.0 for x in vals):
        raise ValueError("Todos los valores de `tabla_lx` deben ser finitos y >= 0.")
    for k in range(len(vals) - 1):
        if vals[k + 1] > vals[k] + 1e-12:
            raise ValueError("`tabla_lx` debe ser no creciente.")
    if isinstance(edad, bool) or not isinstance(edad, numbers.Integral):
        raise ValueError(f"edad debe ser un entero (llegó {edad!r})")
    x = int(edad)
    if not (0 <= x < len(vals)):
        raise ValueError(f"edad={x} fuera de rango para tabla de longitud {len(vals)}.")
    if vals[x] <= 0.0:
        raise ValueError(f"l_{x} debe ser > 0 para calcular probabilidades condicionales.")
    return vals, x


def esperanza_vida(
    tabla_lx: Sequence[float],
    edad: int = 0,
    *,
    completa: bool = False,
) -> float:
    """Calcula la esperanza de vida abreviada $e_x$ (o completa $\\mathring{e}_x = e_x + 1/2$).

    Fuente: Bowers et al. (1997), *Actuarial Mathematics* (2.ª ed.), §3.2, ec. (3.2.15)–(3.2.16):
    $e_x = \\sum_{k=1}^{\\omega - x} {}_{k}p_x = (1 / l_x) \\sum_{k=1}^{\\omega - x} l_{x+k}$.
    """
    vals, x = _validar_tabla_vida(tabla_lx, edad)
    e_x = sum(vals[x + 1 :]) / vals[x]
    return float(e_x + 0.5 if completa else e_x)


def anualidad_vida(
    tabla_lx: Sequence[float],
    edad: int,
    tasa: float,
    *,
    anticipada: bool = True,
    n: int | None = None,
) -> float:
    """Calcula el valor presente actuarial de una anualidad de vida ($\\ddot{a}_x$, $a_x$,
    $\\ddot{a}_{x:\\overline{n}|}$ o $a_{x:\\overline{n}|}$).

    Fuente: Bowers et al. (1997), *Actuarial Mathematics* (2.ª ed.), §5.2–§5.3:
    $\\ddot{a}_x = \\sum_{k=0}^{\\omega - x} v^k {}_{k}p_x$ y
    $a_x = \\sum_{k=1}^{\\omega - x} v^k {}_{k}p_x$.
    """
    vals, x = _validar_tabla_vida(tabla_lx, edad)
    i = _validar_tasa_efectiva(tasa)
    if n is not None and (isinstance(n, bool) or not isinstance(n, numbers.Integral) or int(n) < 0):
        raise ValueError(f"n debe ser None o un entero >= 0 (llegó {n!r})")
    v = 1.0 / (1.0 + i)
    lx = vals[x]
    max_k = len(vals) - 1 - x

    if anticipada:
        if n == 0:
            return 0.0
        k_fin = max_k if n is None else min(int(n) - 1, max_k)
        return float(sum((v**k) * (vals[x + k] / lx) for k in range(0, k_fin + 1)))

    if n == 0:
        return 0.0
    k_fin = max_k if n is None else min(int(n), max_k)
    return float(sum((v**k) * (vals[x + k] / lx) for k in range(1, k_fin + 1)))


# ---------------------------------------------------------------------------
# Economía: optimización restringida y condiciones KKT (numpy + scipy)
# ---------------------------------------------------------------------------


def _grad_numerico(
    fn: Callable[[Any], float],
    x_arr: Any,
    *,
    bounds: Sequence[tuple[float | None, float | None]] | None = None,
    eps: float = 1e-6,
) -> Any:
    np_mod, _, _ = _requiere_scipy("_grad_numerico")
    n = len(x_arr)
    grad = np_mod.zeros(n, dtype=float)
    f0: float | None = None
    for j in range(n):
        xj = float(x_arr[j])
        h = eps * max(1.0, abs(xj))
        lo, hi = bounds[j] if bounds is not None else (None, None)
        puede_izq = lo is None or (xj - h) >= float(lo) - 1e-15
        puede_der = hi is None or (xj + h) <= float(hi) + 1e-15
        if puede_izq and puede_der:
            xp = x_arr.copy()
            xm = x_arr.copy()
            xp[j] += h
            xm[j] -= h
            grad[j] = (float(fn(xp)) - float(fn(xm))) / (2.0 * h)
        elif puede_der:
            if f0 is None:
                f0 = float(fn(x_arr))
            xp = x_arr.copy()
            xp[j] += h
            grad[j] = (float(fn(xp)) - f0) / h
        elif puede_izq:
            if f0 is None:
                f0 = float(fn(x_arr))
            xm = x_arr.copy()
            xm[j] -= h
            grad[j] = (f0 - float(fn(xm))) / h
        else:
            grad[j] = 0.0
    return grad


def _restricciones_de_bounds(
    bounds: Sequence[tuple[float | None, float | None]] | None,
    n_vars: int,
) -> list[tuple[int, float, float]]:
    """Convierte cotas finitas en tuplas `(idx, signo, cota)` con `signo*(x_i - cota) <= 0`."""
    if bounds is None:
        return []
    if len(bounds) != n_vars:
        raise ValueError(f"bounds tiene longitud {len(bounds)}, esperada {n_vars}.")
    out: list[tuple[int, float, float]] = []
    for i, (lo, hi) in enumerate(bounds):
        if lo is not None:
            out.append((i, -1.0, float(lo)))  # lo - x_i <= 0
        if hi is not None:
            out.append((i, 1.0, float(hi)))  # x_i - hi <= 0
    return out


def _estimar_multiplicadores(
    objetivo: Callable[[Any], float],
    x_arr: Any,
    igualdades: Sequence[Callable[[Any], float]],
    desigualdades: Sequence[Callable[[Any], float]],
    *,
    maximizar: bool,
    bounds: Sequence[tuple[float | None, float | None]] | None = None,
    lambda_fijo: Sequence[float] | None = None,
    mu_fijo: Sequence[float] | None = None,
    tol_activa: float = 1e-4,
) -> tuple[list[float], list[float], list[float]]:
    """Estima multiplicadores KKT vía `lsq_linear` con $\\mu \\ge 0$ (incluyendo cotas activas)."""
    np_mod, _, sci_opt = _requiere_scipy("_estimar_multiplicadores")
    grad_res = _grad_numerico(objetivo, x_arr, bounds=bounds)
    signo_rest = -1.0 if maximizar else 1.0

    # Descuenta contribuciones de multiplicadores ya fijados por el llamador
    if lambda_fijo is not None:
        for lam_j, h in zip(lambda_fijo, igualdades, strict=True):
            grad_res = grad_res + signo_rest * lam_j * _grad_numerico(h, x_arr, bounds=bounds)
    if mu_fijo is not None:
        for mu_k, g in zip(mu_fijo, desigualdades, strict=True):
            grad_res = grad_res + signo_rest * mu_k * _grad_numerico(g, x_arr, bounds=bounds)

    filas_j: list[Any] = []
    lb: list[float] = []
    ub: list[float] = []
    activas_ineq: list[int] = []
    activas_bnd: list[int] = []

    n_eq_libres = 0
    if lambda_fijo is None:
        for h in igualdades:
            filas_j.append(_grad_numerico(h, x_arr, bounds=bounds))
            lb.append(-np_mod.inf)
            ub.append(np_mod.inf)
        n_eq_libres = len(igualdades)

    if mu_fijo is None:
        for idx, g in enumerate(desigualdades):
            if float(g(x_arr)) >= -tol_activa:
                filas_j.append(_grad_numerico(g, x_arr, bounds=bounds))
                lb.append(0.0)
                ub.append(np_mod.inf)
                activas_ineq.append(idx)

    cotas = _restricciones_de_bounds(bounds, len(x_arr))
    for b_idx, (var_i, sgn, cota) in enumerate(cotas):
        val_b = sgn * (float(x_arr[var_i]) - cota)
        if val_b >= -tol_activa:
            fila = np_mod.zeros(len(x_arr), dtype=float)
            fila[var_i] = sgn
            filas_j.append(fila)
            lb.append(0.0)
            ub.append(np_mod.inf)
            activas_bnd.append(b_idx)

    lam_eq = list(lambda_fijo) if lambda_fijo is not None else [0.0] * len(igualdades)
    mu_ineq = list(mu_fijo) if mu_fijo is not None else [0.0] * len(desigualdades)
    mu_bounds = [0.0] * len(cotas)
    if not filas_j:
        return lam_eq, mu_ineq, mu_bounds

    jac = np_mod.vstack(filas_j)
    rhs = grad_res if maximizar else -grad_res
    sol = sci_opt.lsq_linear(jac.T, rhs, bounds=(lb, ub))
    mults = sol.x
    pos = 0
    if lambda_fijo is None:
        for j in range(n_eq_libres):
            lam_eq[j] = float(mults[pos + j])
        pos += n_eq_libres
    if mu_fijo is None:
        for k, idx in enumerate(activas_ineq):
            mu_ineq[idx] = float(mults[pos + k])
        pos += len(activas_ineq)
    for k, b_idx in enumerate(activas_bnd):
        mu_bounds[b_idx] = float(mults[pos + k])
    return lam_eq, mu_ineq, mu_bounds


def optimo_restringido(
    objetivo: Callable[[Any], float],
    x0: Sequence[float],
    *,
    igualdades: Sequence[Callable[[Any], float]] | None = None,
    desigualdades: Sequence[Callable[[Any], float]] | None = None,
    maximizar: bool = False,
    bounds: Sequence[tuple[float | None, float | None]] | None = None,
    tol: float = 1e-9,
) -> dict[str, Any]:
    """Resuelve $\\min$ (o $\\max$) $f(x)$ sujeto a $h_j(x) = 0$ y $g_k(x) \\le 0$, devolviendo
    $x^*$, el valor óptimo y los multiplicadores de Lagrange/KKT $(\\lambda, \\mu)$.

    Convención del Lagrangiano (con $\\mu_k \\ge 0$):
    - Minimización: $\\mathcal{L} = f(x) + \\sum \\lambda_j h_j(x) + \\sum \\mu_k g_k(x)$.
    - Maximización: $\\mathcal{L} = f(x) - \\sum \\lambda_j h_j(x) - \\sum \\mu_k g_k(x)$.

    Fuente: Simon & Blume (1994), *Mathematics for Economists*, §18.2–§18.5;
    Nocedal & Wright (2006), *Numerical Optimization* (2.ª ed.), §12.3 (SLSQP).
    """
    np_mod, _, sci_opt = _requiere_scipy("optimo_restringido")
    tol_f = _validar_tol(tol)
    x0_arr = np_mod.asarray(x0, dtype=float)
    if x0_arr.ndim != 1 or x0_arr.size == 0 or not bool(np_mod.all(np_mod.isfinite(x0_arr))):
        raise ValueError("x0 debe ser un vector 1D finito no vacío.")

    eqs = list(igualdades or ())
    ineqs = list(desigualdades or ())
    signo = -1.0 if maximizar else 1.0

    restrs: list[dict[str, Any]] = [{"type": "eq", "fun": h} for h in eqs]
    for g in ineqs:
        restrs.append({"type": "ineq", "fun": lambda x, fn=g: -float(fn(x))})

    res = sci_opt.minimize(
        lambda x: signo * float(objetivo(x)),
        x0_arr,
        method="SLSQP",
        bounds=list(bounds) if bounds is not None else None,
        constraints=restrs,
        tol=tol_f,
        options={"maxiter": 500, "ftol": tol_f},
    )
    x_opt = np_mod.asarray(res.x, dtype=float)
    if not bool(np_mod.all(np_mod.isfinite(x_opt))):
        return {
            "x": [float(v) for v in x_opt],
            "valor": math.nan,
            "lambda_eq": [],
            "mu_ineq": [],
            "exito": False,
            "mensaje": str(res.message),
        }
    lam_eq, mu_ineq, _ = _estimar_multiplicadores(
        objetivo, x_opt, eqs, ineqs, maximizar=maximizar, bounds=bounds
    )
    return {
        "x": [float(v) for v in x_opt],
        "valor": float(objetivo(x_opt)),
        "lambda_eq": lam_eq,
        "mu_ineq": mu_ineq,
        "exito": bool(res.success),
        "mensaje": str(res.message),
    }


def verifica_kkt(
    objetivo: Callable[[Any], float],
    x: Sequence[float],
    *,
    igualdades: Sequence[Callable[[Any], float]] | None = None,
    desigualdades: Sequence[Callable[[Any], float]] | None = None,
    lambda_eq: Sequence[float] | None = None,
    mu_ineq: Sequence[float] | None = None,
    bounds: Sequence[tuple[float | None, float | None]] | None = None,
    maximizar: bool = False,
    tol: float = 1e-4,
) -> bool:
    """Verifica las 4 condiciones de Karush-Kuhn-Tucker en `x`: factibilidad primal,
    factibilidad dual ($\\mu_k \\ge 0$), holgura complementaria ($\\mu_k g_k(x) = 0$) y
    estacionariedad ($\\nabla_x \\mathcal{L} = 0$), incluyendo cotas `bounds` si se proveen.

    Fuente: Nocedal & Wright (2006), Teorema 12.1; Simon & Blume (1994), Teorema 18.4.
    """
    np_mod, _, _ = _requiere_scipy("verifica_kkt")
    tol_f = _validar_tol(tol)
    x_arr = np_mod.asarray(x, dtype=float)
    if x_arr.ndim != 1 or x_arr.size == 0 or not bool(np_mod.all(np_mod.isfinite(x_arr))):
        return False

    eqs = list(igualdades or ())
    ineqs = list(desigualdades or ())
    cotas = _restricciones_de_bounds(bounds, len(x_arr))

    if lambda_eq is not None and len(lambda_eq) != len(eqs):
        raise ValueError(f"lambda_eq tiene longitud {len(lambda_eq)}, esperada {len(eqs)}.")
    if mu_ineq is not None and len(mu_ineq) != len(ineqs):
        raise ValueError(f"mu_ineq tiene longitud {len(mu_ineq)}, esperada {len(ineqs)}.")

    # 1. Factibilidad primal
    for h in eqs:
        if abs(float(h(x_arr))) > tol_f:
            return False
    g_vals = [float(g(x_arr)) for g in ineqs]
    if any(gv > tol_f for gv in g_vals):
        return False
    b_vals = [sgn * (float(x_arr[var_i]) - cota) for var_i, sgn, cota in cotas]
    if any(bv > tol_f for bv in b_vals):
        return False

    lam_fijo = [float(v) for v in lambda_eq] if lambda_eq is not None else None
    mu_fijo = [float(v) for v in mu_ineq] if mu_ineq is not None else None
    lam_l, mu_l, mu_b = _estimar_multiplicadores(
        objetivo,
        x_arr,
        eqs,
        ineqs,
        maximizar=maximizar,
        bounds=bounds,
        lambda_fijo=lam_fijo,
        mu_fijo=mu_fijo,
        tol_activa=tol_f,
    )

    # 2. Factibilidad dual y 3. Holgura complementaria
    for mu_k, g_k in zip(mu_l, g_vals, strict=True):
        if mu_k < -tol_f or abs(mu_k * g_k) > tol_f:
            return False
    for mb_k, b_k in zip(mu_b, b_vals, strict=True):
        if mb_k < -tol_f or abs(mb_k * b_k) > tol_f:
            return False

    # 4. Estacionariedad del Lagrangiano
    grad_l = _grad_numerico(objetivo, x_arr, bounds=bounds)
    signo_rest = -1.0 if maximizar else 1.0
    for lam_j, h in zip(lam_l, eqs, strict=True):
        grad_l = grad_l + signo_rest * lam_j * _grad_numerico(h, x_arr, bounds=bounds)
    for mu_k, g in zip(mu_l, ineqs, strict=True):
        grad_l = grad_l + signo_rest * mu_k * _grad_numerico(g, x_arr, bounds=bounds)
    for mb_k, (var_i, sgn, _cota) in zip(mu_b, cotas, strict=True):
        grad_l[var_i] += signo_rest * mb_k * sgn

    return float(np_mod.max(np_mod.abs(grad_l))) <= tol_f


# ---------------------------------------------------------------------------
# Álgebra lineal (numpy.linalg)
# ---------------------------------------------------------------------------


def _matriz_2d(A: Any, nombre: str, *, cuadrada: bool = False) -> Any:
    np_mod, _, _ = _requiere_scipy(nombre)
    arr = np_mod.asarray(A, dtype=float)
    if arr.ndim != 2 or arr.size == 0 or not bool(np_mod.all(np_mod.isfinite(arr))):
        raise ValueError(f"{nombre}: se esperaba una matriz 2D finita no vacía.")
    if cuadrada and arr.shape[0] != arr.shape[1]:
        raise ValueError(f"{nombre}: se esperaba una matriz cuadrada (llegó {arr.shape}).")
    return arr


def rango(A: Any, *, tol: float | None = None) -> int:
    """Devuelve el rango numérico de la matriz `A` vía SVD (`np.linalg.matrix_rank`).

    Fuente: Strang (2016), *Introduction to Linear Algebra* (5.ª ed.), §3.3;
    Golub & Van Loan (2013), *Matrix Computations* (4.ª ed.), §2.5.
    """
    np_mod, _, _ = _requiere_scipy("rango")
    if tol is not None:
        _validar_tol(tol)
    arr = _matriz_2d(A, "rango")
    return int(np_mod.linalg.matrix_rank(arr, tol=tol))


def valores_propios(A: Any) -> list[float] | list[complex]:
    """Calcula los valores propios ordenados de una matriz cuadrada `A`.

    Fuente: Strang (2016), *Introduction to Linear Algebra* (5.ª ed.), §6.1.
    """
    np_mod, _, _ = _requiere_scipy("valores_propios")
    arr = _matriz_2d(A, "valores_propios", cuadrada=True)
    escala = max(1.0, float(np_mod.max(np_mod.abs(arr))))
    if bool(np_mod.allclose(arr, arr.T, rtol=0.0, atol=1e-12 * escala)):
        vals = np_mod.linalg.eigvalsh(0.5 * (arr + arr.T))
        return [float(v) for v in sorted(vals)]
    vals = np_mod.linalg.eigvals(arr)
    if all(abs(complex(v).imag) <= 1e-10 * escala for v in vals):
        return sorted(float(complex(v).real) for v in vals)
    return sorted((complex(v) for v in vals), key=lambda z: (z.real, z.imag))


def es_definida_positiva(A: Any, *, tol: float = 1e-10) -> bool:
    """Comprueba si `A` es simétrica y definida positiva ($x^\\top A x > 0\\;\\forall x \\ne 0$).

    Fuente: Strang (2016), *Introduction to Linear Algebra* (5.ª ed.), §6.5 (criterio espectral).
    """
    np_mod, _, _ = _requiere_scipy("es_definida_positiva")
    tol_f = _validar_tol(tol)
    arr = _matriz_2d(A, "es_definida_positiva", cuadrada=True)
    escala_a = max(1.0, float(np_mod.max(np_mod.abs(arr))))
    if not bool(np_mod.allclose(arr, arr.T, rtol=0.0, atol=tol_f * escala_a)):
        return False
    vals = np_mod.linalg.eigvalsh(0.5 * (arr + arr.T))
    escala_v = max(1.0, float(np_mod.max(np_mod.abs(vals))))
    return bool(np_mod.all(vals > tol_f * escala_v))


# ---------------------------------------------------------------------------
# Física: análisis dimensional sobre base M, L, T, I, Θ (100 % librería estándar)
# ---------------------------------------------------------------------------

_BASE_DIM = ("M", "L", "T", "I", "Θ")

_SIMBOLOS_DIM_DEFECTO: dict[str, dict[str, float]] = {
    "M": {"M": 1.0},
    "L": {"L": 1.0},
    "T": {"T": 1.0},
    "I": {"I": 1.0},
    "Θ": {"Θ": 1.0},
    "Theta": {"Θ": 1.0},
    "pi": {},
    "m": {"M": 1.0},
    "t": {"T": 1.0},
    "x": {"L": 1.0},
    "r": {"L": 1.0},
    "d": {"L": 1.0},
    "h": {"L": 1.0},
    "l": {"L": 1.0},
    "A": {"L": 2.0},
    "V": {"L": 3.0},
    "v": {"L": 1.0, "T": -1.0},
    "a": {"L": 1.0, "T": -2.0},
    "g": {"L": 1.0, "T": -2.0},
    "p": {"M": 1.0, "L": 1.0, "T": -1.0},
    "F": {"M": 1.0, "L": 1.0, "T": -2.0},
    "E": {"M": 1.0, "L": 2.0, "T": -2.0},
    "K": {"M": 1.0, "L": 2.0, "T": -2.0},
    "U": {"M": 1.0, "L": 2.0, "T": -2.0},
    "W": {"M": 1.0, "L": 2.0, "T": -2.0},
    "P": {"M": 1.0, "L": 2.0, "T": -3.0},
    "rho": {"M": 1.0, "L": -3.0},
    "q": {"I": 1.0, "T": 1.0},
    "Q": {"I": 1.0, "T": 1.0},
    "R": {"M": 1.0, "L": 2.0, "T": -3.0, "I": -2.0},
    "B": {"M": 1.0, "T": -2.0, "I": -1.0},
    "omega": {"T": -1.0},
    "f": {"T": -1.0},
    "k_B": {"M": 1.0, "L": 2.0, "T": -2.0, "Θ": -1.0},
}


def _normalizar_dim(d: Mapping[str, float]) -> dict[str, float]:
    out = {k: 0.0 for k in _BASE_DIM}
    for k, v in d.items():
        clave = "Θ" if k == "Theta" else k
        if clave not in out:
            raise ValueError(f"Dimensión base desconocida: {k!r} (válidas: {_BASE_DIM})")
        if not _es_escalar_real(v):
            raise ValueError(f"Exponente dimensional inválido para {clave}: {v!r}")
        fv = float(v)
        if not math.isfinite(fv):
            raise ValueError(f"Exponente dimensional no finito para {clave}: {v}")
        out[clave] += fv
    return out


def _dims_iguales(a: Mapping[str, float], b: Mapping[str, float], tol: float) -> bool:
    return all(abs(a[k] - b[k]) <= tol for k in _BASE_DIM)


def _eval_exponente_constante(nodo: ast.AST) -> float:
    """Evalúa expresiones aritméticas constantes reales (p. ej. `1/2`, `-3/2`) para exponentes."""
    if isinstance(nodo, ast.Constant) and _es_escalar_real(nodo.value):
        return float(nodo.value)
    if isinstance(nodo, ast.UnaryOp) and isinstance(nodo.op, (ast.UAdd, ast.USub)):
        val = _eval_exponente_constante(nodo.operand)
        return -val if isinstance(nodo.op, ast.USub) else val
    if isinstance(nodo, ast.BinOp):
        izq = _eval_exponente_constante(nodo.left)
        der = _eval_exponente_constante(nodo.right)
        if isinstance(nodo.op, ast.Add):
            return izq + der
        if isinstance(nodo.op, ast.Sub):
            return izq - der
        if isinstance(nodo.op, ast.Mult):
            return izq * der
        if isinstance(nodo.op, ast.Div):
            if der == 0.0:
                raise ValueError("División por cero en exponente dimensional.")
            return izq / der
    raise ValueError("El exponente dimensional debe ser una constante numérica.")


def _eval_dim_ast(
    nodo: ast.AST, tabla: Mapping[str, dict[str, float]], tol: float
) -> dict[str, float]:
    if isinstance(nodo, ast.Expression):
        return _eval_dim_ast(nodo.body, tabla, tol)
    if isinstance(nodo, ast.Constant) and _es_escalar_real(nodo.value):
        return {k: 0.0 for k in _BASE_DIM}
    if isinstance(nodo, ast.Name):
        if nodo.id not in tabla:
            raise ValueError(f"Símbolo dimensional desconocido: {nodo.id!r}")
        return dict(tabla[nodo.id])
    if isinstance(nodo, ast.UnaryOp) and isinstance(nodo.op, (ast.UAdd, ast.USub)):
        return _eval_dim_ast(nodo.operand, tabla, tol)
    if (
        isinstance(nodo, ast.Call)
        and isinstance(nodo.func, ast.Name)
        and nodo.func.id == "sqrt"
        and len(nodo.args) == 1
        and not nodo.keywords
    ):
        arg = _eval_dim_ast(nodo.args[0], tabla, tol)
        return {k: arg[k] * 0.5 for k in _BASE_DIM}
    if isinstance(nodo, ast.BinOp):
        izq = _eval_dim_ast(nodo.left, tabla, tol)
        if isinstance(nodo.op, ast.Pow):
            exp = _eval_exponente_constante(nodo.right)
            return {k: izq[k] * exp for k in _BASE_DIM}
        der = _eval_dim_ast(nodo.right, tabla, tol)
        if isinstance(nodo.op, ast.Mult):
            return {k: izq[k] + der[k] for k in _BASE_DIM}
        if isinstance(nodo.op, ast.Div):
            return {k: izq[k] - der[k] for k in _BASE_DIM}
        if isinstance(nodo.op, (ast.Add, ast.Sub)):
            if not _dims_iguales(izq, der, tol):
                raise ValueError(f"Suma/resta dimensionalmente inconsistente: {izq} vs {der}")
            return izq
    raise ValueError(f"Expresión dimensional no soportada: {ast.dump(nodo)}")


def dimensiones(
    expr_o_dim: str | Mapping[str, float],
    rhs: str | Mapping[str, float] | None = None,
    *,
    simbolos: Mapping[str, Mapping[str, float]] | None = None,
    tol: float = 1e-9,
) -> dict[str, float] | bool:
    """Calcula dimensiones en la base SI `(M, L, T, I, Θ)` o verifica homogeneidad de una fórmula.

    Si recibe una ecuación con `=` (p. ej. `"F = m * a"` o `"E = m * v"`) o dos argumentos
    `(lhs, rhs)`, devuelve `True` si ambos lados son dimensionalmente homogéneos y `False` en
    caso contrario. Una suma o resta de términos incompatibles lanza `ValueError`.

    Fuente: Halliday, Resnick & Walker (2014), *Fundamentals of Physics* (10.ª ed.), §1.2–§1.4;
    BIPM (2019), *SI Brochure* (9.ª ed.), §2.3.1.
    """
    tol_f = _validar_tol(tol)
    tabla = {k: _normalizar_dim(v) for k, v in _SIMBOLOS_DIM_DEFECTO.items()}
    if simbolos is not None:
        for k, v in simbolos.items():
            tabla[k] = _normalizar_dim(v)

    def _evaluar(obj: str | Mapping[str, float]) -> dict[str, float]:
        if isinstance(obj, Mapping):
            return _normalizar_dim(obj)
        if isinstance(obj, str):
            limpia = obj.replace("^", "**").strip()
            if not limpia:
                raise ValueError("Expresión dimensional vacía.")
            return _eval_dim_ast(ast.parse(limpia, mode="eval"), tabla, tol_f)
        raise TypeError(f"Tipo no soportado en dimensiones: {type(obj).__name__}")

    if isinstance(expr_o_dim, str) and "=" in expr_o_dim:
        if rhs is not None:
            raise ValueError("No pases `rhs` si la cadena ya contiene '='.")
        partes = expr_o_dim.split("=")
        if len(partes) != 2:
            raise ValueError(f"Ecuación dimensional inválida: {expr_o_dim!r}")
        return _dims_iguales(_evaluar(partes[0]), _evaluar(partes[1]), tol_f)

    dim_izq = _evaluar(expr_o_dim)
    if rhs is None:
        return dim_izq
    return _dims_iguales(dim_izq, _evaluar(rhs), tol_f)


__all__ = [
    "anualidad",
    "anualidad_vida",
    "cerca",
    "cuantil",
    "dimensiones",
    "edo_numerica",
    "emv_numerico",
    "es_definida_positiva",
    "es_optimo_lp",
    "esperanza_vida",
    "integra_a_uno",
    "momento",
    "optimo_restringido",
    "prob_mc",
    "rango",
    "simplificar_simbolico",
    "tasa_equivalente",
    "valor_presente",
    "valores_propios",
    "verifica_kkt",
]
