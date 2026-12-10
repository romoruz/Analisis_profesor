"""Verificación automática con SciPy de cuantiles, probabilidades, intervalos y factores financieros
en enunciados (H.3, R3.1, U.6).

Extrae de `SIMULACROS.md`, `GUIA_PARCIAL.md` y `guia_completa/*.tex`:
- cuantiles ($t$, $\\chi^2$, $F/f$, $z$), $\\Phi(x)$ y $1 - \\Phi(x)$ (y notación científica);
- probabilidades binomiales ($\\mathbb{P}_{p=x}$), Poisson ($F_S(k; \\mu)$) y $\\chi^2$;
- intervalos exactos de Clopper-Pearson (1934) y de Poisson (Garwood, 1936);
- factores financieros: anualidades $a_{\\overline{n}|i}$ y $\\ddot{a}_{\\overline{n}|i}$,
  $(1+i)^n$ y $v^n = (1+i)^{-n}$ (Kellison, 2009, *The Theory of Interest*, §1.4–§1.5, §3.2–§3.3).

Reporta discrepancias (`> 5e-4`, o error relativo `> 1 %` en probabilidades salvo redondeo exacto
a la media unidad del último decimal con precisión más fina que `5e-4`) y formatos sin patrón en
`13_verificacion_enunciados.json`.
"""
from __future__ import annotations

import json
import re
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from analisis_profesor.procedencia import construir_procedencia
from analisis_profesor.verificadores import anualidad

try:
    from scipy import stats
except ImportError:  # pragma: no cover - entorno puro sin scipy
    stats = None  # type: ignore[assignment]

TOL_POR_DEFECTO = 5e-4
TOL_REL_PROBABILIDAD = 0.01

_RE_TEXT_WRAP = re.compile(r"\\(?:text|mathrm|operatorname|mathbf|mathcal|mathbb)\s*\{([^{}]*)\}")
_RE_NUM = r"[-+]?\d+(?:\.\d+)?"
_RE_NUM_VAL = (
    r"[-+]?\d+(?:\.\d+)?(?:\s*(?:\\times|×|\\cdot|\*)\s*10\s*\^\s*\{?\s*[-+]?\d+\s*\}?"
    r"|[eE][-+]?\d+)?"
)
_TIPOS_PROBABILIDAD = frozenset({"phi", "phi_comp", "prob_binomial", "prob_poisson", "prob_chi2"})

_SUB_MAP = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")
_SUP_MAP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺", "0123456789-+")


def _parsear_num_y_media_unidad(raw: str) -> tuple[float, float]:
    """Parsea decimal o notación científica y devuelve `(valor, media_unidad_ultimo_decimal)`."""
    s = raw.strip()
    m_sci = re.fullmatch(
        r"([-+]?\d+(?:\.\d+)?)\s*(?:\\times|×|\\cdot|\*)\s*10\s*\^\s*\{?\s*([-+]?\d+)\s*\}?",
        s,
    )
    if m_sci:
        mant, exp = m_sci.group(1), int(m_sci.group(2))
    else:
        m_e = re.fullmatch(r"([-+]?\d+(?:\.\d+)?)[eE]([-+]?\d+)", s)
        if m_e:
            mant, exp = m_e.group(1), int(m_e.group(2))
        else:
            mant, exp = s, 0
    dec = len(mant.split(".", 1)[1]) if "." in mant else 0
    val = float(mant) * (10.0**exp)
    media_unidad = 0.5 * (10.0 ** (exp - dec))
    return val, media_unidad


def _formatear_num(val: float) -> float:
    if val == 0.0 or abs(val) >= 1e-4:
        return round(val, 6)
    return float(f"{val:.6g}")


def _requiere_scipy():
    if stats is None:
        raise ImportError(
            "`verificar-enunciados` requiere scipy instalado (ejecuta en el entorno completo "
            "o sandbox con scipy)."
        )
    return stats


def _normalizar_latex(texto: str) -> str:
    """Simplifica envoltorios LaTeX línea a línea preservando índices y símbolos clave."""
    s = texto.replace("$", "").replace(r"\(", "").replace(r"\)", "")
    s = s.replace(r"\[", "").replace(r"\]", "")
    s = s.replace(r"\left", "").replace(r"\right", "")
    s = s.replace(r"\,", " ").replace(r"\;", " ").replace(r"\:", " ").replace("~", " ")
    for _ in range(3):
        s_nuevo = _RE_TEXT_WRAP.sub(r"\1", s)
        if s_nuevo == s:
            break
        s = s_nuevo
    s = s.replace("−", "-")
    s = s.replace("≤", "<=").replace("≥", ">=").replace("≈", "=")
    s = s.replace(r"\approx", "=").replace(r"\leqslant", "<=").replace(r"\geqslant", ">=")
    s = s.replace(r"\leq", "<=").replace(r"\geq", ">=").replace(r"\le", "<=").replace(r"\ge", ">=")
    s = s.replace("χ²", "chi2")
    s = re.sub(r"chi2([₀-₉]+)", lambda m: "chi2_" + m.group(1).translate(_SUB_MAP), s)
    s = re.sub(
        r"10([⁻⁺]?[⁰-⁹]+)",
        lambda m: f"10^{{{m.group(1).translate(_SUP_MAP)}}}",
        s,
    )
    return s


def _separar_args(raw: str) -> list[float] | None:
    partes = [p.strip() for p in re.split(r"[,;]+", raw) if p.strip()]
    vals: list[float] = []
    for p in partes:
        if not re.fullmatch(_RE_NUM, p):
            return None
        vals.append(float(p))
    return vals


def _separar_prob_y_dfs(vals: Sequence[float], n_dfs: int) -> tuple[float, list[int]] | None:
    """Distingue la probabilidad `p in (0, 1)` de los grados de libertad enteros `>= 1`."""
    if len(vals) != n_dfs + 1:
        return None
    probs = [v for v in vals if 0.0 < v < 1.0]
    dfs = [v for v in vals if not (0.0 < v < 1.0)]
    if len(probs) != 1 or len(dfs) != n_dfs:
        return None
    dfs_int: list[int] = []
    for d in dfs:
        if d < 1.0 or abs(d - round(d)) > 1e-9:
            return None
        dfs_int.append(int(round(d)))
    return float(probs[0]), dfs_int


