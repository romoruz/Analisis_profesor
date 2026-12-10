"""Chequeos automáticos de la transcripción (paso 2): lo que un script puede ver sin leer el PDF.

Revisa `trabajo/<id>/02_texto/*.md` y reporta, por documento y ubicación:

- `latex`: `$` impares, llaves `{}` sin cerrar, `\\left`/`\\right` o `\\begin`/`\\end` desparejados;
- `puntos`: los puntos de las preguntas no suman el total esperado (`puntos_total:` en la
  cabecera del documento, o `[formato]` de `materia.toml`) o hay preguntas sin puntos;
- `numeracion`: preguntas o ejercicios repetidos, incisos fuera de orden y, en exámenes, saltos
  en la numeración (en tareas un salto es solo aviso: se asignan ejercicios sueltos);
- `ilegible`: cuántas marcas `[ilegible]` hay (aviso: es el marcador legítimo del protocolo,
  pero cada una es un hueco que hay que mirar).

Los errores hacen fallar el comando; `ilegible` y los saltos de numeración en tareas son avisos.
Solo biblioteca estándar.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from analisis_profesor.config import leer_config_materia

TOLERANCIA_PUNTOS = 1e-9
_RE_PREGUNTA = re.compile(
    r"^##\s+(?:Pregunta|Question|Problem|Exercise)\s+(\d+)\b(.*)$", re.IGNORECASE
)
_RE_EJERCICIO = re.compile(r"^##\s+(?:Ejercicio|Exercise|Problem|Question)\s+(\d+)([a-zA-Z]?)\b")
_RE_PUNTOS = re.compile(r"\(\s*(\d+(?:\.\d+)?)\s*(?:puntos?|points?|pts?\.?)")
_RE_INCISO = re.compile(r"^###\s+([a-z])\)\s*$", re.IGNORECASE)
_RE_ENTORNO = re.compile(r"\\(begin|end)\s*\{([^{}]*)\}")


@dataclass(frozen=True)
class Hallazgo:
    """Un problema (o aviso) encontrado en un documento transcrito."""

    documento: str
    codigo: str  # latex | puntos | numeracion | ilegible
    severidad: str  # error | aviso
    ubicacion: str
    detalle: str

    def como_dict(self) -> dict[str, str]:
        return {
            "documento": self.documento,
            "codigo": self.codigo,
            "severidad": self.severidad,
            "ubicacion": self.ubicacion,
            "detalle": self.detalle,
        }


def _cabecera(texto: str) -> tuple[dict[str, str], str]:
    """Pares `clave: valor` de la cabecera (antes del primer `## `) y el cuerpo restante."""
    corte = re.search(r"^##\s", texto, re.MULTILINE)
    cab = texto[: corte.start()] if corte else texto
    meta: dict[str, str] = {}
    for ln in cab.splitlines():
        if ln.startswith("#") or ":" not in ln:
            continue
        clave, valor = ln.split(":", maxsplit=1)
        meta[clave.strip().lower()] = valor.split("<-", maxsplit=1)[0].strip()
    return meta, texto[corte.start() :] if corte else ""


def _bloques(texto: str) -> list[tuple[str, int, str]]:
    """Bloques `## ...` como `(encabezado, línea_1_based, contenido)`; el 0.º es la cabecera."""
    lineas = texto.splitlines()
    marcas = [i for i, ln in enumerate(lineas) if ln.startswith("## ")]
    bloques = [("(cabecera)", 1, "\n".join(lineas[: marcas[0]] if marcas else lineas))]
    for k, i in enumerate(marcas):
        fin = marcas[k + 1] if k + 1 < len(marcas) else len(lineas)
        bloques.append((lineas[i].strip(), i + 1, "\n".join(lineas[i + 1 : fin])))
    return bloques


def problemas_latex(texto: str) -> list[str]:
    """Descripciones de problemas de LaTeX balanceado en un trozo de texto (vacío = bien)."""
    sin_escapes = re.sub(r"\\[\\${}]", "  ", texto)
    sin_dobles = sin_escapes.replace("$$", "")
    out: list[str] = []
    if sin_escapes.count("$$") % 2:
        out.append("`$$` sin cerrar")
    if sin_dobles.count("$") % 2:
        out.append("`$` sin cerrar (cantidad impar)")
    profundidad = 0
    for ch in sin_escapes:
        if ch == "{":
            profundidad += 1
        elif ch == "}":
            profundidad -= 1
            if profundidad < 0:
                break
    if profundidad > 0:
        out.append(f"llave `{{` sin cerrar ({profundidad})")
    elif profundidad < 0:
        out.append("llave `}` sin abrir")
    izq, der = len(re.findall(r"\\left\b", texto)), len(re.findall(r"\\right\b", texto))
    if izq != der:
        out.append(f"`\\left` ({izq}) y `\\right` ({der}) no coinciden")
    pila: list[str] = []
    for m in _RE_ENTORNO.finditer(texto):
        if m.group(1) == "begin":
            pila.append(m.group(2))
        elif pila and pila[-1] == m.group(2):
            pila.pop()
        else:
            out.append(f"`\\end{{{m.group(2)}}}` sin `\\begin` correspondiente")
            break
    else:
        if pila:
            out.append(f"`\\begin{{{pila[-1]}}}` sin `\\end`")
    return out


def _numeracion(numeros: list[int], etiqueta: str) -> tuple[list[str], list[str]]:
    """`(repetidos, huecos)` de una numeración que debería ir 1..N."""
    repetidos: list[str] = []
    if not numeros:
        return repetidos, []
    vistos: set[int] = set()
    for n in numeros:
        if n in vistos:
            repetidos.append(f"{etiqueta} {n} repetida")
        vistos.add(n)
    faltan = [n for n in range(1, max(numeros) + 1) if n not in vistos]
    huecos = [f"faltan {etiqueta.lower()}s: {', '.join(map(str, faltan))}"] if faltan else []
    return repetidos, huecos


def _total_esperado(
    meta: dict[str, str], config: dict, n_no_optativas: int
) -> tuple[float | None, str]:
    if (declarado := meta.get("puntos_total")) is not None:
        try:
            return float(declarado), "puntos_total del documento"
        except ValueError:
            return None, ""
    fmt = config.get("formato") or {}
    if fmt.get("puntos_total") is not None:
        return float(fmt["puntos_total"]), "[formato].puntos_total"
    por_pregunta = fmt.get("puntos_por_pregunta") or []
    if por_pregunta and len(por_pregunta) == n_no_optativas:
        return float(sum(por_pregunta)), "suma de [formato].puntos_por_pregunta"
    return None, ""


def chequear_documento(ruta: Path, config: dict | None = None) -> list[Hallazgo]:
    """Chequea un `02_texto/<doc>.md` y devuelve sus hallazgos."""
    texto = ruta.read_text(encoding="utf-8")
    doc = ruta.stem
    meta, _ = _cabecera(texto)
    tipo = meta.get("tipo", "otro").lower()
    hallazgos: list[Hallazgo] = []

    for encabezado, linea, contenido in _bloques(texto):
        cuerpo = contenido if encabezado != "(cabecera)" else ""
        for problema in problemas_latex(cuerpo):
            hallazgos.append(
                Hallazgo(doc, "latex", "error", f"línea {linea}: {encabezado}", problema)
            )

    n_ileg = len(re.findall(r"\[ilegible\]", texto, re.IGNORECASE))
    if n_ileg:
        hallazgos.append(
            Hallazgo(doc, "ilegible", "aviso", "documento", f"{n_ileg} marca(s) `[ilegible]`")
        )

    lineas = texto.splitlines()
    if tipo == "examen":
        preguntas: list[tuple[int, str, int]] = []
        for i, ln in enumerate(lineas, start=1):
            if m := _RE_PREGUNTA.match(ln):
                preguntas.append((int(m.group(1)), m.group(2), i))
        repetidos, huecos = _numeracion([p[0] for p in preguntas], "Pregunta")
        for problema in repetidos + huecos:
            hallazgos.append(Hallazgo(doc, "numeracion", "error", "preguntas", problema))
        puntos: list[float] = []
        sin_puntos: list[int] = []
        for n, resto, _i in preguntas:
            optativa = bool(re.search(r"optativa|optional", resto, re.IGNORECASE))
            m_p = _RE_PUNTOS.search(resto)
            if m_p is None:
                sin_puntos.append(n)
            elif not optativa:
                puntos.append(float(m_p.group(1)))
        if sin_puntos and puntos:
            hallazgos.append(
                Hallazgo(
                    doc,
                    "puntos",
                    "error",
                    "preguntas",
                    f"preguntas sin puntos: {', '.join(map(str, sin_puntos))}",
                )
            )
        elif puntos:
            n_no_opt = sum(
                1 for _n, r, _i in preguntas if not re.search(r"optativa|optional", r, re.I)
            )
            esperado, origen = _total_esperado(meta, config or {}, n_no_opt)
            suma = sum(puntos)
            if esperado is not None and abs(suma - esperado) > TOLERANCIA_PUNTOS:
                hallazgos.append(
                    Hallazgo(
                        doc,
                        "puntos",
                        "error",
                        "preguntas",
                        f"los puntos suman {suma:g} y se esperaban {esperado:g} ({origen})",
                    )
                )
    elif tipo == "tarea":
        ejercicios = [int(m.group(1)) for ln in lineas if (m := _RE_EJERCICIO.match(ln))]
        repetidos, huecos = _numeracion(ejercicios, "Ejercicio")
        for problema in repetidos:
            hallazgos.append(Hallazgo(doc, "numeracion", "error", "ejercicios", problema))
        # Las tareas suelen asignar ejercicios sueltos de un libro (3, 5, 7): un hueco es aviso.
        for problema in huecos:
            hallazgos.append(Hallazgo(doc, "numeracion", "aviso", "ejercicios", problema))

    if tipo in ("examen", "tarea"):
        hallazgos.extend(_chequear_incisos(doc, lineas))
    return hallazgos


def _chequear_incisos(doc: str, lineas: list[str]) -> list[Hallazgo]:
    """Los incisos `### a)` de cada bloque deben ir a, b, c... sin saltos."""
    hallazgos: list[Hallazgo] = []
    actual = "(inicio)"
    letras: list[str] = []

    def cerrar() -> None:
        esperadas = [chr(ord("a") + k) for k in range(len(letras))]
        if letras and letras != esperadas:
            hallazgos.append(
                Hallazgo(
                    doc,
                    "numeracion",
                    "error",
                    actual,
                    f"incisos {', '.join(letras)} (se esperaba {', '.join(esperadas)})",
                )
            )

    for ln in lineas:
        if ln.startswith("## "):
            cerrar()
            actual, letras = ln.strip(), []
        elif m := _RE_INCISO.match(ln):
            letras.append(m.group(1).lower())
    cerrar()
    return hallazgos


def chequear_transcripcion(materia: str, raiz_trabajo: Path | None = None) -> dict:
    """Chequea todos los `.md` de `trabajo/<materia>/02_texto/`.

    Devuelve `{"documentos": n, "hallazgos": [...], "errores": n, "avisos": n, "limpio": bool}`.
    `limpio` es verdadero si no hay ni errores ni avisos.
    """
    base = (raiz_trabajo or Path("trabajo")) / materia
    texto_dir = base / "02_texto"
    if not texto_dir.is_dir():
        raise FileNotFoundError(f"no existe {texto_dir}")
    config: dict = {}
    if (base / "materia.toml").is_file() or (base / "materia.json").is_file():
        config = leer_config_materia(base)
    archivos = sorted(texto_dir.glob("*.md"))
    hallazgos: list[Hallazgo] = []
    for ruta in archivos:
        hallazgos.extend(chequear_documento(ruta, config))
    errores = sum(1 for h in hallazgos if h.severidad == "error")
    return {
        "materia": materia,
        "documentos": len(archivos),
        "hallazgos": [h.como_dict() for h in hallazgos],
        "errores": errores,
        "avisos": len(hallazgos) - errores,
        "limpio": not hallazgos,
    }
