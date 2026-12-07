"""Paso 9 del protocolo: validación de citas de ítems y cifras en `GUIA_PARCIAL.md`."""
from __future__ import annotations

import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from analisis_profesor.esquemas import Item, leer_jsonl
from analisis_profesor.etiquetas import leer_etiquetas
from analisis_profesor.procedencia import verificar_procedencia_trabajo

_PATRON_URL = re.compile(r"https?://[^\s)\]>]+")
_PATRON_ID = re.compile(
    r"(?<![:/\\\w.])"
    r"([A-Za-z](?:[A-Za-z0-9_-]|\.(?=[A-Za-z0-9_-]))*:(?:Q\d+|\d+)[a-z]{0,2})"
    r"(?![\w:/%-]|\.\d)"
)
_PATRON_EXAMEN_FUENTE = re.compile(r"\b(?:parcial|final|examen)\b", re.IGNORECASE)
_PATRON_VERIFICADO = re.compile(r"\\verificado(?![A-Za-z])")
_PATRON_COMO_USAR = re.compile(
    r"\\section\{Cómo usar esta guía\}.*?(?=\\section\{|\\chapter\{|\\end\{document\}|\Z)",
    re.DOTALL,
)
_PATRON_SECCION_3 = re.compile(
    r"^##\s+(?:3\b.*|.*temas\s+por\s+probabilidad\b.*)$",
    re.IGNORECASE | re.MULTILINE,
)
_PATRON_H2 = re.compile(r"^##\s", re.MULTILINE)
_PATRON_SEPARADOR = re.compile(r"^[\s|:-]+$")
_PATRON_NUM_SIMPLE = re.compile(r"^[~≈]?\s*(\d+(?:[.,]\d+)?|\.\d+)\s*(%?)$")
_PATRON_INTERVALO = re.compile(
    r"^[\[(]?\s*(\d+(?:[.,]\d+)?|\.\d+)\s*%?\s*"
    r"(,|;|–|—|-|\ba\b)\s*"
    r"(\d+(?:[.,]\d+)?|\.\d+)\s*%?\s*[\])]?\s*%?$"
)


def extraer_ids_citados(texto: str) -> list[str]:
    """Extrae todos los identificadores con formato de ítem (`<doc>:<n>` o `<doc>:Q<n>`)."""
    limpio = _PATRON_URL.sub(" ", texto)
    return sorted(set(_PATRON_ID.findall(limpio)))


def _extraer_seccion_temas(texto: str) -> str | None:
    m = _PATRON_SECCION_3.search(texto)
    if m is None:
        return None
    resto = texto[m.end() :]
    siguiente = _PATRON_H2.search(resto)
    return resto[: siguiente.start()] if siguiente else resto


def _dividir_fila_md(linea: str) -> list[str]:
    recortada = linea.strip()
    if recortada.startswith("|"):
        recortada = recortada[1:]
    if recortada.endswith("|"):
        recortada = recortada[:-1]
    return [celda.strip() for celda in recortada.split("|")]


def _parsear_tabla_markdown(seccion: str) -> tuple[list[str], list[list[str]]] | None:
    bloque: list[str] = []
    for ln in seccion.splitlines():
        s = ln.strip()
        if s.startswith("|"):
            bloque.append(s)
        elif bloque:
            break
    if not bloque:
        return None

    cabecera = _dividir_fila_md(bloque[0])
    filas: list[list[str]] = []
    for idx, ln in enumerate(bloque[1:], start=1):
        if idx == 1 and "-" in ln and _PATRON_SEPARADOR.match(ln):
            continue
        filas.append(_dividir_fila_md(ln))
    return cabecera, filas


def _limpiar_celda_num(celda: str) -> str:
    return celda.replace("`", "").replace("*", "").strip()


def _parsear_numero(celda: str) -> float | None:
    limpia = _limpiar_celda_num(celda)
    m = _PATRON_NUM_SIMPLE.match(limpia)
    if m is None:
        return None
    val = float(m.group(1).replace(",", "."))
    return val / 100.0 if m.group(2) == "%" else val


def _parsear_intervalo(celda: str) -> tuple[float, float] | None:
    limpia = _limpiar_celda_num(celda)
    m = _PATRON_INTERVALO.match(limpia)
    if m is None:
        return None
    txt_a, sep, txt_b = m.group(1), m.group(2), m.group(3)
    if sep == "," and ("," in txt_a or "," in txt_b):
        return None
    a = float(txt_a.replace(",", "."))
    b = float(txt_b.replace(",", "."))
    if "%" in limpia:
        a /= 100.0
        b /= 100.0
    return a, b


