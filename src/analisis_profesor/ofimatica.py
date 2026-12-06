"""Extracción de texto de .pptx, .docx, .ipynb y .xlsx solo con la librería estándar."""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path

EXTENSIONES_OFIMATICA = frozenset({".pptx", ".docx", ".ipynb", ".xlsx"})

_NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
_NS_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_NS_M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
_NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

_TAG_A_P = f"{{{_NS_A}}}p"
_TAG_A_T = f"{{{_NS_A}}}t"
_TAG_A_BR = f"{{{_NS_A}}}br"
_TAG_W_P = f"{{{_NS_W}}}p"
_TAG_W_T = f"{{{_NS_W}}}t"
_TAG_W_TAB = f"{{{_NS_W}}}tab"
_TAG_W_BR = f"{{{_NS_W}}}br"
_TAG_M_T = f"{{{_NS_M}}}t"
_ATTR_R_ID = f"{{{_NS_R}}}id"

_RE_SLIDE = re.compile(r"^ppt/slides/slide(\d+)\.xml$")
_RE_COL = re.compile(r"^([A-Za-z]+)")


@dataclass(frozen=True)
class TextoOfimatica:
    texto: str
    metodo: str
    error: str = ""


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _col_a_indice(ref: str) -> int | None:
    m = _RE_COL.match(ref)
    if not m:
        return None
    idx = 0
    for ch in m.group(1).upper():
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1


def extraer_pptx(ruta: Path) -> str:
    """Extrae texto por diapositiva desde `ppt/slides/slide*.xml`."""
    with zipfile.ZipFile(ruta) as zf:
        slides: list[tuple[int, str]] = []
        for nombre in zf.namelist():
            m = _RE_SLIDE.match(nombre)
            if m:
                slides.append((int(m.group(1)), nombre))
        if not slides:
            raise ValueError("sin diapositivas en ppt/slides/")
        slides.sort(key=lambda par: par[0])

        bloques: list[str] = []
        for num, nombre in slides:
            raiz = ET.fromstring(zf.read(nombre))
            lineas: list[str] = []
            for parrafo in raiz.iter(_TAG_A_P):
                partes: list[str] = []
                for elem in parrafo.iter():
                    if elem.tag in (_TAG_A_T, _TAG_M_T) and elem.text:
                        partes.append(elem.text)
                    elif elem.tag == _TAG_A_BR:
                        partes.append("\n")
                linea = "".join(partes).strip()
                if linea:
                    lineas.append(linea)
            if lineas:
                bloques.append(f"## Diapositiva {num}\n" + "\n".join(lineas))
        return "\n\n".join(bloques)


def extraer_docx(ruta: Path) -> str:
    """Extrae párrafos (incluyendo texto matemático `<m:t>`) de `word/document.xml`."""
    with zipfile.ZipFile(ruta) as zf:
        raiz = ET.fromstring(zf.read("word/document.xml"))
    parrafos: list[str] = []
    for parrafo in raiz.iter(_TAG_W_P):
        partes: list[str] = []
        for elem in parrafo.iter():
            if elem.tag in (_TAG_W_T, _TAG_M_T) and elem.text:
                partes.append(elem.text)
            elif elem.tag == _TAG_W_TAB:
                partes.append("\t")
            elif elem.tag == _TAG_W_BR:
                partes.append("\n")
        linea = "".join(partes).strip()
        if linea:
            parrafos.append(linea)
    return "\n\n".join(parrafos)


def extraer_ipynb(ruta: Path) -> str:
    """Extrae celdas markdown, código y raw de un cuaderno Jupyter (`.ipynb`)."""
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    if not isinstance(datos, dict) or not isinstance(datos.get("cells"), list):
        raise ValueError("estructura .ipynb inválida (falta lista 'cells')")
    meta = datos.get("metadata") if isinstance(datos.get("metadata"), dict) else {}
    ks = meta.get("kernelspec") if isinstance(meta.get("kernelspec"), dict) else {}
    li = meta.get("language_info") if isinstance(meta.get("language_info"), dict) else {}
    lenguaje = str(ks.get("language") or li.get("name") or "python").strip() or "python"

    bloques: list[str] = []
    for celda in datos["cells"]:
        if not isinstance(celda, dict):
            continue
        tipo = celda.get("cell_type", "")
        src = celda.get("source", "")
        contenido = "".join(src) if isinstance(src, list) else str(src)
        contenido = contenido.strip()
        if not contenido:
            continue
        if tipo == "markdown":
            bloques.append(contenido)
        elif tipo == "code":
            bloques.append(f"```{lenguaje}\n{contenido}\n```")
        elif tipo == "raw":
            bloques.append(contenido)
    return "\n\n".join(bloques)