def _cuantil_simetrico(dist: Any, p: float, reportado: float, *args: int) -> float:
    if p < 0.5 and reportado >= 0.0:
        return float(dist.isf(p, *args))
    return float(dist.ppf(p, *args))


def _cuantil_cola_cercana(dist: Any, p: float, reportado: float, *args: int) -> float:
    cand_ppf = float(dist.ppf(p, *args))
    cand_isf = float(dist.isf(p, *args))
    return cand_ppf if abs(reportado - cand_ppf) <= abs(reportado - cand_isf) else cand_isf


def _clopper_pearson_exacto(s: int, n: int, alpha: float) -> tuple[float, float]:
    """Límites exactos de Clopper-Pearson (1934) vía cuantiles Beta (`scipy.stats.beta.ppf`)."""
    sci_stats = _requiere_scipy()
    lo = 0.0 if s == 0 else float(sci_stats.beta.ppf(alpha / 2.0, s, n - s + 1))
    hi = 1.0 if s == n else float(sci_stats.beta.ppf(1.0 - alpha / 2.0, s + 1, n - s))
    return lo, hi


def _poisson_exacto(k: int, alpha: float, *, exposicion: float = 1.0) -> tuple[float, float]:
    """Límites exactos de Garwood (1936) para Poisson vía `scipy.stats.chi2.ppf`."""
    sci_stats = _requiere_scipy()
    lo = 0.0 if k == 0 else float(sci_stats.chi2.ppf(alpha / 2.0, 2 * k)) / (2.0 * exposicion)
    hi = float(sci_stats.chi2.ppf(1.0 - alpha / 2.0, 2 * (k + 1))) / (2.0 * exposicion)
    return lo, hi


def _prob_discreta(dist_obj: Any, op: str, k_val: float) -> float | None:
    if abs(k_val - round(k_val)) > 1e-9:
        return None
    k = int(round(k_val))
    if op == "=":
        return float(dist_obj.pmf(k))
    if op == "<=":
        return float(dist_obj.cdf(k))
    if op == "<":
        return float(dist_obj.cdf(k - 1))
    if op == ">=":
        return float(dist_obj.sf(k - 1))
    if op == ">":
        return float(dist_obj.sf(k))
    return None


def _prob_continua(dist_obj: Any, op: str, x_val: float) -> float | None:
    if op in ("<=", "<"):
        return float(dist_obj.cdf(x_val))
    if op in (">=", ">"):
        return float(dist_obj.sf(x_val))
    return None


def _extraer_alfa(bloque: str) -> float:
    m_alpha = re.search(r"(?:\\alpha|alpha)\s*=\s*(0?\.\d+)", bloque, re.I)
    if m_alpha:
        val = float(m_alpha.group(1))
        if 0.0 < val < 0.5:
            return val
    m_pct = re.search(r"(\d{2}(?:\.\d+)?)\s*%", bloque)
    if m_pct:
        conf = float(m_pct.group(1)) / 100.0
        if 0.5 < conf < 1.0:
            return 1.0 - conf
    return 0.05


def _extraer_limites(bloque: str) -> tuple[float, float] | None:
    patrones = (
        rf"(?:l[ií]mites?|intervalo(?:\s+exacto)?|IC)[^(\[\n]*"
        rf"[(\[]\s*({_RE_NUM})\s*[,;]\s*({_RE_NUM})\s*[)\]]",
        rf"l[ií]mites?\s+(?:son\s+)?({_RE_NUM})\s+y\s+({_RE_NUM})",
        rf":\s*[(\[]\s*({_RE_NUM})\s*[,;]\s*({_RE_NUM})\s*[)\]]",
        rf"(?:es|son)\s*[(\[]\s*({_RE_NUM})\s*[,;]\s*({_RE_NUM})\s*[)\]]",
    )
    for pat in patrones:
        m = re.search(pat, bloque, re.I)
        if m:
            lo, hi = float(m.group(1)), float(m.group(2))
            if lo < hi:
                return lo, hi
    return None


def _registrar(
    destino: list[dict[str, Any]],
    vistos: set[tuple[str, int, str, str]],
    *,
    fuente: str,
    linea: int,
    tipo: str,
    expresion: str,
    reportado: float | list[float],
    esperado: float | list[float],
    tol: float,
    tol_rel: float = TOL_REL_PROBABILIDAD,
    media_unidad: float | None = None,
    spans_linea: dict[int, list[tuple[int, int]]] | None = None,
    span: tuple[int, int] | None = None,
) -> None:
    clave = (fuente, linea, tipo, expresion.strip())
    if clave in vistos:
        return
    vistos.add(clave)
    if spans_linea is not None and span is not None:
        spans_linea.setdefault(linea, []).append(span)

    if isinstance(reportado, list) and isinstance(esperado, list):
        diffs = [abs(r - e) for r, e in zip(reportado, esperado, strict=True)]
        diff = max(diffs)
        rels = [
            (abs(r - e) / abs(e)) for r, e in zip(reportado, esperado, strict=True) if abs(e) > 0
        ]
        err_rel: float | None = max(rels) if rels else (0.0 if diff == 0.0 else None)
        rep_out: Any = [_formatear_num(r) for r in reportado]
        esp_out: Any = [_formatear_num(e) for e in esperado]
    else:
        esp_f = float(esperado)
        diff = abs(float(reportado) - esp_f)
        err_rel = (diff / abs(esp_f)) if abs(esp_f) > 0 else (0.0 if diff == 0.0 else None)
        rep_out = _formatear_num(float(reportado))
        esp_out = _formatear_num(esp_f)

    # Redondeo consciente de los decimales reportados (R3.1 / U.6):
    # cuando el valor se reporta con precisión más fina que `min(tol, TOL_POR_DEFECTO)` (p. ej.
    # >= 4 decimales o notación científica) y |dif| <= media unidad del último dígito, es redondeo.
    umbral_red = min(tol, TOL_POR_DEFECTO)
    redondeo_ok = (
        media_unidad is not None
        and media_unidad < umbral_red
        and diff <= media_unidad * (1.0 + 1e-9)
    )
    fallo_abs = False if redondeo_ok else (diff > tol)
    es_prob = tipo in _TIPOS_PROBABILIDAD
    fallo_rel = False if redondeo_ok else (es_prob and err_rel is not None and err_rel > tol_rel)
    if fallo_abs and fallo_rel:
        criterio_fallo: str | None = "absoluto y relativo"
    elif fallo_abs:
        criterio_fallo = "absoluto"
    elif fallo_rel:
        criterio_fallo = "relativo"
    else:
        criterio_fallo = None

    destino.append(
        {
            "archivo": fuente,
            "linea": linea,
            "tipo": tipo,
            "expresion": expresion.strip(),
            "reportado": rep_out,
            "esperado": esp_out,
            "diferencia": _formatear_num(diff),
            "error_relativo": round(err_rel, 6) if err_rel is not None else None,
            "tol": tol,
            "tol_rel": tol_rel if es_prob else None,
            "criterio_fallo": criterio_fallo,
            "ok": not (fallo_abs or fallo_rel),
        }
    )