def _validar_cabecera_intervalo(cabecera: str) -> str | None:
    nums = tuple(re.findall(r"\d+(?:\.\d+)?", cabecera))
    if nums and nums not in {("90",), ("5", "95"), ("0.05", "0.95")}:
        return (
            f"La cabecera del intervalo en la tabla dice '{cabecera}', pero "
            "07_modelo.json reporta cuantiles 5-95 % (Intervalo 90 %)."
        )
    return None


def _localizar_columnas(cabecera: list[str]) -> dict[str, int]:
    cols: dict[str, int] = {}
    for idx, cruda in enumerate(cabecera):
        h = cruda.replace("`", "").replace("*", "").strip().lower()
        if "tipo" not in cols and (
            h in {"tipo", "arquetipo", "clave", "tema"}
            or h.startswith(("tipo ", "arquetipo "))
        ):
            cols["tipo"] = idx
        elif "p" not in cols and re.fullmatch(r"p(?:\s*\(.*\))?|p_base|prob(?:abilidad)?", h):
            cols["p"] = idx
        elif "ic" not in cols and ("intervalo" in h or h.startswith("ic")):
            cols["ic"] = idx
        elif "sensibilidad" not in cols and ("sensibilidad" in h or "mín" in h or "min" in h):
            cols["sensibilidad"] = idx
        elif "evidencia" not in cols and ("evidencia" in h or "ids" in h or "citas" in h):
            cols["evidencia"] = idx
    return cols


def _verificar_par_modelo(
    k: str,
    campo: str,
    celda: str,
    ref_lo: float,
    ref_hi: float,
    tolerancia: float,
    discrepancias: list[dict[str, Any]],
) -> None:
    par = _parsear_intervalo(celda)
    ref = [round(float(ref_lo), 4), round(float(ref_hi), 4)]
    if par is None:
        discrepancias.append(
            {
                "arquetipo": k,
                "campo": campo,
                "guia": celda,
                "modelo": ref,
                "motivo": "formato de intervalo no reconocido",
            }
        )
        return
    if abs(par[0] - ref_lo) > tolerancia or abs(par[1] - ref_hi) > tolerancia:
        discrepancias.append(
            {
                "arquetipo": k,
                "campo": campo,
                "guia": [round(par[0], 4), round(par[1], 4)],
                "modelo": ref,
            }
        )


def _validar_tabla_temas(
    texto_guia: str,
    modelo: dict[str, Any],
    ids_validos: set[str],
    tolerancia: float,
) -> tuple[list[str], list[str], list[dict[str, Any]], list[str], list[str]]:
    errores: list[str] = []
    discrepancias: list[dict[str, Any]] = []
    en_tabla: list[str] = []
    sin_evidencia: list[str] = []

    seccion = _extraer_seccion_temas(texto_guia)
    if seccion is None:
        errores.append("Falta la sección '## 3. Temas por probabilidad' en la guía.")
        return en_tabla, list(modelo.get("K", [])), discrepancias, sin_evidencia, errores

    tabla = _parsear_tabla_markdown(seccion)
    if tabla is None:
        errores.append("No se encontró tabla Markdown en '## 3. Temas por probabilidad'.")
        return en_tabla, list(modelo.get("K", [])), discrepancias, sin_evidencia, errores

    cabecera, filas = tabla
    if not filas:
        errores.append("La tabla de temas está vacía.")
        return en_tabla, list(modelo.get("K", [])), discrepancias, sin_evidencia, errores

    cols = _localizar_columnas(cabecera)
    requeridas = ["tipo", "p", "evidencia"]
    if "p_q05" in modelo and "p_q95" in modelo:
        requeridas.append("ic")
    if "p_min" in modelo and "p_max" in modelo:
        requeridas.append("sensibilidad")
    faltan_cols = [c for c in requeridas if c not in cols]
    if faltan_cols:
        errores.append(f"Faltan columnas esperadas en la tabla de temas: {', '.join(faltan_cols)}.")
        return en_tabla, list(modelo.get("K", [])), discrepancias, sin_evidencia, errores

    if "ic" in cols:
        err_ic = _validar_cabecera_intervalo(cabecera[cols["ic"]])
        if err_ic:
            errores.append(err_ic)

    k_lista = list(modelo.get("K", []))
    k_set = set(k_lista)
    vistos: set[str] = set()
    p_base = modelo.get("p_base", {})
    p_q05, p_q95 = modelo.get("p_q05", {}), modelo.get("p_q95", {})
    p_min, p_max = modelo.get("p_min", {}), modelo.get("p_max", {})

    for fila in filas:
        if len(fila) < len(cabecera):
            errores.append(f"Fila incompleta en tabla de temas: {fila}.")
            continue
        k = fila[cols["tipo"]].replace("`", "").replace("*", "").strip()
        if k not in k_set:
            errores.append(f"Arquetipo desconocido en tabla de temas: '{k}'.")
            continue
        if k in vistos:
            errores.append(f"Arquetipo duplicado en tabla de temas: '{k}'.")
            continue
        vistos.add(k)
        en_tabla.append(k)

        celda_p = fila[cols["p"]]
        val_p = _parsear_numero(celda_p)
        ref_p = float(p_base[k])
        if val_p is None:
            discrepancias.append(
                {
                    "arquetipo": k,
                    "campo": "p",
                    "guia": celda_p,
                    "modelo": round(ref_p, 4),
                    "motivo": "formato numérico no reconocido",
                }
            )
        elif abs(val_p - ref_p) > tolerancia:
            discrepancias.append(
                {
                    "arquetipo": k,
                    "campo": "p",
                    "guia": round(val_p, 4),
                    "modelo": round(ref_p, 4),
                }
            )

        if "ic" in cols and k in p_q05 and k in p_q95:
            _verificar_par_modelo(
                k, "intervalo_90", fila[cols["ic"]], float(p_q05[k]), float(p_q95[k]),
                tolerancia, discrepancias,
            )
        if "sensibilidad" in cols and k in p_min and k in p_max:
            _verificar_par_modelo(
                k, "sensibilidad", fila[cols["sensibilidad"]], float(p_min[k]), float(p_max[k]),
                tolerancia, discrepancias,
            )

        citas_fila = [
            cid for cid in extraer_ids_citados(fila[cols["evidencia"]]) if cid in ids_validos
        ]
        if not citas_fila:
            sin_evidencia.append(k)

    faltantes = [k for k in k_lista if k not in vistos]
    if faltantes:
        errores.append(
            f"Faltan arquetipos de 07_modelo.json en la tabla de temas: {', '.join(faltantes)}."
        )
    if sin_evidencia:
        errores.append(
            "Filas sin ningún ítem existente citado en Evidencia: "
            + ", ".join(sin_evidencia)
            + "."
        )
    if discrepancias:
        errores.append(
            f"Hay {len(discrepancias)} discrepancia(s) numérica(s) respecto a 07_modelo.json."
        )
    return en_tabla, faltantes, discrepancias, sin_evidencia, errores