def _leer_shared_strings(zf: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in zf.namelist():
        return []
    raiz = ET.fromstring(zf.read("xl/sharedStrings.xml"))
    cadenas: list[str] = []
    for si in raiz:
        if _local(si.tag) != "si":
            continue
        partes = [el.text for el in si.iter() if _local(el.tag) == "t" and el.text]
        cadenas.append("".join(partes))
    return cadenas


def _leer_mapa_rels(zf: zipfile.ZipFile) -> dict[str, str]:
    rels_path = "xl/_rels/workbook.xml.rels"
    if rels_path not in zf.namelist():
        return {}
    raiz = ET.fromstring(zf.read(rels_path))
    mapa: dict[str, str] = {}
    for rel in raiz:
        if _local(rel.tag) != "Relationship":
            continue
        rid = rel.attrib.get("Id", "")
        target = rel.attrib.get("Target", "").lstrip("/")
        if rid and target:
            if not target.startswith("xl/"):
                target = f"xl/{target}"
            mapa[rid] = target
    return mapa


def _valor_celda_xlsx(celda: ET.Element, shared: list[str]) -> str:
    tipo = celda.attrib.get("t", "")
    if tipo == "inlineStr":
        partes = [el.text for el in celda.iter() if _local(el.tag) == "t" and el.text]
        return "".join(partes).strip()

    val_el = next((el for el in celda if _local(el.tag) == "v"), None)
    form_el = next((el for el in celda if _local(el.tag) == "f"), None)
    val = (val_el.text or "").strip() if val_el is not None else ""

    if tipo == "s" and val:
        idx = int(val)
        return shared[idx].strip() if 0 <= idx < len(shared) else val
    if tipo == "b":
        return "TRUE" if val == "1" else "FALSE"
    if val:
        return val
    if form_el is not None and form_el.text:
        return f"={form_el.text.strip()}"
    return ""


def extraer_xlsx(ruta: Path) -> str:
    """Extrae nombres de hojas y valores de celdas como tabla de texto."""
    with zipfile.ZipFile(ruta) as zf:
        wb = ET.fromstring(zf.read("xl/workbook.xml"))
        rels = _leer_mapa_rels(zf)
        shared = _leer_shared_strings(zf)

        hojas: list[tuple[str, str]] = []
        for idx, elem in enumerate(wb.iter(), start=1):
            if _local(elem.tag) != "sheet":
                continue
            nombre = elem.attrib.get("name", f"Hoja{idx}")
            rid = elem.attrib.get(_ATTR_R_ID, "")
            destino = rels.get(rid) or f"xl/worksheets/sheet{len(hojas) + 1}.xml"
            hojas.append((nombre, destino))

        if not hojas:
            raise ValueError("sin hojas en xl/workbook.xml")

        bloques: list[str] = []
        nombres_zip = set(zf.namelist())
        for nombre, destino in hojas:
            if destino not in nombres_zip:
                continue
            hoja_xml = ET.fromstring(zf.read(destino))
            filas_txt: list[str] = []
            for fila in hoja_xml.iter():
                if _local(fila.tag) != "row":
                    continue
                valores: dict[int, str] = {}
                col_seq = 0
                for celda in fila:
                    if _local(celda.tag) != "c":
                        continue
                    col_idx = _col_a_indice(celda.attrib.get("r", ""))
                    if col_idx is None:
                        col_idx = col_seq
                    col_seq = col_idx + 1
                    txt = _valor_celda_xlsx(celda, shared)
                    if txt != "":
                        valores[col_idx] = txt
                if valores:
                    max_col = max(valores)
                    celdas_ord = [valores.get(c, "") for c in range(max_col + 1)]
                    filas_txt.append(" | ".join(celdas_ord))
            cabecera = f"## Hoja: {nombre}"
            if filas_txt:
                bloques.append(cabecera + "\n" + "\n".join(filas_txt))
            else:
                bloques.append(cabecera)
        return "\n\n".join(bloques)


def extraer_ofimatica(ruta: Path) -> TextoOfimatica:
    """Despacha extracción para `.pptx`, `.docx`, `.ipynb` y `.xlsx` sin lanzar excepciones."""
    ext = ruta.suffix.lower()
    extractores = {
        ".pptx": ("pptx_stdlib", extraer_pptx),
        ".docx": ("docx_stdlib", extraer_docx),
        ".ipynb": ("ipynb_stdlib", extraer_ipynb),
        ".xlsx": ("xlsx_stdlib", extraer_xlsx),
    }
    if ext not in extractores:
        return TextoOfimatica(texto="", metodo="", error=f"extensión no soportada: {ext}")
    metodo, fn = extractores[ext]
    try:
        texto = fn(ruta)
    except (
        zipfile.BadZipFile,
        ET.ParseError,
        json.JSONDecodeError,
        KeyError,
        ValueError,
        OSError,
    ) as exc:
        return TextoOfimatica(texto="", metodo="", error=str(exc) or exc.__class__.__name__)
    return TextoOfimatica(texto=texto, metodo=metodo)
