"""Paso 4 (opcional): similitud de fórmulas por estructura, no por texto.

Dos ejercicios pueden ser el mismo con otros nombres de variable y otros coeficientes
(`\\dot x = y - x(x^2+y^2)` frente a `\\dot u = -v - 2u(u^2+v^2)`); la similitud de texto
(TF-IDF) lo ve poco. Aquí se comparan las fórmulas LaTeX de cada ítem:

- **Con sympy** (opcional): cada fórmula se parsea con `sympy.parsing.latex.parse_latex` y se
  convierte en un árbol de operadores con símbolos canónicos (toda variable es `S`; los números
  son `N` o conservan su valor). La similitud es el Jaccard ponderado (Ruzicka) de las bolsas
  de subárboles de operadores: Σ min(a, b) / Σ max(a, b). Ruzicka (1958), Jaccard generalizado
  a multiconjuntos; la bolsa de subárboles sigue a Collins & Duffy (2002), *Convolution Kernels
  for Natural Language*.
- **Sin sympy** (o si la fórmula no se deja parsear): Jaccard ponderado de tokens LaTeX, con las
  letras como `S` y los dígitos como `N`. La salida dice qué método se usó para cada par.

No se inventan umbrales: junto a cada puntaje va la línea base (p95 de los pares del material)
y el número de fórmulas comparadas. Es un puntaje descriptivo, no una prueba de copia.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from analisis_profesor.esquemas import Item, leer_jsonl
from analisis_profesor.procedencia import construir_procedencia
from analisis_profesor.similitud import _percentil_lineal

METODO_ARBOL = "sympy_arbol"
METODO_TOKENS = "jaccard_latex"
AVISO_SIN_SYMPY = (
    "sympy (con un parser LaTeX: antlr4-python3-runtime==4.11.* o lark) no está disponible: "
    "la similitud de fórmulas usa Jaccard de tokens LaTeX"
)

_RE_MATEMATICAS = re.compile(
    r"\$\$(.+?)\$\$"
    r"|(?<!\\)\$(.+?)(?<!\\)\$"
    r"|\\\[(.+?)\\\]"
    r"|\\\((.+?)\\\)"
    r"|\\begin\{(?:equation|align|aligned|gather|eqnarray|cases|array)\*?\}(.+?)"
    r"\\end\{(?:equation|align|aligned|gather|eqnarray|cases|array)\*?\}",
    re.DOTALL,
)
_RE_TOKEN = re.compile(r"\\[A-Za-z]+|[A-Za-z]|\d+(?:\.\d+)?|[=<>+\-*/^_|!]")
_SEPARADORES = re.compile(r"\\\\|&|\\qquad|\\quad|\\,|\;|\\!|\\ ")
_ADORNOS = re.compile(r"\\(?:displaystyle|left|right|big|Big|bigg|Bigg|limits)\b")


def extraer_formulas(texto: str) -> list[str]:
    """Fórmulas LaTeX de un texto, partidas por `\\\\`, `&`, `\\quad` y comas de primer nivel."""
    crudas = [next(g for g in m.groups() if g is not None) for m in _RE_MATEMATICAS.finditer(texto)]
    salida: list[str] = []
    for cruda in crudas:
        for trozo in _SEPARADORES.split(cruda):
            for parte in _partir_nivel_cero(trozo):
                limpia = _ADORNOS.sub(" ", parte).strip()
                if limpia:
                    salida.append(re.sub(r"\s+", " ", limpia))
    return salida


def _partir_nivel_cero(trozo: str) -> list[str]:
    partes: list[str] = []
    prof, ini = 0, 0
    for i, ch in enumerate(trozo):
        if ch in "({[":
            prof += 1
        elif ch in ")}]":
            prof -= 1
        elif ch in ",;" and prof == 0:
            partes.append(trozo[ini:i])
            ini = i + 1
    partes.append(trozo[ini:])
    return partes


# ---------------------------------------------------------------- tokens (respaldo sin sympy)


def tokens_latex(formula: str, constantes: bool = False) -> Counter[str]:
    """Bolsa de tokens LaTeX: comandos y operadores tal cual, letras → `S`, números → `N`."""
    bolsa: Counter[str] = Counter()
    for tok in _RE_TOKEN.findall(formula):
        if tok[0] == "\\" or tok in "=<>+-*/^_|!":
            bolsa[tok] += 1
        elif tok[0].isdigit():
            bolsa[f"N{tok}" if constantes else "N"] += 1
        else:
            bolsa["S"] += 1
    return bolsa


# ---------------------------------------------------------------- árbol de operadores (sympy)


def _parsear_latex(formula: str):
    """Expresión sympy de la fórmula o `None` si no hay parser o no la entiende."""
    try:
        from sympy.parsing.latex import parse_latex
    except ImportError:
        return None
    f = re.sub(r"\\d?dot\s*\{?([A-Za-z])\}?", r"\1_{d}", formula)
    f = re.sub(r"([A-Za-z])\s*'", r"\1_{p}", f)
    # `x(x^2+y^2)` es un producto, no la función `x`; sympy lo leería como `x(...)`.
    f = re.sub(r"(?<![A-Za-z\\])([A-Za-z])(_\{[^{}]*\})?\s*\(", r"\1\2 \\cdot (", f)
    f = re.sub(r"\\(?:text|mathrm|mathbf|operatorname)\{[^{}]*\}", " ", f)
    for backend in ("antlr", "lark"):
        try:
            expr = parse_latex(f, backend=backend)
        except Exception:  # sympy lanza ImportError, LaTeXParsingError, errores de antlr...
            continue
        if hasattr(expr, "args") and type(expr).__name__ != "Tree":
            return expr
    return None


def _aplanar(expr, clase) -> list:
    """Argumentos de `expr` con los de sus hijos de la misma clase asociativa subidos un nivel.

    `parse_latex` no evalúa, así que `-2u(u^2+v^2)` llega como `Mul(Mul(-1, Mul(2, u)), ...)`;
    sin aplanar, el mismo producto con otro coeficiente tendría otro árbol.
    """
    salida: list = []
    for a in expr.args:
        salida.extend(_aplanar(a, clase) if isinstance(a, clase) else [a])
    return salida


def _nodo(expr, constantes: bool, bolsa: Counter[str]) -> str:
    """Representación canónica del subárbol; suma al `bolsa` cada nodo de operador."""
    from sympy import Add, Mul
    from sympy.core.function import AppliedUndef

    if expr.is_Symbol:
        return "S"
    if expr.is_Number:
        return f"N{expr}" if constantes else "N"
    if not expr.args:
        return type(expr).__name__
    if isinstance(expr, Add | Mul):
        args = _aplanar(expr, type(expr))
        if isinstance(expr, Mul) and not constantes:
            # Los coeficientes numéricos no son estructura: `2u(…)` y `-u(…)` son el mismo producto.
            args = [a for a in args if not a.is_Number]
            if not args:
                return "N"
            if len(args) == 1:
                return _nodo(args[0], constantes, bolsa)
        hijos = sorted(_nodo(a, constantes, bolsa) for a in args)
    else:
        hijos = [_nodo(a, constantes, bolsa) for a in expr.args]
    nombre = "F" if isinstance(expr, AppliedUndef) else expr.func.__name__
    rep = f"{nombre}({','.join(hijos)})"
    bolsa[rep] += 1
    return rep


def arbol_operadores(formula: str, constantes: bool = False) -> Counter[str] | None:
    """Bolsa de subárboles de operadores de una fórmula (símbolos canónicos), o `None`."""
    expr = _parsear_latex(formula)
    if expr is None:
        return None
    bolsa: Counter[str] = Counter()
    _nodo(expr, constantes, bolsa)
    return bolsa


# ---------------------------------------------------------------- comparación


def jaccard_ponderado(a: Counter[str], b: Counter[str]) -> float | None:
    """Σ min / Σ max sobre multiconjuntos; `None` si ambos están vacíos."""
    claves = a.keys() | b.keys()
    den = sum(max(a[k], b[k]) for k in claves)
    if den == 0:
        return None
    return sum(min(a[k], b[k]) for k in claves) / den


def sympy_disponible() -> bool:
    """Hay sympy y alguno de sus parsers LaTeX funciona (se prueba con una fórmula mínima)."""
    return _parsear_latex("x+1") is not None


class _Huella:
    """Bolsas de un ítem: con árbol (si sympy lo entiende) y con tokens, con y sin constantes."""

    def __init__(self, texto: str, usar_sympy: bool):
        formulas = extraer_formulas(texto)
        self.n_formulas = len(formulas)
        self.tokens: Counter[str] = Counter()
        self.tokens_c: Counter[str] = Counter()
        self.arbol: Counter[str] = Counter()
        self.arbol_c: Counter[str] = Counter()
        self.n_leidas = 0
        for f in formulas:
            self.tokens.update(tokens_latex(f))
            self.tokens_c.update(tokens_latex(f, constantes=True))
            if usar_sympy and (a := arbol_operadores(f)) is not None:
                self.n_leidas += 1
                self.arbol.update(a)
                self.arbol_c.update(arbol_operadores(f, constantes=True) or {})


def comparar_huellas(x: _Huella, y: _Huella, usar_sympy: bool) -> dict | None:
    """Puntaje de un par de ítems; `None` si alguno no tiene fórmulas comparables."""
    if usar_sympy and x.arbol and y.arbol:
        s = jaccard_ponderado(x.arbol, y.arbol)
        if s is not None:
            sc = jaccard_ponderado(x.arbol_c, y.arbol_c)
            return {"similitud": s, "con_constantes": sc, "metodo": METODO_ARBOL}
    s = jaccard_ponderado(x.tokens, y.tokens)
    if s is None:
        return None
    return {
        "similitud": s,
        "con_constantes": jaccard_ponderado(x.tokens_c, y.tokens_c),
        "metodo": METODO_TOKENS,
    }


def similitud_formulas(a: str, b: str, *, usar_sympy: bool | None = None) -> dict:
    """Similitud de las fórmulas LaTeX de dos textos (ver el módulo)."""
    activo = sympy_disponible() if usar_sympy is None else (usar_sympy and sympy_disponible())
    ha, hb = _Huella(a, activo), _Huella(b, activo)
    r = comparar_huellas(ha, hb, activo)
    res: dict = {"n_formulas": [ha.n_formulas, hb.n_formulas], "similitud": None}
    if r is not None:
        res.update(
            similitud=round(r["similitud"], 3),
            con_constantes=None if r["con_constantes"] is None else round(r["con_constantes"], 3),
            metodo=r["metodo"],
        )
    if not activo or (r is not None and r["metodo"] == METODO_TOKENS):
        res["aviso"] = AVISO_SIN_SYMPY if not activo else (
            "alguna fórmula no se pudo parsear con sympy: este par usa Jaccard de tokens LaTeX"
        )
    return res


def calcular_similitud_formulas(
    materia: str,
    raiz_trabajo: Path | None = None,
    *,
    top: int = 3,
    usar_sympy: bool | None = None,
) -> dict:
    """`03_items.jsonl` -> `04_similitud_formulas.json` (no toca `04_similitud.json`)."""
    base_dir = (raiz_trabajo or Path("trabajo")) / materia
    items = [it for it in leer_jsonl(base_dir / "03_items.jsonl", Item) if not it.padre_id]
    activo = sympy_disponible() if usar_sympy is None else (usar_sympy and sympy_disponible())
    huellas = {it.id: _Huella(it.texto, activo) for it in items}
    con_formulas = {i for i, h in huellas.items() if h.tokens}

    material = [it for it in items if it.tipo_doc in ("tarea", "clase", "notas")]
    mat_ids = [it.id for it in material if it.id in con_formulas]
    pares = []
    for i, ida in enumerate(mat_ids):
        for idb in mat_ids[i + 1 :]:
            r = comparar_huellas(huellas[ida], huellas[idb], activo)
            if r is not None:
                pares.append(r["similitud"])
    p95 = _percentil_lineal(pares, 95.0) if pares else 0.0

    examenes = sorted(
        (it for it in items if it.tipo_doc == "examen"),
        key=lambda it: (it.fecha or "9999-99-99", it.documento_id, it.id),
    )
    preguntas: dict[str, dict] = {}
    previos: list[Item] = []
    fechas_doc: dict[str, list[Item]] = {}
    for it in examenes:
        fechas_doc.setdefault(it.documento_id, []).append(it)
    for doc_id in dict.fromkeys(it.documento_id for it in examenes):
        grupo = fechas_doc[doc_id]
        referencia = material + previos
        for q in grupo:
            if q.id not in con_formulas:
                continue
            cands = []
            for ref in referencia:
                if ref.id not in con_formulas:
                    continue
                r = comparar_huellas(huellas[q.id], huellas[ref.id], activo)
                if r is not None:
                    cands.append((ref.id, r))
            cands.sort(key=lambda c: (-c[1]["similitud"], c[0]))
            preguntas[q.id] = {
                "n_formulas": huellas[q.id].n_formulas,
                "mas_parecidos": [
                    {
                        "id": cid,
                        "similitud": round(r["similitud"], 3),
                        "con_constantes": (
                            None if r["con_constantes"] is None else round(r["con_constantes"], 3)
                        ),
                        "metodo": r["metodo"],
                        "n_formulas": huellas[cid].n_formulas,
                    }
                    for cid, r in cands[:top]
                ],
                "sobre_p95_material": bool(cands) and cands[0][1]["similitud"] > p95,
            }
        previos.extend(grupo)

    metodos = {
        m["metodo"] for p in preguntas.values() for m in p["mas_parecidos"]
    } or {METODO_ARBOL if activo else METODO_TOKENS}
    resultado: dict = {
        "metodo": METODO_ARBOL if activo else METODO_TOKENS,
        "metodos_usados": sorted(metodos),
        "linea_base_material": {
            "n_items": len(mat_ids),
            "n_pares": len(pares),
            "p95": round(p95, 3),
        },
        "n_items_con_formulas": len(con_formulas),
        "n_items": len(items),
        "preguntas_examen": preguntas,
        "procedencia": construir_procedencia(base_dir, ("03_items.jsonl",)),
    }
    if not activo:
        resultado["aviso"] = AVISO_SIN_SYMPY
    elif METODO_TOKENS in metodos:
        resultado["aviso"] = (
            "algunos pares usan Jaccard de tokens LaTeX porque sympy no pudo parsear sus fórmulas"
        )
    (base_dir / "04_similitud_formulas.json").write_text(
        json.dumps(resultado, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return resultado


__all__: Sequence[str] = (
    "arbol_operadores",
    "calcular_similitud_formulas",
    "extraer_formulas",
    "jaccard_ponderado",
    "similitud_formulas",
    "sympy_disponible",
    "tokens_latex",
)