def validar_guia(
    materia: str,
    raiz_trabajo: Path | None = None,
    ruta_guia: Path | None = None,
    tolerancia: float = 0.011,
) -> dict[str, Any]:
    """Comprueba que las citas y cifras de `GUIA_PARCIAL.md` coincidan con los JSON/JSONL."""
    trabajo_dir = (raiz_trabajo or Path("trabajo")) / materia
    ruta_items = trabajo_dir / "03_items.jsonl"
    ruta_modelo = trabajo_dir / "07_modelo.json"
    guia_path = ruta_guia or (trabajo_dir / "entregables" / "GUIA_PARCIAL.md")

    for ruta in (ruta_items, ruta_modelo, guia_path):
        if not ruta.is_file():
            raise FileNotFoundError(f"No existe el archivo requerido: {ruta}")

    ids_validos = {it.id for it in leer_jsonl(ruta_items, Item)}
    modelo = json.loads(ruta_modelo.read_text(encoding="utf-8"))
    texto_guia = guia_path.read_text(encoding="utf-8")

    ids_citados = extraer_ids_citados(texto_guia)
    ids_inexistentes = [cid for cid in ids_citados if cid not in ids_validos]

    errores: list[str] = []
    if ids_inexistentes:
        errores.append(
            f"IDs citados inexistentes en 03_items.jsonl ({len(ids_inexistentes)}): "
            + ", ".join(ids_inexistentes)
            + "."
        )

    en_tabla, faltantes, discrepancias, sin_evidencia, err_tabla = _validar_tabla_temas(
        texto_guia, modelo, ids_validos, tolerancia
    )
    errores.extend(err_tabla)

    salidas_desfasadas, avisos_proc, errores_proc = verificar_procedencia_trabajo(trabajo_dir)
    errores.extend(errores_proc)

    temas_malos = {d["arquetipo"] for d in discrepancias} | set(sin_evidencia)
    temas_validados = sum(1 for k in en_tabla if k not in temas_malos)
    avisos: list[str] = list(avisos_proc)
    if not ids_citados:
        avisos.append("La guía no cita ningún ID de ítem.")

    resultado: dict[str, Any] = {
        "materia": materia,
        "guia": str(guia_path),
        "valida": len(errores) == 0,
        "tolerancia": tolerancia,
        "n_items_disponibles": len(ids_validos),
        "n_ids_citados": len(ids_citados),
        "ids_citados": ids_citados,
        "ids_inexistentes": ids_inexistentes,
        "temas_validados": temas_validados,
        "arquetipos_en_tabla": en_tabla,
        "arquetipos_faltantes": faltantes,
        "discrepancias_modelo": discrepancias,
        "filas_sin_evidencia": sin_evidencia,
        "salidas_desfasadas": salidas_desfasadas,
        "avisos": avisos,
        "errores": errores,
    }
    (trabajo_dir / "09_validacion_guia.json").write_text(
        json.dumps(resultado, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return resultado


def _quitar_comentarios_tex(texto: str) -> str:
    lineas_out: list[str] = []
    for ln in texto.splitlines():
        esc = False
        corte = len(ln)
        for idx, ch in enumerate(ln):
            if esc:
                esc = False
                continue
            if ch == "\\":
                esc = True
                continue
            if ch == "%":
                corte = idx
                break
        lineas_out.append(ln[:corte])
    return "\n".join(lineas_out)


def _limpiar_tex_para_validacion(texto: str, *, es_principal: bool = False) -> str:
    sin_com = _quitar_comentarios_tex(texto)
    if es_principal:
        if (idx_doc := sin_com.find("\\begin{document}")) != -1:
            sin_com = sin_com[idx_doc + len("\\begin{document}") :]
        sin_com = _PATRON_COMO_USAR.sub("", sin_com)
    return sin_com


def _leer_grupo_llaves(texto: str, pos: int) -> tuple[str, int] | None:
    n = len(texto)
    while pos < n and texto[pos].isspace():
        pos += 1
    if pos >= n or texto[pos] != "{":
        return None
    prof = 0
    inicio = pos + 1
    i = pos
    while i < n:
        ch = texto[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "{":
            prof += 1
        elif ch == "}":
            prof -= 1
            if prof == 0:
                return texto[inicio:i], i + 1
        i += 1
    return None


def _extraer_entornos_tex(texto: str, nombre: str, n_args: int) -> list[list[str]]:
    patron = re.compile(rf"\\begin\{{{re.escape(nombre)}\}}")
    resultados: list[list[str]] = []
    for m in patron.finditer(texto):
        pos = m.end()
        args: list[str] = []
        valido = True
        for _ in range(n_args):
            res = _leer_grupo_llaves(texto, pos)
            if res is None:
                valido = False
                break
            contenido, pos = res
            args.append(contenido)
        if valido:
            resultados.append(args)
    return resultados


def _parsear_p_enelexamen(texto_p: str) -> tuple[bool, float | None]:
    limpio = texto_p.replace("\\%", "%").strip()
    limpio = re.sub(r"^(?:p\s*=\s*|[~≈]\s*)", "", limpio, flags=re.IGNORECASE).strip()
    if limpio.lower() in ("n/d", "nd", "n.d."):
        return True, None
    return False, _parsear_numero(limpio)


_PAT_SOLUCIONES_SIM = re.compile(
    r"\\(?:sub)?section\*?\{[^}]*(?:soluci[oó]n|solutions?|answer\s+key)[^}]*\}"
    r"|\\label\{sec:solsim\}",
    re.IGNORECASE,
)
_PAT_FIN_SECCION = re.compile(r"\\(?:chapter|section)\*?\{")
_PAT_PREG_SIM = re.compile(
    r"(?:\\item(?:\[\s*\\textbf\{\s*|\s+\\textbf\{\s*)|\\textbf\{\s*|\\(?:sub){1,2}section\*?\{[^}]*\b)"
    r"(?:P|Problema\s+|Pregunta\s+|Ejercicio\s+|Problem\s+|Question\s+|Exercise\s+)(\d+)[.:]?"
    r"(?:\s*\}\s*\]|\s*\}|[^}]*\})"
)
_PAT_INCISO_INLINE = re.compile(
    r"(?:(?:^|[\s$\[{])|\\(?:textbf|emph)\{\s*|\\item\[\s*(?:\\textbf\{\s*)?)"
    r"\(([a-z])\)(?:\s*\})?(?:\s*\])?"
)
_PAT_PARAM_NIVEL = re.compile(
    r"(?:1\s*-\s*)?\\alpha(?:\s*/\s*2)?\s*=\s*0?\.\d+"
)
_PAT_OPCION_CORCHETE = re.compile(r"\[[^\]]*=[^\]]*\]")
_PAT_SUBINDICE_EQ = re.compile(r"_\{[^{}]*=[^{}]*\}")
_FIN_NUM = (
    r"(?![\s]*(?:[\d+\-*/^A-Za-z(\[]|\.\d"
    r"|\\(?!(?:text|mbox|quad|qquad|verificado)\b)))"
)
_PAT_RESULTADO_NUM_TEX = re.compile(
    r"=\s*(?:"
    r"[\(\[]\s*[+-]?\d+(?:\.\d+)?\s*[,;]\s*[+-]?\d+(?:\.\d+)?\s*[\)\]]"
    r"|[+-]?\d+(?:\.\d+)?\s*(?:\\times|×|\\cdot)\s*10\^\s*\{?\s*[+-]?\d+\s*\}?"
    r"|[+-]?\d+(?:\.\d+)?[eE][+-]?\d+"
    rf"|[+-]?\d+\.\d+{_FIN_NUM}"
    rf"|\\(?:d|t)?frac\{{\s*[+-]?\d+\s*\}}\{{\s*\d+\s*\}}{_FIN_NUM}"
    rf"|[+-]?\d+/\d+{_FIN_NUM}"
    rf"|(?:-\d+|(?:\+)?(?:[2-9]|\d{{2,}})){_FIN_NUM}"
    r")"
)
_PAT_SOLUCION_MARCA = re.compile(
    r"\\solucion\b|\\(?:textbf|emph)\{\s*(?:Soluci[oó]n|Solution)[.:]?\s*\}",
    re.IGNORECASE,
)


def _extraer_resultados_numericos_tex(bloque: str) -> list[str]:
    """Cuenta resultados numéricos calculados (`= decimal`, intervalo, fracción, entero o sci)."""
    s = re.sub(r"=\s*\$+", "= ", bloque)
    s = re.sub(r"\$+\s*=", " =", s)
    s = re.sub(r"\$\$|\$|\\\(|\\\)|\\\[|\\\]", " ; ", s)
    s = s.replace(r"\,", " ").replace(r"\;", " ").replace(r"\ ", " ")
    for cmd in (r"\left", r"\right", r"\bigl", r"\bigr", r"\Bigl", r"\Bigr", r"\big", r"\Big"):
        s = s.replace(cmd, "")
    s = s.replace(r"\approx", "=").replace("≈", "=").replace("−", "-")
    s = _PAT_OPCION_CORCHETE.sub(" ", s)
    s = _PAT_SUBINDICE_EQ.sub(" ", s)
    s = _PAT_PARAM_NIVEL.sub("", s)
    return [m.group(0).strip() for m in _PAT_RESULTADO_NUM_TEX.finditer(s)]


def _extraer_ejemplos_con_cuerpo(texto: str) -> list[tuple[str, str]]:
    """Extrae pares `(fuente, cuerpo)` balanceando entornos `ejemplo` anidados o sin cerrar."""
    pat_ini = re.compile(r"\\begin\{ejemplo\}")
    pat_tok = re.compile(r"\\(begin|end)\{ejemplo\}")
    salida: list[tuple[str, str]] = []
    pos_busq = 0
    while True:
        m = pat_ini.search(texto, pos_busq)
        if not m:
            break
        res = _leer_grupo_llaves(texto, m.end())
        if res is None:
            pos_busq = m.end()
            continue
        fuente, pos_cuerpo = res
        prof = 1
        fin_cuerpo = len(texto)
        siguiente_pos = len(texto)
        for tok in pat_tok.finditer(texto, pos_cuerpo):
            if tok.group(1) == "begin":
                prof += 1
            else:
                prof -= 1
                if prof == 0:
                    fin_cuerpo = tok.start()
                    siguiente_pos = tok.end()
                    break
        # Si quedó sin cerrar y hay otro \begin{ejemplo} después, cortar antes del siguiente
        if prof > 0:
            m_sig = pat_ini.search(texto, pos_cuerpo)
            if m_sig:
                fin_cuerpo = m_sig.start()
                siguiente_pos = m_sig.start()
        salida.append((fuente, texto[pos_cuerpo:fin_cuerpo]))
        pos_busq = siguiente_pos
    return salida


def _cierra_con_verificado(bloque: str) -> bool:
    limpio = re.sub(r"(?:\\end\{(?:enumerate|itemize)\}|[\s.,;])+$", "", bloque)
    return bool(re.search(r"\\verificado\s*$", limpio))


def _partir_incisos_simulado(cuerpo_p: str) -> tuple[str, list[tuple[str, str]]]:
    """Separa incisos `(a), (b)...` en bloque de solución (enumerate anidado o inline)."""
    m_enum = re.search(r"\\begin\{enumerate\}(?:\[[^\]]*\])?", cuerpo_p)
    tiene_inline_previo = bool(
        m_enum
        and any(
            mc.group(1) == "a"
            for mc in _PAT_INCISO_INLINE.finditer(cuerpo_p[: m_enum.start()])
        )
    )
    if m_enum and not tiene_inline_previo:
        pat_lista = re.compile(
            r"\\(begin|end)\{(enumerate|itemize|description)\}|\\item\b(?:\[[^\]]*\])?"
        )
        prof_enum = 1
        prof_sub = 0
        pos_items: list[tuple[int, int]] = []
        fin_enum = -1
        for tok in pat_lista.finditer(cuerpo_p, m_enum.end()):
            accion, env = tok.group(1), tok.group(2)
            if accion == "begin":
                if env == "enumerate":
                    prof_enum += 1
                else:
                    prof_sub += 1
            elif accion == "end":
                if env == "enumerate":
                    prof_enum -= 1
                    if prof_enum == 0:
                        fin_enum = tok.start()
                        break
                elif prof_sub > 0:
                    prof_sub -= 1
            elif prof_enum == 1 and prof_sub == 0:
                pos_items.append((tok.start(), tok.end()))
        if fin_enum != -1 and pos_items:
            pref = cuerpo_p[: m_enum.start()]
            incisos: list[tuple[str, str]] = []
            for idx, (_ini, fin_tok) in enumerate(pos_items):
                fin_i = pos_items[idx + 1][0] if idx + 1 < len(pos_items) else fin_enum
                letra = chr(ord("a") + idx)
                incisos.append((letra, cuerpo_p[fin_tok:fin_i]))
            return pref, incisos

    cands = list(_PAT_INCISO_INLINE.finditer(cuerpo_p))
    secuenciales: list[re.Match[str]] = []
    esperada = "a"
    for mc in cands:
        if mc.group(1) == esperada:
            secuenciales.append(mc)
            esperada = chr(ord(esperada) + 1)
    if not secuenciales:
        return cuerpo_p, []
    pref = cuerpo_p[: secuenciales[0].start()]
    incisos_out: list[tuple[str, str]] = []
    for idx, mc in enumerate(secuenciales):
        fin_i = secuenciales[idx + 1].start() if idx + 1 < len(secuenciales) else len(cuerpo_p)
        incisos_out.append((mc.group(1), cuerpo_p[mc.end() : fin_i]))
    return pref, incisos_out


def _sin_verificar_en_simulado(texto: str, archivo: str) -> list[dict[str, Any]]:
    """Detecta soluciones con resultados numéricos sin `\\verificado` en `cap_simulado.tex`."""
    m_sol = _PAT_SOLUCIONES_SIM.search(texto)
    if not m_sol:
        return []
    resto = texto[m_sol.end() :]
    m_fin = _PAT_FIN_SECCION.search(resto)
    seccion = resto[: m_fin.start()] if m_fin else resto
    marcas = list(_PAT_PREG_SIM.finditer(seccion))
    if not marcas:
        return []

    hallados: list[dict[str, Any]] = []
    for idx, m in enumerate(marcas):
        num = m.group(1)
        fin = marcas[idx + 1].start() if idx + 1 < len(marcas) else len(seccion)
        cuerpo_p = seccion[m.end() : fin]
        pref, incisos = _partir_incisos_simulado(cuerpo_p)
        if incisos:
            # Si toda la pregunta cierra con un único \verificado al final y ningún inciso
            # anterior tiene \verificado propio, cubre toda la pregunta.
            verifs_previos = any(
                _PATRON_VERIFICADO.search(sub) for _, sub in incisos[:-1]
            ) or bool(_PATRON_VERIFICADO.search(pref))
            if _cierra_con_verificado(cuerpo_p) and not verifs_previos:
                continue
            if not _PATRON_VERIFICADO.search(pref):
                nums_pref = _extraer_resultados_numericos_tex(pref)
                if nums_pref:
                    hallados.append(
                        {
                            "archivo": archivo,
                            "origen": "cap_simulado",
                            "referencia": f"P{num}",
                            "n_resultados_numericos": len(nums_pref),
                            "resultados": nums_pref[:6],
                        }
                    )
            for letra, sub in incisos:
                if _PATRON_VERIFICADO.search(sub):
                    continue
                nums = _extraer_resultados_numericos_tex(sub)
                if nums:
                    hallados.append(
                        {
                            "archivo": archivo,
                            "origen": "cap_simulado",
                            "referencia": f"P{num}({letra})",
                            "n_resultados_numericos": len(nums),
                            "resultados": nums[:6],
                        }
                    )
        else:
            if _PATRON_VERIFICADO.search(cuerpo_p):
                continue
            nums = _extraer_resultados_numericos_tex(cuerpo_p)
            if nums:
                hallados.append(
                    {
                        "archivo": archivo,
                        "origen": "cap_simulado",
                        "referencia": f"P{num}",
                        "n_resultados_numericos": len(nums),
                        "resultados": nums[:6],
                    }
                )
    return hallados


def validar_guia_completa(
    materia: str,
    raiz_trabajo: Path | None = None,
    dir_completa: Path | None = None,
    tolerancia: float = 0.011,
) -> dict[str, Any]:
    """Valida los `.tex` de la guía completa (§11) contra ficha/modelo, ítems y verificación."""
    trabajo_dir = (raiz_trabajo or Path("trabajo")) / materia
    ruta_items = trabajo_dir / "03_items.jsonl"
    ruta_modelo = trabajo_dir / "07_modelo.json"
    carpeta_tex = dir_completa or (trabajo_dir / "entregables" / "guia_completa")

    for req in (ruta_items, ruta_modelo):
        if not req.is_file():
            raise FileNotFoundError(f"No existe el archivo requerido: {req}")
    if not carpeta_tex.is_dir():
        raise FileNotFoundError(f"No existe el directorio de guía completa: {carpeta_tex}")

    archivos_tex = sorted(carpeta_tex.glob("*.tex"))
    if not archivos_tex:
        raise FileNotFoundError(f"No se encontraron archivos .tex en {carpeta_tex}")

    ids_validos = {it.id for it in leer_jsonl(ruta_items, Item)}
    modelo = json.loads(ruta_modelo.read_text(encoding="utf-8"))
    p_base: dict[str, float] = {
        str(k): float(v) for k, v in (modelo.get("p_base") or {}).items()
    }
    p_grupos: dict[str, Any] = modelo.get("p_grupos") or {}

    ruta_etiq = trabajo_dir / "05_etiquetas.csv"
    arq_por_id: dict[str, str] = {}
    if ruta_etiq.is_file():
        for et in leer_etiquetas(ruta_etiq):
            if et.pasada == 1 and et.arquetipo not in ("", "-"):
                arq_por_id.setdefault(et.item_id, et.arquetipo)

    errores: list[str] = []
    avisos: list[str] = []
    ids_citados_set: set[str] = set()
    ids_inexistentes_set: set[str] = set()
    discrepancias_enel: list[dict[str, Any]] = []
    ejemplos_invalidos: list[dict[str, Any]] = []
    sin_verificar: list[dict[str, Any]] = []
    n_enelexamen = 0
    n_ejemplos = 0
    n_verificado = 0

    for ruta_tex in archivos_tex:
        crudo = ruta_tex.read_text(encoding="utf-8")
        limpio = _limpiar_tex_para_validacion(
            crudo, es_principal=(ruta_tex.name == "guia.tex" or "\\begin{document}" in crudo)
        )
        normalizado = limpio.replace("\\_", "_")
        for cid in extraer_ids_citados(normalizado):
            ids_citados_set.add(cid)
            if cid not in ids_validos:
                ids_inexistentes_set.add(cid)

        n_verificado += len(_PATRON_VERIFICADO.findall(limpio))

        for p_raw, ids_raw in _extraer_entornos_tex(limpio, "enelexamen", 2):
            n_enelexamen += 1
            ids_enel = extraer_ids_citados(ids_raw.replace("\\_", "_"))
            falt = [cid for cid in ids_enel if cid not in ids_validos]
            for cid in falt:
                ids_inexistentes_set.add(cid)
            if falt:
                errores.append(
                    f"{ruta_tex.name}: `enelexamen` cita IDs inexistentes {falt}."
                )

            es_nd, p_val = _parsear_p_enelexamen(p_raw)
            if es_nd:
                continue
            if not ids_enel:
                errores.append(
                    f"{ruta_tex.name}: `enelexamen` con p={p_raw!r} no cita IDs válidos."
                )
            if p_val is None:
                discrepancias_enel.append(
                    {"archivo": ruta_tex.name, "p_tex": p_raw, "motivo": "formato inválido"}
                )
                errores.append(
                    f"{ruta_tex.name}: `enelexamen` tiene p no numérico ({p_raw!r})."
                )
                continue

            arqs_ids = {
                arq_por_id[cid]
                for cid in ids_enel
                if cid in arq_por_id and arq_por_id[cid] not in ("", "-")
            }
            if arqs_ids:
                refs = [p_base[k] for k in arqs_ids if k in p_base]
                refs.extend(
                    float(g["p_base"])
                    for g in p_grupos.values()
                    if isinstance(g, Mapping) and (set(g.get("arquetipos", [])) & arqs_ids)
                )
            else:
                refs = list(p_base.values()) + [
                    float(g["p_base"])
                    for g in p_grupos.values()
                    if isinstance(g, Mapping) and "p_base" in g
                ]
            if not refs or min(abs(p_val - r) for r in refs) > tolerancia:
                discrepancias_enel.append(
                    {
                        "archivo": ruta_tex.name,
                        "p_tex": round(p_val, 4),
                        "arquetipos": sorted(arqs_ids),
                        "referencias": [round(r, 4) for r in refs],
                    }
                )
                errores.append(
                    f"{ruta_tex.name}: `enelexamen` p={p_val:.3f} no coincide con la ficha "
                    f"(±{tolerancia})."
                )

        for fuente_raw, cuerpo_ej in _extraer_ejemplos_con_cuerpo(limpio):
            n_ejemplos += 1
            fuente_norm = fuente_raw.replace("\\_", "_").strip()
            citas_ej = extraer_ids_citados(fuente_norm)
            falt_ej = [cid for cid in citas_ej if cid not in ids_validos]
            for cid in falt_ej:
                ids_inexistentes_set.add(cid)
            if falt_ej:
                ejemplos_invalidos.append(
                    {"archivo": ruta_tex.name, "fuente": fuente_norm, "ids_inexistentes": falt_ej}
                )
                errores.append(
                    f"{ruta_tex.name}: ejemplo `{fuente_norm}` cita IDs inexistentes {falt_ej}."
                )
            elif _PATRON_EXAMEN_FUENTE.search(fuente_norm) and not citas_ej:
                ejemplos_invalidos.append(
                    {"archivo": ruta_tex.name, "fuente": fuente_norm, "motivo": "sin id citado"}
                )
                errores.append(
                    f"{ruta_tex.name}: ejemplo de examen `{fuente_norm}` no cita ningún ID válido."
                )

            if not _PATRON_VERIFICADO.search(cuerpo_ej):
                m_sol_ej = _PAT_SOLUCION_MARCA.search(cuerpo_ej)
                parte_sol = cuerpo_ej[m_sol_ej.end() :] if m_sol_ej else cuerpo_ej
                nums_ej = _extraer_resultados_numericos_tex(parte_sol)
                if nums_ej:
                    sin_verificar.append(
                        {
                            "archivo": ruta_tex.name,
                            "origen": "ejemplo",
                            "referencia": fuente_norm,
                            "n_resultados_numericos": len(nums_ej),
                            "resultados": nums_ej[:6],
                        }
                    )

        if "simulado" in ruta_tex.stem.lower():
            sin_verificar.extend(_sin_verificar_en_simulado(limpio, ruta_tex.name))

    ruta_10_json = trabajo_dir / "10_verificacion_guia.json"
    if ruta_10_json.is_file():
        verif_10 = json.loads(ruta_10_json.read_text(encoding="utf-8"))
        bloques_ok = int(verif_10.get("automaticos_ok", 0))
    else:
        bloques_ok = 0
        if (trabajo_dir / "10_verificacion_guia.md").is_file() and n_verificado > 0:
            errores.append(
                "Falta `10_verificacion_guia.json`; ejecuta `ap.py verificar "
                f"{materia} --archivo 10_verificacion_guia.md`."
            )

    if n_verificado > bloques_ok:
        errores.append(
            f"Hay {n_verificado} marcas `\\verificado`, pero solo {bloques_ok} bloques "
            "automáticos OK en `10_verificacion_guia.md`."
        )

    salidas_desfasadas, avisos_proc, errores_proc = verificar_procedencia_trabajo(trabajo_dir)
    errores.extend(errores_proc)
    avisos.extend(avisos_proc)

    ids_inexistentes = sorted(ids_inexistentes_set)
    if ids_inexistentes:
        errores.append(
            f"IDs citados inexistentes en 03_items.jsonl ({len(ids_inexistentes)}): "
            + ", ".join(ids_inexistentes)
            + "."
        )

    n_res_sin_ver = sum(int(x["n_resultados_numericos"]) for x in sin_verificar)
    if sin_verificar:
        avisos.append(
            f"Hay {len(sin_verificar)} bloque(s) con {n_res_sin_ver} resultado(s) numérico(s) "
            "sin marca `\\verificado` (ver `sin_verificar`)."
        )

    resultado: dict[str, Any] = {
        "materia": materia,
        "dir_completa": str(carpeta_tex),
        "archivos_tex": [p.name for p in archivos_tex],
        "valida": len(errores) == 0,
        "tolerancia": tolerancia,
        "n_enelexamen": n_enelexamen,
        "n_ejemplos": n_ejemplos,
        "n_verificado": n_verificado,
        "bloques_ok": bloques_ok,
        "n_sin_verificar": len(sin_verificar),
        "n_resultados_sin_verificar": n_res_sin_ver,
        "sin_verificar": sin_verificar,
        "n_ids_citados": len(ids_citados_set),
        "ids_inexistentes": ids_inexistentes,
        "discrepancias_enelexamen": discrepancias_enel,
        "ejemplos_invalidos": ejemplos_invalidos,
        "salidas_desfasadas": salidas_desfasadas,
        "avisos": avisos,
        "errores": errores,
    }
    (trabajo_dir / "09_validacion_guia_completa.json").write_text(
        json.dumps(resultado, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return resultado


__all__ = ["extraer_ids_citados", "validar_guia", "validar_guia_completa"]