_PAT_SIMBOLO_DIST = re.compile(
    r"(?:\\chi\^2|chi\^2|chi2|χ2|\b[tz]\s*_|\b[Ff]\s*_"
    r"|(?:(?<![.\d])\b1\s*-\s*)?(?:\\Phi|\bPhi|Φ)\s*\("
    r"|(?:\\mathbb\s*\{P\}|\bP)\s*(?:_|\()"
    r"|(?:\\ddot\s*(?:\{\s*a\s*\}|a)|ä|\ba)\s*_\s*\{\s*\\overline)"
)

_RE_MARCADOR_INICIO = re.compile(r"^\s*(?:[-*+]|\([A-Za-z0-9]+\)|[A-Za-z0-9]+[.)])\s+$")
_RE_INCISO_PRE = re.compile(r"(?:^|\s)\([A-Za-z0-9]+\)\s+$")
_RE_PRE_ACOPLADO = re.compile(
    r"(?:(?<=\d)\.|(?:\d|[)+/×-]|(?<!\*)\*(?!\*)|\\cdot|\\times)\s*)$"
)
_RE_POST_OP = re.compile(
    r"^\s*(?:[+×/^]|(?<!\*)\*(?!\*)|\\cdot|\\times"
    r"|-(?=\s*(?:\d|[(\\[Φ]|[A-Za-z0-9_]+\s*[(_^])))"
)


_RE_SUBINDICE_SIMPLE = re.compile(r"[A-Za-z0-9]|[A-Za-z]{2,}")
_RE_SIMBOLO_CON_SUBINDICE = re.compile(r"(?:\\mathbb\s*\{P\}|[tzPFf])\s*_\s*$")


def _subindice_no_estadistico(ln: str, m: re.Match[str]) -> bool:
    """True si `m` es `t_`, `z_`, `P_`, `F_`... con subíndice de variable común (U.10.6).

    `P_0 = 40`, `P_w = 8`, `t_b = 10` son asignaciones de variables, no cuantiles ni
    probabilidades: el subíndice es un solo carácter (`0`, `w`, `b`) o una palabra
    alfabética sin barra invertida (`max`). Los subíndices de cuantil (`t_{12; 0.95}`,
    `z_{\\alpha/2}`, `F_{1, 10; 0.001}`, `t_{0.975}`) llevan números decimales, `;`, `,` o
    letras griegas y siguen marcándose.
    """
    if not _RE_SIMBOLO_CON_SUBINDICE.search(m.group(0)):
        return False
    resto = ln[m.end() :]
    llaves = re.match(r"\{([^{}]*)\}", resto)
    sub = llaves.group(1).strip() if llaves else resto[:1]
    return bool(_RE_SUBINDICE_SIMPLE.fullmatch(sub))


def _es_expresion_aislada(ln: str, start: int, end: int) -> bool:
    """Devuelve False si la coincidencia tiene coeficiente/operador delante o aritmética detrás."""
    pref = re.sub(r"\*\*\s*$", "", ln[:start])
    if (
        pref
        and not _RE_MARCADOR_INICIO.fullmatch(pref)
        and not _RE_INCISO_PRE.search(pref)
        and _RE_PRE_ACOPLADO.search(pref)
    ):
        return False
    return not _RE_POST_OP.match(ln[end:])


def _buscar_sin_verificar_en_linea(
    ln: str,
    num_ln: int,
    fuente: str,
    cubiertos: Sequence[tuple[int, int]],
) -> list[dict[str, Any]]:
    """Detecta símbolos de distribución/anualidad seguidos a profundidad 0 por `= <número>`."""
    hallados: list[dict[str, Any]] = []
    vistos_eq: set[int] = set()
    n = len(ln)
    for m in _PAT_SIMBOLO_DIST.finditer(ln):
        if any(a <= m.start() < b for a, b in cubiertos):
            continue
        if _subindice_no_estadistico(ln, m):
            continue
        prof_par = 0
        prof_llave = 0
        pos = m.start()
        while pos < n and (pos - m.start()) <= 80:
            ch = ln[pos]
            if ch == "(":
                prof_par += 1
            elif ch == ")" and prof_par > 0:
                prof_par -= 1
            elif ch == "{":
                prof_llave += 1
            elif ch == "}" and prof_llave > 0:
                prof_llave -= 1
            elif prof_par == 0 and prof_llave == 0:
                if ch in (",", ";") and pos > m.end():
                    break
                if ch == "=":
                    if pos in vistos_eq or any(a <= pos < b for a, b in cubiertos):
                        break
                    m_num = re.match(rf"\s*({_RE_NUM_VAL})(?![A-Za-z_])", ln[pos + 1 :])
                    if m_num and _es_expresion_aislada(ln, m.start(), pos + 1 + m_num.end()):
                        vistos_eq.add(pos)
                        frag = ln[m.start() : pos + 1 + m_num.end()].strip()
                        hallados.append(
                            {
                                "archivo": fuente,
                                "linea": num_ln,
                                "fragmento": frag,
                                "texto": ln.strip(),
                            }
                        )
                    break
            pos += 1
    return hallados


