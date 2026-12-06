"""Extracción de texto de .pptx, .docx, .ipynb y .xlsx solo con la librería estándar."""
from __future__ import annotations

import json
import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

EXTENSIONES_OFIMATICA = frozenset({".pptx", ".docx", ".ipynb", ".xlsx"})

_NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
_NS_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_NS_M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
_NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_NS_MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"

_TAG_A_P = f"{{{_NS_A}}}p"
_TAG_A_T = f"{{{_NS_A}}}t"
_TAG_A_BR = f"{{{_NS_A}}}br"
_TAG_W_P = f"{{{_NS_W}}}p"
_TAG_W_T = f"{{{_NS_W}}}t"
_TAG_W_TAB = f"{{{_NS_W}}}tab"
_TAG_W_BR = f"{{{_NS_W}}}br"
_TAG_M_T = f"{{{_NS_M}}}t"
_TAG_MC_FALLBACK = f"{{{_NS_MC}}}Fallback"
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


def _iterar_parrafos(elem: ET.Element, tag_p: str) -> Iterator[ET.Element]:
    """Recorre párrafos `tag_p` ignorando ramas `<mc:Fallback>`."""
    if elem.tag == _TAG_MC_FALLBACK:
        return
    if elem.tag == tag_p:
        yield elem
    for hijo in elem:
        yield from _iterar_parrafos(hijo, tag_p)


def _texto_parrafo(
    parrafo: ET.Element,
    tag_p: str,
    tags_t: tuple[str, ...],
    tag_br: str,
    tag_tab: str | None = None,
) -> str:
    """Extrae texto directo de un párrafo sin entrar en `<mc:Fallback>` ni párrafos anidados."""
    partes: list[str] = []

    def _rec(nodo: ET.Element) -> None:
        for hijo in nodo:
            if hijo.tag in (_TAG_MC_FALLBACK, tag_p):
                continue
            if hijo.tag in tags_t and hijo.text:
                partes.append(hijo.text)
            elif hijo.tag == tag_br:
                partes.append("\n")
            elif tag_tab is not None and hijo.tag == tag_tab:
                partes.append("\t")
            _rec(hijo)

    _rec(parrafo)
    return "".join(partes).strip()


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
            for parrafo in _iterar_parrafos(raiz, _TAG_A_P):
                linea = _texto_parrafo(parrafo, _TAG_A_P, (_TAG_A_T, _TAG_M_T), _TAG_A_BR)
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
    for parrafo in _iterar_parrafos(raiz, _TAG_W_P):
        linea = _texto_parrafo(parrafo, _TAG_W_P, (_TAG_W_T, _TAG_M_T), _TAG_W_BR, _TAG_W_TAB)
        if linea:
            parrafos.append(linea)
    return "\n\n".join(parrafos)


def extraer_ipynb(ruta: Path) -> str:
    """Extrae celdas markdown, código y raw de un cuaderno Jupyter (`.ipynb`)."""
    datos = json.loads(ruta.read_text(encoding="utf-8-sig"))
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
        src = celda.get("source")
        if src is None:
            contenido = ""
        elif isinstance(src, list):
            if not all(isinstance(parte, str) for parte in src):
                raise ValueError("celda .ipynb con 'source' no textual")
            contenido = "".join(src)
        elif isinstance(src, str):
            contenido = src
        else:
            raise ValueError("celda .ipynb con tipo de 'source' inválido")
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


def _resolver_target_opc(target: str, nombres_zip: set[str]) -> str:
    """Resuelve un atributo `Target` de `xl/_rels/workbook.xml.rels` según OPC."""
    if target.startswith("/"):
        return posixpath.normpath(target.lstrip("/"))
    candidato = posixpath.normpath(posixpath.join("xl", target))
    if candidato in nombres_zip:
        return candidato
    alterno = posixpath.normpath(target)
    if alterno in nombres_zip:
        return alterno
    return candidato


def _leer_mapa_rels(zf: zipfile.ZipFile, nombres_zip: set[str]) -> dict[str, str]:
    rels_path = "xl/_rels/workbook.xml.rels"
    if rels_path not in nombres_zip:
        return {}
    raiz = ET.fromstring(zf.read(rels_path))
    mapa: dict[str, str] = {}
    for rel in raiz:
        if _local(rel.tag) != "Relationship":
            continue
        if rel.attrib.get("TargetMode", "").lower() == "external":
            continue
        rid = rel.attrib.get("Id", "")
        target = rel.attrib.get("Target", "")
        if rid and target:
            mapa[rid] = _resolver_target_opc(target, nombres_zip)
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
        if not (0 <= idx < len(shared)):
            raise ValueError(f"índice sharedStrings fuera de rango: {idx}")
        return shared[idx].strip()
    if tipo == "b" and val:
        return "TRUE" if val.lower() in ("1", "true") else "FALSE"
    if val:
        return val
    if form_el is not None and form_el.text:
        return f"={form_el.text.strip()}"
    return ""


def extraer_xlsx(ruta: Path) -> str:
    """Extrae nombres de hojas y valores de celdas como tabla de texto."""
    with zipfile.ZipFile(ruta) as zf:
        nombres_zip = set(zf.namelist())
        wb = ET.fromstring(zf.read("xl/workbook.xml"))
        rels = _leer_mapa_rels(zf, nombres_zip)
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
        for nombre, destino in hojas:
            if destino not in nombres_zip:
                raise ValueError(f"hoja faltante en zip: {destino}")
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
            if filas_txt:
                bloques.append(f"## Hoja: {nombre}\n" + "\n".join(filas_txt))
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
    except Exception as exc:  # noqa: BLE001 - cualquier corrupción va a pendientes
        return TextoOfimatica(texto="", metodo="", error=str(exc) or exc.__class__.__name__)
    return TextoOfimatica(texto=texto, metodo=metodo)