def _resolver_n_binomial_contexto(
    var_nom: str,
    contexto_vars: dict[str, tuple[str, tuple[float, ...]]],
    ultimo_binom_n: int | None,
) -> int | None:
    spec = contexto_vars.get(var_nom)
    if spec is not None and spec[0] in ("binom", "binom_n"):
        return int(spec[1][0])
    return ultimo_binom_n


def analizar_enunciados_texto(
    texto: str,
    *,
    fuente: str = "",
    tol: float = TOL_POR_DEFECTO,
    tol_rel: float = TOL_REL_PROBABILIDAD,
) -> dict[str, Any]:
    """Extrae y verifica cuantiles, $\\Phi$, probabilidades e intervalos, más no cubiertos.

    Fuente: `docs/ROADMAP.md` §H.3 y `docs/METODOLOGIA_ESTADISTICA.md` §5.
    Cuantiles e intervalos exactos usan tolerancia absoluta `tol` (`5e-4`); las probabilidades
    exigen además error relativo `<= tol_rel` (`1 %`).
    """
    sci_stats = _requiere_scipy()
    norm_texto = _normalizar_latex(texto)
    lineas = norm_texto.splitlines()
    hallazgos: list[dict[str, Any]] = []
    vistos: set[tuple[str, int, str, str]] = set()
    spans_linea: dict[int, list[tuple[int, int]]] = {}
    contexto_vars: dict[str, tuple[str, tuple[float, ...]]] = {}
    ultimo_binom_n: int | None = None
    hay_poisson_pregunta = False
    tasa_contexto: float | None = None

    pat_t = re.compile(rf"\bt\s*(?:_\s*\{{([^}}]+)\}}|\(\s*([^)]+)\s*\))\s*=\s*({_RE_NUM_VAL})")
    pat_chi_sub = re.compile(
        rf"(?:\\chi\^2|chi\^2|chi2|χ2)\s*_\s*\{{([^}}]+)\}}"
        rf"(?:\s*\(\s*([01]?\.\d+)\s*\))?\s*=\s*({_RE_NUM_VAL})"
    )
    pat_chi_int = re.compile(
        rf"(?:\\chi\^2|chi\^2|chi2|χ2)\s*_\s*(\d+)\s*\(\s*([01]?\.\d+)\s*\)\s*=\s*({_RE_NUM_VAL})"
    )
    pat_f = re.compile(
        rf"\b[Ff]\s*(?:_\s*\{{([^}}]+)\}}|\(\s*([^)]+)\s*\))\s*=\s*({_RE_NUM_VAL})"
    )
    pat_z = re.compile(rf"\bz\s*_\s*\{{?\s*(0?\.\d+)\s*\}}?\s*=\s*({_RE_NUM_VAL})")
    pat_phi_comp = re.compile(
        rf"\b1\s*-\s*(?:\\Phi|Phi|Φ)\s*\(\s*({_RE_NUM})\s*\)\s*=\s*({_RE_NUM_VAL})"
    )
    pat_phi = re.compile(rf"(?:\\Phi|Phi|Φ)\s*\(\s*({_RE_NUM})\s*\)\s*=\s*({_RE_NUM_VAL})")

    pat_tasa_ctx = re.compile(
        r"(?<![_{])\bi\s*=\s*(?:(0\.\d+)|(\d+(?:\.\d+)?)\s*(%|\\\%))"
    )
    pat_anualidad = re.compile(
        r"(\\ddot\s*(?:\{\s*a\s*\}|a)|ä|\ba)\s*_\s*\{\s*"
        r"(?:\\overline\s*\{(\d+)\s*\|?\}\s*\|?|(\d+)\s*\|)\s*"
        rf"(?:(\d+(?:\.\d+)?)\s*(%|\\\%)?)?\s*\}}\s*=\s*({_RE_NUM_VAL})"
    )
    pat_acum = re.compile(
        r"\(\s*1\s*\+\s*(\d+(?:\.\d+)?)\s*(%|\\\%)?\s*\)\s*\^\s*\{?\s*([-+]?\d+(?:\.\d+)?)\s*\}?"
        rf"\s*=\s*({_RE_NUM_VAL})"
    )
    pat_vn = re.compile(
        r"\bv(?:\s*_\s*\{?\s*(?:(0\.\d+)|(\d+(?:\.\d+)?)\s*(%|\\\%))\s*\}?)?"
        rf"\s*\^\s*\{{?\s*(\d+(?:\.\d+)?)\s*\}}?\s*=\s*({_RE_NUM_VAL})"
    )

    pat_def_binom = re.compile(
        r"(?:\b([A-Za-z][A-Za-z0-9_]*)\s*(?:\\sim|~)\s*)?"
        r"(?:Binomial|Binom|Bin)\s*\(\s*(\d+)\s*,\s*([^)]+)\)",
        re.I,
    )
    pat_def_b_corto = re.compile(
        r"\b([A-Za-z][A-Za-z0-9_]*)\s*(?:\\sim|~)\s*B\s*\(\s*(\d+)\s*,\s*([^)]+)\)"
    )
    pat_def_pois = re.compile(
        r"(?:\b([A-Za-z][A-Za-z0-9_]*)\s*(?:\\sim|~)\s*)?(?:Poisson|Pois)\s*\(\s*([^)]+)\)",
        re.I,
    )
    pat_def_chi = re.compile(
        r"\b([A-Za-z][A-Za-z0-9_]*)\s*(?:\\sim|~)\s*"
        r"(?:\\chi\^2|chi\^2|chi2|χ2)\s*(?:_\s*\{?\s*\(?(\d+)\)?\s*\}?|\(\s*(\d+)\s*\))"
    )
    pat_prob = re.compile(
        rf"(?:\\mathbb\s*\{{P\}}|P)\s*\(\s*([A-Za-z][A-Za-z0-9_]*)\s*(<=|>=|=|<|>)\s*"
        rf"({_RE_NUM})\s*\)\s*=\s*({_RE_NUM_VAL})"
    )
    pat_prob_sub_p = re.compile(
        rf"(?:\\mathbb\s*\{{P\}}|P)\s*_\s*\{{?\s*p\s*=\s*({_RE_NUM})\s*\}}?\s*"
        rf"\(\s*([A-Za-z][A-Za-z0-9_]*)\s*(<=|>=|=|<|>)\s*"
        rf"({_RE_NUM})\s*\)\s*=\s*({_RE_NUM_VAL})"
    )
    pat_cdf_poisson = re.compile(
        rf"\bF\s*_\s*\{{?\s*([A-Za-z][A-Za-z0-9_]*)\s*\}}?\s*"
        rf"\(\s*({_RE_NUM})\s*;\s*({_RE_NUM})\s*\)\s*=\s*({_RE_NUM_VAL})"
    )
    pat_prob_chi_inline = re.compile(
        rf"(?:\\mathbb\s*\{{P\}}|P)\s*\(\s*(?:\\chi\^2|chi\^2|chi2|χ2)\s*_\s*"
        rf"(?:\{{\s*\(?(\d+)\)?\s*\}}|\(?(\d+)\)?)\s*(<=|>=|<|>)\s*"
        rf"({_RE_NUM})\s*\)\s*=\s*({_RE_NUM_VAL})"
    )

    for num_ln, ln in enumerate(lineas, start=1):
        if ln.lstrip().startswith("#"):
            contexto_vars.clear()
            ultimo_binom_n = None
            hay_poisson_pregunta = False
            tasa_contexto = None

        for m_i in pat_tasa_ctx.finditer(ln):
            val_i = (
                float(m_i.group(1))
                if m_i.group(1) is not None
                else float(m_i.group(2)) / 100.0
            )
            if val_i > -1.0:
                tasa_contexto = val_i

        if re.search(r"\bpoisson\b", ln, re.I):
            hay_poisson_pregunta = True

        for pat_b in (pat_def_binom, pat_def_b_corto):
            for m in pat_b.finditer(ln):
                n_val = int(m.group(2))
                param_raw = m.group(3).strip()
                if n_val >= 1:
                    ultimo_binom_n = n_val
                    var_nom = m.group(1)
                    if re.fullmatch(_RE_NUM, param_raw) and 0.0 <= float(param_raw) <= 1.0:
                        if var_nom:
                            contexto_vars[var_nom] = ("binom", (float(n_val), float(param_raw)))
                    elif var_nom:
                        contexto_vars[var_nom] = ("binom_n", (float(n_val),))

        for m in pat_def_pois.finditer(ln):
            hay_poisson_pregunta = True
            var_nom = m.group(1)
            lam_raw = m.group(2).strip()
            if var_nom and re.fullmatch(_RE_NUM, lam_raw) and float(lam_raw) > 0.0:
                contexto_vars[var_nom] = ("poisson", (float(lam_raw),))
            elif var_nom:
                contexto_vars[var_nom] = ("poisson_sym", ())

        for m in pat_def_chi.finditer(ln):
            df_val = int(m.group(2) or m.group(3))
            if df_val >= 1:
                contexto_vars[m.group(1)] = ("chi2", (float(df_val),))

        for m in pat_t.finditer(ln):
            if not _es_expresion_aislada(ln, m.start(), m.end()):
                continue
            args_raw = m.group(1) or m.group(2)
            vals = _separar_args(args_raw)
            parsed = _separar_prob_y_dfs(vals, 1) if vals else None
            if parsed:
                p_val, [df] = parsed
                rep, mu_rep = _parsear_num_y_media_unidad(m.group(3))
                esp = _cuantil_simetrico(sci_stats.t, p_val, rep, df)
                _registrar(
                    hallazgos, vistos, fuente=fuente, linea=num_ln, tipo="cuantil_t",
                    expresion=m.group(0), reportado=rep, esperado=esp, tol=tol, tol_rel=tol_rel,
                    media_unidad=mu_rep, spans_linea=spans_linea, span=m.span(),
                )

        for m in pat_chi_sub.finditer(ln):
            if not _es_expresion_aislada(ln, m.start(), m.end()):
                continue
            args_raw = m.group(1) + (f", {m.group(2)}" if m.group(2) else "")
            vals = _separar_args(args_raw)
            parsed = _separar_prob_y_dfs(vals, 1) if vals else None
            if parsed:
                p_val, [df] = parsed
                rep, mu_rep = _parsear_num_y_media_unidad(m.group(3))
                esp = _cuantil_cola_cercana(sci_stats.chi2, p_val, rep, df)
                _registrar(
                    hallazgos, vistos, fuente=fuente, linea=num_ln, tipo="cuantil_chi2",
                    expresion=m.group(0), reportado=rep, esperado=esp, tol=tol, tol_rel=tol_rel,
                    media_unidad=mu_rep, spans_linea=spans_linea, span=m.span(),
                )
        for m in pat_chi_int.finditer(ln):
            if not _es_expresion_aislada(ln, m.start(), m.end()):
                continue
            df, p_val = int(m.group(1)), float(m.group(2))
            rep, mu_rep = _parsear_num_y_media_unidad(m.group(3))
            if df >= 1 and 0.0 < p_val < 1.0:
                esp = _cuantil_cola_cercana(sci_stats.chi2, p_val, rep, df)
                _registrar(
                    hallazgos, vistos, fuente=fuente, linea=num_ln, tipo="cuantil_chi2",
                    expresion=m.group(0), reportado=rep, esperado=esp, tol=tol, tol_rel=tol_rel,
                    media_unidad=mu_rep, spans_linea=spans_linea, span=m.span(),
                )

        for m in pat_f.finditer(ln):
            if not _es_expresion_aislada(ln, m.start(), m.end()):
                continue
            args_raw = m.group(1) or m.group(2)
            vals = _separar_args(args_raw)
            parsed = _separar_prob_y_dfs(vals, 2) if vals else None
            if parsed:
                p_val, [d1, d2] = parsed
                rep, mu_rep = _parsear_num_y_media_unidad(m.group(3))
                esp = _cuantil_cola_cercana(sci_stats.f, p_val, rep, d1, d2)
                _registrar(
                    hallazgos, vistos, fuente=fuente, linea=num_ln, tipo="cuantil_F",
                    expresion=m.group(0), reportado=rep, esperado=esp, tol=tol, tol_rel=tol_rel,
                    media_unidad=mu_rep, spans_linea=spans_linea, span=m.span(),
                )

        for m in pat_z.finditer(ln):
            if not _es_expresion_aislada(ln, m.start(), m.end()):
                continue
            p_val = float(m.group(1))
            rep, mu_rep = _parsear_num_y_media_unidad(m.group(2))
            if 0.0 < p_val < 1.0:
                esp = _cuantil_simetrico(sci_stats.norm, p_val, rep)
                _registrar(
                    hallazgos, vistos, fuente=fuente, linea=num_ln, tipo="cuantil_z",
                    expresion=m.group(0), reportado=rep, esperado=esp, tol=tol, tol_rel=tol_rel,
                    media_unidad=mu_rep, spans_linea=spans_linea, span=m.span(),
                )

        for m in pat_phi_comp.finditer(ln):
            if not _es_expresion_aislada(ln, m.start(), m.end()):
                continue
            x_val = float(m.group(1))
            rep, mu_rep = _parsear_num_y_media_unidad(m.group(2))
            esp = float(sci_stats.norm.sf(x_val))
            _registrar(
                hallazgos, vistos, fuente=fuente, linea=num_ln, tipo="phi_comp",
                expresion=m.group(0), reportado=rep, esperado=esp, tol=tol, tol_rel=tol_rel,
                media_unidad=mu_rep, spans_linea=spans_linea, span=m.span(),
            )

        for m in pat_phi.finditer(ln):
            if (
                any(a <= m.start() < b for a, b in spans_linea.get(num_ln, ()))
                or not _es_expresion_aislada(ln, m.start(), m.end())
            ):
                continue
            x_val = float(m.group(1))
            rep, mu_rep = _parsear_num_y_media_unidad(m.group(2))
            esp = float(sci_stats.norm.cdf(x_val))
            _registrar(
                hallazgos, vistos, fuente=fuente, linea=num_ln, tipo="phi",
                expresion=m.group(0), reportado=rep, esperado=esp, tol=tol, tol_rel=tol_rel,
                media_unidad=mu_rep, spans_linea=spans_linea, span=m.span(),
            )

        for m in pat_prob_sub_p.finditer(ln):
            if not _es_expresion_aislada(ln, m.start(), m.end()):
                continue
            p_sub = float(m.group(1))
            var_nom, op = m.group(2), m.group(3)
            k_raw = float(m.group(4))
            rep_raw, mu_rep = _parsear_num_y_media_unidad(m.group(5))
            n_bin = _resolver_n_binomial_contexto(var_nom, contexto_vars, ultimo_binom_n)
            if n_bin is not None and 0.0 <= p_sub <= 1.0:
                esp_p = _prob_discreta(sci_stats.binom(n_bin, p_sub), op, k_raw)
                if esp_p is not None:
                    _registrar(
                        hallazgos, vistos, fuente=fuente, linea=num_ln, tipo="prob_binomial",
                        expresion=m.group(0), reportado=rep_raw, esperado=esp_p,
                        tol=tol, tol_rel=tol_rel, media_unidad=mu_rep,
                        spans_linea=spans_linea, span=m.span(),
                    )

        for m in pat_cdf_poisson.finditer(ln):
            if not _es_expresion_aislada(ln, m.start(), m.end()):
                continue
            var_nom = m.group(1)
            k_raw, mu_val = float(m.group(2)), float(m.group(3))
            rep_raw, mu_rep = _parsear_num_y_media_unidad(m.group(4))
            es_pois_var = contexto_vars.get(var_nom, ("", ()))[0] in ("poisson", "poisson_sym")
            if (es_pois_var or hay_poisson_pregunta) and mu_val > 0.0:
                esp_p = _prob_discreta(sci_stats.poisson(mu_val), "<=", k_raw)
                if esp_p is not None:
                    _registrar(
                        hallazgos, vistos, fuente=fuente, linea=num_ln, tipo="prob_poisson",
                        expresion=m.group(0), reportado=rep_raw, esperado=esp_p,
                        tol=tol, tol_rel=tol_rel, media_unidad=mu_rep,
                        spans_linea=spans_linea, span=m.span(),
                    )

        for m in pat_prob_chi_inline.finditer(ln):
            if not _es_expresion_aislada(ln, m.start(), m.end()):
                continue
            df_val = int(m.group(1) or m.group(2))
            op, x_val = m.group(3), float(m.group(4))
            rep_raw, mu_rep = _parsear_num_y_media_unidad(m.group(5))
            if df_val >= 1:
                esp_p = _prob_continua(sci_stats.chi2(df_val), op, x_val)
                if esp_p is not None:
                    _registrar(
                        hallazgos, vistos, fuente=fuente, linea=num_ln, tipo="prob_chi2",
                        expresion=m.group(0), reportado=rep_raw, esperado=esp_p,
                        tol=tol, tol_rel=tol_rel, media_unidad=mu_rep,
                        spans_linea=spans_linea, span=m.span(),
                    )

        for m in pat_prob.finditer(ln):
            if not _es_expresion_aislada(ln, m.start(), m.end()):
                continue
            var_nom, op = m.group(1), m.group(2)
            k_raw = float(m.group(3))
            rep_raw, mu_rep = _parsear_num_y_media_unidad(m.group(4))
            spec = contexto_vars.get(var_nom)
            if spec is None or spec[0] in ("binom_n", "poisson_sym"):
                continue
            familia, params = spec
            if familia == "binom":
                esp_p = _prob_discreta(sci_stats.binom(int(params[0]), params[1]), op, k_raw)
                tipo_p = "prob_binomial"
            elif familia == "poisson":
                esp_p = _prob_discreta(sci_stats.poisson(params[0]), op, k_raw)
                tipo_p = "prob_poisson"
            else:
                esp_p = _prob_continua(sci_stats.chi2(int(params[0])), op, k_raw)
                tipo_p = "prob_chi2"
            if esp_p is not None:
                _registrar(
                    hallazgos, vistos, fuente=fuente, linea=num_ln, tipo=tipo_p,
                    expresion=m.group(0), reportado=rep_raw, esperado=esp_p,
                    tol=tol, tol_rel=tol_rel, media_unidad=mu_rep,
                    spans_linea=spans_linea, span=m.span(),
                )

        # Factores financieros (U.6, Kellison 2009 §1.4-1.5, §3.2-3.3)
        for m in pat_anualidad.finditer(ln):
            if not _es_expresion_aislada(ln, m.start(), m.end()):
                continue
            anticipada = m.group(1).strip() != "a"
            n_val = int(m.group(2) or m.group(3))
            if m.group(4) is not None:
                i_val = float(m.group(4))
                if m.group(5):
                    i_val /= 100.0
                tasa_contexto = i_val
            else:
                i_val = tasa_contexto
            if i_val is not None and i_val > -1.0:
                rep_raw, mu_rep = _parsear_num_y_media_unidad(m.group(6))
                esp_a = anualidad(n_val, i_val, anticipada=anticipada)
                _registrar(
                    hallazgos, vistos, fuente=fuente, linea=num_ln,
                    tipo="anualidad_anticipada" if anticipada else "anualidad",
                    expresion=m.group(0), reportado=rep_raw, esperado=esp_a,
                    tol=tol, tol_rel=tol_rel, media_unidad=mu_rep,
                    spans_linea=spans_linea, span=m.span(),
                )

        for m in pat_acum.finditer(ln):
            if not _es_expresion_aislada(ln, m.start(), m.end()):
                continue
            i_val = float(m.group(1))
            if m.group(2):
                i_val /= 100.0
            n_exp = float(m.group(3))
            if i_val > -1.0:
                rep_raw, mu_rep = _parsear_num_y_media_unidad(m.group(4))
                esp_ac = (1.0 + i_val) ** n_exp
                _registrar(
                    hallazgos, vistos, fuente=fuente, linea=num_ln, tipo="factor_acumulacion",
                    expresion=m.group(0), reportado=rep_raw, esperado=esp_ac,
                    tol=tol, tol_rel=tol_rel, media_unidad=mu_rep,
                    spans_linea=spans_linea, span=m.span(),
                )

        for m in pat_vn.finditer(ln):
            if not _es_expresion_aislada(ln, m.start(), m.end()):
                continue
            if m.group(1) is not None:
                i_val = float(m.group(1))
            elif m.group(2) is not None:
                i_val = float(m.group(2)) / 100.0
            else:
                i_val = tasa_contexto
            n_exp = float(m.group(4))
            if i_val is not None and i_val > -1.0:
                rep_raw, mu_rep = _parsear_num_y_media_unidad(m.group(5))
                esp_v = (1.0 + i_val) ** (-n_exp)
                _registrar(
                    hallazgos, vistos, fuente=fuente, linea=num_ln, tipo="factor_descuento",
                    expresion=m.group(0), reportado=rep_raw, esperado=esp_v,
                    tol=tol, tol_rel=tol_rel, media_unidad=mu_rep,
                    spans_linea=spans_linea, span=m.span(),
                )

    # Intervalos exactos (por línea y respaldo por párrafo si se parte en varias líneas)
    ventanas: list[tuple[int, str]] = []
    for num_ln, ln in enumerate(lineas, start=1):
        limpia_ln = ln.strip()
        if limpia_ln:
            ventanas.append((num_ln, limpia_ln))
    linea_actual = 1
    for parrafo in re.split(r"\n\s*\n", norm_texto):
        limpio = " ".join(parrafo.splitlines()).strip()
        if limpio and not (
            re.search(r"clopper[-\s]*pearson", limpio, re.I)
            and re.search(r"poisson[^\n.]{0,30}exact|garwood", limpio, re.I)
        ):
            ventanas.append((linea_actual, limpio))
        linea_actual += parrafo.count("\n") + 2

    vistos_cp: set[tuple[str, str]] = set()
    vistos_pe: set[tuple[str, str]] = set()
    for num_ln, bloque in ventanas:
        if re.search(r"clopper[-\s]*pearson", bloque, re.I):
            m_n = re.search(r"\bn\s*=\s*(\d+)", bloque)
            m_s = re.search(r"\b[sxk]\s*=\s*(\d+)", bloque)
            if not (m_n and m_s):
                m_de = re.search(r"(\d+)\s+(?:[eé]xitos?\s+)?de\s+(\d+)", bloque, re.I)
                if m_de:
                    s_val, n_val = int(m_de.group(1)), int(m_de.group(2))
                else:
                    s_val, n_val = -1, -1
            else:
                n_val, s_val = int(m_n.group(1)), int(m_s.group(1))
            lim = _extraer_limites(bloque)
            if lim and 0 <= s_val <= n_val and n_val >= 1:
                alpha = _extraer_alfa(bloque)
                clave_cp = (f"{n_val}:{s_val}:{alpha:g}", f"{lim[0]}:{lim[1]}")
                if clave_cp not in vistos_cp:
                    vistos_cp.add(clave_cp)
                    lo_e, hi_e = _clopper_pearson_exacto(s_val, n_val, alpha)
                    _registrar(
                        hallazgos, vistos, fuente=fuente, linea=num_ln,
                        tipo="clopper_pearson",
                        expresion=f"Clopper-Pearson(n={n_val}, s={s_val}, alpha={alpha:g})",
                        reportado=[lim[0], lim[1]], esperado=[lo_e, hi_e],
                        tol=tol, tol_rel=tol_rel,
                    )

        if re.search(r"poisson[^\n.]{0,30}exact|exact[^\n.]{0,30}poisson|garwood", bloque, re.I):
            m_k = re.search(r"\b[ksx]\s*=\s*(\d+)", bloque)
            m_t = re.search(r"\b[Tn]\s*=\s*(\d+(?:\.\d+)?)", bloque)
            lim = _extraer_limites(bloque)
            if lim and m_k:
                k_val = int(m_k.group(1))
                exp_val = float(m_t.group(1)) if m_t else 1.0
                alpha = _extraer_alfa(bloque)
                clave_pe = (f"{k_val}:{exp_val:g}:{alpha:g}", f"{lim[0]}:{lim[1]}")
                if k_val >= 0 and exp_val > 0 and clave_pe not in vistos_pe:
                    vistos_pe.add(clave_pe)
                    lo_e, hi_e = _poisson_exacto(k_val, alpha, exposicion=exp_val)
                    _registrar(
                        hallazgos, vistos, fuente=fuente, linea=num_ln,
                        tipo="poisson_exacto",
                        expresion=f"Poisson-exacto(k={k_val}, T={exp_val:g}, alpha={alpha:g})",
                        reportado=[lim[0], lim[1]], esperado=[lo_e, hi_e],
                        tol=tol, tol_rel=tol_rel,
                    )

    sin_verificar: list[dict[str, Any]] = []
    for num_ln, ln in enumerate(lineas, start=1):
        sin_verificar.extend(
            _buscar_sin_verificar_en_linea(ln, num_ln, fuente, spans_linea.get(num_ln, ()))
        )

    return {"items": hallazgos, "sin_verificar": sin_verificar}


def verificar_enunciados_texto(
    texto: str,
    *,
    fuente: str = "",
    tol: float = TOL_POR_DEFECTO,
    tol_rel: float = TOL_REL_PROBABILIDAD,
) -> list[dict[str, Any]]:
    """Compatibilidad: devuelve solo la lista de ítems de `analizar_enunciados_texto`."""
    return analizar_enunciados_texto(texto, fuente=fuente, tol=tol, tol_rel=tol_rel)["items"]


def _archivos_enunciados_por_defecto(base: Path) -> list[Path]:
    entregables = base / "entregables"
    encontrados: list[Path] = []
    for nom in ("SIMULACROS.md", "GUIA_PARCIAL.md"):
        cand = entregables / nom
        if cand.is_file():
            encontrados.append(cand)
    dir_completa = entregables / "guia_completa"
    if dir_completa.is_dir():
        encontrados.extend(sorted(dir_completa.rglob("*.tex")))
    return encontrados


def verificar_enunciados(
    materia: str,
    raiz_trabajo: Path | None = None,
    *,
    archivos: Sequence[Path] | None = None,
    tol: float = TOL_POR_DEFECTO,
    tol_rel: float = TOL_REL_PROBABILIDAD,
) -> dict[str, Any]:
    """Recalcula cuantiles, probabilidades e intervalos en enunciados de `trabajo/<materia>/`.

    Fuente: `docs/ROADMAP.md` §H.3 y `docs/METODOLOGIA_ESTADISTICA.md` §5.
    Guarda el reporte en `trabajo/<materia>/13_verificacion_enunciados.json`.
    """
    _requiere_scipy()
    base = (raiz_trabajo or Path("trabajo")) / materia
    rutas = list(archivos) if archivos is not None else _archivos_enunciados_por_defecto(base)
    if not rutas:
        raise FileNotFoundError(
            f"No hay SIMULACROS.md ni guía en {base / 'entregables'} para verificar enunciados."
        )

    items: list[dict[str, Any]] = []
    sin_verificar: list[dict[str, Any]] = []
    fuentes_str: list[str] = []
    for ruta in rutas:
        try:
            rel = str(ruta.relative_to(base))
        except ValueError:
            rel = str(ruta)
        fuentes_str.append(rel)
        res_doc = analizar_enunciados_texto(
            ruta.read_text(encoding="utf-8"), fuente=rel, tol=tol, tol_rel=tol_rel
        )
        items.extend(res_doc["items"])
        sin_verificar.extend(res_doc["sin_verificar"])

    fallidos = [it for it in items if not it["ok"]]
    errores = [
        f"{it['archivo']}:{it['linea']} [{it['tipo']}] `{it['expresion']}` "
        f"reporta {it['reportado']} vs esperado {it['esperado']} "
        f"(dif={it['diferencia']}, rel={it['error_relativo']}, criterio={it['criterio_fallo']})"
        for it in fallidos
    ]
    salida: dict[str, Any] = {
        "materia": materia,
        "tol": tol,
        "tol_rel_probabilidad": tol_rel,
        "archivos": fuentes_str,
        "n_verificados": len(items),
        "n_ok": len(items) - len(fallidos),
        "n_fallidos": len(fallidos),
        "n_sin_verificar": len(sin_verificar),
        "valido": len(fallidos) == 0,
        "items": items,
        "sin_verificar": sin_verificar,
        "errores": errores,
        "procedencia": construir_procedencia(base, tuple(fuentes_str)),
    }
    destino = base / "13_verificacion_enunciados.json"
    destino.write_text(json.dumps(salida, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return salida


__all__ = [
    "TOL_POR_DEFECTO",
    "TOL_REL_PROBABILIDAD",
    "analizar_enunciados_texto",
    "verificar_enunciados",
    "verificar_enunciados_texto",
]
