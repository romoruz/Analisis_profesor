"""Tests para U.2: extracción de .pptx, .docx, .ipynb y .xlsx solo con librería estándar."""
from __future__ import annotations

import json
import subprocess
import sys
import zipfile
from pathlib import Path

from analisis_profesor.ingesta import ingestar, leer_inventario

RAIZ = Path(__file__).resolve().parents[1]


def _crear_pptx(ruta: Path) -> None:
    slide1 = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
        ' xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        "<p:cSld><p:spTree><p:sp><p:txBody>"
        "<a:p><a:r><a:t>Lecture 1: Supply and Demand</a:t></a:r></a:p>"
        "<a:p><a:r><a:t>Equilibrium: Q_d(p) = Q_s(p)</a:t></a:r></a:p>"
        "</p:txBody></p:sp></p:spTree></p:cSld></p:sld>"
    )
    slide2 = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
        ' xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        "<p:cSld><p:spTree><p:sp><p:txBody>"
        "<a:p><a:r><a:t>Elasticity formula</a:t></a:r></a:p>"
        "<a:p><a:r><a:t>E = (dQ/dp) * (p/Q)</a:t></a:r></a:p>"
        "</p:txBody></p:sp></p:spTree></p:cSld></p:sld>"
    )
    with zipfile.ZipFile(ruta, "w") as zf:
        zf.writestr("ppt/slides/slide2.xml", slide2)
        zf.writestr("ppt/slides/slide1.xml", slide1)


def _crear_docx(ruta: Path) -> None:
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
        ' xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">'
        "<w:body>"
        "<w:p><w:r><w:t>Homework 1: Present Value</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>Compute </w:t></w:r>"
        "<m:oMath><m:r><m:t>a_10 = (1 - v^10) / i</m:t></m:r></m:oMath></w:p>"
        "</w:body></w:document>"
    )
    with zipfile.ZipFile(ruta, "w") as zf:
        zf.writestr("word/document.xml", doc_xml)


def _crear_ipynb(ruta: Path) -> None:
    nb = {
        "nbformat": 4,
        "nbformat_minor": 5,
        "metadata": {"kernelspec": {"language": "python"}},
        "cells": [
            {
                "cell_type": "markdown",
                "metadata": {},
                "source": ["# Lab 2: Monte Carlo\n", "Estimate $\\pi$ using uniform draws."],
            },
            {
                "cell_type": "code",
                "metadata": {},
                "source": ["import random\n", "x = random.random()\n"],
            },
        ],
    }
    ruta.write_text(json.dumps(nb), encoding="utf-8")


def _crear_xlsx(ruta: Path) -> None:
    workbook = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
        ' xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        "<sheets>"
        '<sheet name="TablaVida" sheetId="1" r:id="rId1"/>'
        '<sheet name="Tasas" sheetId="2" r:id="rId2"/>'
        "</sheets></workbook>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/>'
        '<Relationship Id="rId2" Target="worksheets/sheet2.xml"/>'
        "</Relationships>"
    )
    shared = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        "<si><t>x</t></si>"
        "<si><t>l_x</t></si>"
        "<si><t>Tasa efectiva</t></si>"
        "</sst>"
    )
    sheet1 = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        "<sheetData>"
        '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
        '<row r="2"><c r="A2"><v>0</v></c><c r="B2"><v>100000</v></c></row>'
        "</sheetData></worksheet>"
    )
    sheet2 = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        "<sheetData>"
        '<row r="1"><c r="A1" t="s"><v>2</v></c><c r="B1"><f>1.05^10</f><v>1.6289</v></c></row>'
        "</sheetData></worksheet>"
    )
    with zipfile.ZipFile(ruta, "w") as zf:
        zf.writestr("xl/workbook.xml", workbook)
        zf.writestr("xl/_rels/workbook.xml.rels", rels)
        zf.writestr("xl/sharedStrings.xml", shared)
        zf.writestr("xl/worksheets/sheet1.xml", sheet1)
        zf.writestr("xl/worksheets/sheet2.xml", sheet2)


def test_ingesta_office_y_cuadernos_stdlib(tmp_path: Path):
    """Criterio Acepta U.2: extrae pptx, docx, ipynb y xlsx con librería estándar."""
    archivos_dir = tmp_path / "src_files"
    archivos_dir.mkdir()
    _crear_pptx(archivos_dir / "Lecture01_slides.pptx")
    _crear_docx(archivos_dir / "Homework1.docx")
    _crear_ipynb(archivos_dir / "Lab2_notes.ipynb")
    _crear_xlsx(archivos_dir / "Actuarial_notes.xlsx")

    ruta_zip = tmp_path / "curso_office.zip"
    with zipfile.ZipFile(ruta_zip, "w") as zf:
        for p in sorted(archivos_dir.iterdir()):
            zf.write(p, arcname=p.name)

    raiz_trabajo = tmp_path / "trabajo"
    docs = ingestar(ruta_zip, "office", raiz_trabajo=raiz_trabajo)
    base = raiz_trabajo / "office"
    por_id = {d.id: d for d in docs}

    assert por_id["Lecture01_slides"].tipo == "clase"
    assert por_id["Lecture01_slides"].metodo_texto == "pptx_stdlib"
    assert not por_id["Lecture01_slides"].necesita_transcripcion
    txt_pptx = (base / "02_texto" / "Lecture01_slides.md").read_text(encoding="utf-8")
    assert "## Diapositiva 1" in txt_pptx
    assert "Lecture 1: Supply and Demand" in txt_pptx
    assert "Q_d(p) = Q_s(p)" in txt_pptx
    assert txt_pptx.index("Diapositiva 1") < txt_pptx.index("Diapositiva 2")
    assert "E = (dQ/dp) * (p/Q)" in txt_pptx

    assert por_id["Homework1"].tipo == "tarea"
    assert por_id["Homework1"].metodo_texto == "docx_stdlib"
    txt_docx = (base / "02_texto" / "Homework1.md").read_text(encoding="utf-8")
    assert "Homework 1: Present Value" in txt_docx
    assert "a_10 = (1 - v^10) / i" in txt_docx

    assert por_id["Lab2_notes"].tipo == "notas"
    assert por_id["Lab2_notes"].metodo_texto == "ipynb_stdlib"
    txt_nb = (base / "02_texto" / "Lab2_notes.md").read_text(encoding="utf-8")
    assert "Lab 2: Monte Carlo" in txt_nb
    assert "$\\pi$" in txt_nb
    assert "```python" in txt_nb
    assert "random.random()" in txt_nb

    assert por_id["Actuarial_notes"].tipo == "notas"
    assert por_id["Actuarial_notes"].metodo_texto == "xlsx_stdlib"
    txt_xlsx = (base / "02_texto" / "Actuarial_notes.md").read_text(encoding="utf-8")
    assert "## Hoja: TablaVida" in txt_xlsx
    assert "x | l_x" in txt_xlsx
    assert "0 | 100000" in txt_xlsx
    assert "## Hoja: Tasas" in txt_xlsx
    assert "Tasa efectiva | 1.6289" in txt_xlsx


def test_office_ilegible_va_a_pendientes_no_se_descarta(tmp_path: Path):
    """Si un .pptx/.docx/.ipynb/.xlsx no se puede leer, va a pendientes."""
    ruta_zip = tmp_path / "rotos.zip"
    with zipfile.ZipFile(ruta_zip, "w") as zf:
        zf.writestr("Clase1.pptx", b"no-es-un-zip")
        zf.writestr("Tarea1.docx", b"no-es-un-zip")
        zf.writestr("Cuaderno.ipynb", "{json roto")
        zf.writestr("Datos.xlsx", b"no-es-un-zip")

    raiz_trabajo = tmp_path / "trabajo"
    docs = ingestar(ruta_zip, "rotos", raiz_trabajo=raiz_trabajo)
    base = raiz_trabajo / "rotos"

    assert len(docs) == 4
    for d in docs:
        assert d.necesita_transcripcion is True
        assert "formato no soportado" not in d.notas
        assert d.notas != ""
        assert not (base / "02_texto" / f"{d.id}.md").exists()

    pendientes = (base / "pendientes_transcripcion.txt").read_text(encoding="utf-8").splitlines()
    assert sorted(pendientes) == ["Clase1.pptx", "Cuaderno.ipynb", "Datos.xlsx", "Tarea1.docx"]
    assert leer_inventario(base / "01_inventario.csv") == docs


def test_python_aislado_ingesta_office_sin_librerias(tmp_path: Path):
    """Criterio Acepta U.2: python3 -I funciona sin librerías externas."""
    archivos_dir = tmp_path / "src_files"
    archivos_dir.mkdir()
    _crear_pptx(archivos_dir / "Lecture01_slides.pptx")
    _crear_docx(archivos_dir / "Homework1.docx")
    _crear_ipynb(archivos_dir / "Lab2_notes.ipynb")
    _crear_xlsx(archivos_dir / "Actuarial_notes.xlsx")

    ruta_zip = tmp_path / "curso_aislado.zip"
    with zipfile.ZipFile(ruta_zip, "w") as zf:
        for p in sorted(archivos_dir.iterdir()):
            zf.write(p, arcname=p.name)

    proc = subprocess.run(
        [sys.executable, "-I", str(RAIZ / "ap.py"), "ingesta", str(ruta_zip), "--materia", "iso"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    base = tmp_path / "trabajo" / "iso"
    assert (base / "02_texto" / "Lecture01_slides.md").is_file()
    assert (base / "02_texto" / "Homework1.md").is_file()
    assert (base / "02_texto" / "Lab2_notes.md").is_file()
    assert (base / "02_texto" / "Actuarial_notes.md").is_file()


def test_ofimatica_casos_borde_ooxml_y_ipynb(tmp_path: Path):
    """Cubre casos borde: slide10 orden numérico, AlternateContent, xlsx rels/inline/bool, BOM."""
    from analisis_profesor.ofimatica import (
        extraer_docx,
        extraer_ipynb,
        extraer_ofimatica,
        extraer_pptx,
        extraer_xlsx,
    )

    # 1. PPTX: slide2 antes que slide10 (orden numérico, no lexicográfico) + mc:Fallback ignorado
    pptx = tmp_path / "orden.pptx"
    s2 = (
        '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
        ' xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
        ' xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006">'
        "<p:cSld><p:spTree><p:sp><p:txBody>"
        "<mc:AlternateContent>"
        "<mc:Choice><a:p><a:r><a:t>Slide Dos</a:t></a:r></a:p></mc:Choice>"
        "<mc:Fallback><a:p><a:r><a:t>Slide Dos</a:t></a:r></a:p></mc:Fallback>"
        "</mc:AlternateContent>"
        "</p:txBody></p:sp></p:spTree></p:cSld></p:sld>"
    )
    s10 = (
        '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
        ' xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        "<p:cSld><p:spTree><p:sp><p:txBody>"
        "<a:p><a:r><a:t>Slide Diez</a:t></a:r></a:p>"
        "</p:txBody></p:sp></p:spTree></p:cSld></p:sld>"
    )
    with zipfile.ZipFile(pptx, "w") as zf:
        zf.writestr("ppt/slides/slide10.xml", s10)
        zf.writestr("ppt/slides/slide2.xml", s2)
    txt_pptx = extraer_pptx(pptx)
    assert txt_pptx.index("Diapositiva 2") < txt_pptx.index("Diapositiva 10")
    assert txt_pptx.count("Slide Dos") == 1

    # 2. DOCX: mc:AlternateContent + cuadro de texto anidado sin duplicación 4x
    docx = tmp_path / "cuadro.docx"
    doc_xml = (
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
        ' xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006">'
        "<w:body><w:p><w:r><w:t>Antes</w:t></w:r>"
        "<mc:AlternateContent>"
        "<mc:Choice><w:txbxContent><w:p><w:r><w:t>Teorema 1</w:t></w:r></w:p>"
        "</w:txbxContent></mc:Choice>"
        "<mc:Fallback><w:txbxContent><w:p><w:r><w:t>Teorema 1</w:t></w:r></w:p>"
        "</w:txbxContent></mc:Fallback>"
        "</mc:AlternateContent></w:p></w:body></w:document>"
    )
    with zipfile.ZipFile(docx, "w") as zf:
        zf.writestr("word/document.xml", doc_xml)
    txt_docx = extraer_docx(docx)
    assert txt_docx.count("Teorema 1") == 1
    assert "Antes" in txt_docx

    # 3. XLSX: rels relativos (../xl/...), sin sharedStrings, inlineStr, bool vacío/fórmula, huecos
    xlsx = tmp_path / "borde.xlsx"
    wb = (
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
        ' xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="Datos" sheetId="1" r:id="rId1"/></sheets></workbook>'
    )
    rels = (
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Target="../xl/worksheets/sheet1.xml"/>'
        "</Relationships>"
    )
    sheet = (
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
        '<row r="1">'
        '<c r="A1" t="inlineStr"><is><t>a</t></is></c>'
        '<c r="C1" t="inlineStr"><is><t>c</t></is></c>'
        "</row>"
        '<row r="2">'
        '<c r="A2" t="b"><f>A1&gt;0</f></c>'
        '<c r="B2" t="b"/>'
        '<c r="C2" t="b"><v>1</v></c>'
        "</row>"
        "</sheetData></worksheet>"
    )
    with zipfile.ZipFile(xlsx, "w") as zf:
        zf.writestr("xl/workbook.xml", wb)
        zf.writestr("xl/_rels/workbook.xml.rels", rels)
        zf.writestr("xl/worksheets/sheet1.xml", sheet)
    txt_xlsx = extraer_xlsx(xlsx)
    assert "a |  | c" in txt_xlsx
    assert "=A1>0 |  | TRUE" in txt_xlsx

    # 4. XLSX con hoja faltante o índice sharedStrings fuera de rango -> error capturado
    xlsx_bad = tmp_path / "bad_ref.xlsx"
    sheet_bad = (
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
        '<row r="1"><c r="A1" t="s"><v>0</v></c></row></sheetData></worksheet>'
    )
    with zipfile.ZipFile(xlsx_bad, "w") as zf:
        zf.writestr("xl/workbook.xml", wb)
        zf.writestr("xl/_rels/workbook.xml.rels", rels)
        zf.writestr("xl/worksheets/sheet1.xml", sheet_bad)
    assert extraer_ofimatica(xlsx_bad).error != ""

    # 5. IPYNB: UTF-8 BOM, source como str, source=None omitido, source=[123] -> error capturado
    nb_bom = tmp_path / "bom.ipynb"
    nb_data = {
        "cells": [
            {"cell_type": "markdown", "source": "Solo string"},
            {"cell_type": "markdown", "source": None},
        ]
    }
    nb_bom.write_bytes(b"\xef\xbb\xbf" + json.dumps(nb_data).encode("utf-8"))
    txt_nb = extraer_ipynb(nb_bom)
    assert txt_nb == "Solo string"
    assert "None" not in txt_nb

    nb_bad = tmp_path / "bad_src.ipynb"
    nb_bad.write_text(json.dumps({"cells": [{"cell_type": "code", "source": [123]}]}), "utf-8")
    assert extraer_ofimatica(nb_bad).error != ""


def test_office_vacio_y_examen_van_a_pendientes(tmp_path: Path):
    """Archivos válidos sin texto (.xlsx vacío) y exámenes .docx van a pendientes."""
    xlsx_vacio = tmp_path / "vacio.xlsx"
    wb = (
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
        ' xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="Vacia" sheetId="1" r:id="rId1"/></sheets></workbook>'
    )
    sheet_v = '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData/></worksheet>'
    with zipfile.ZipFile(xlsx_vacio, "w") as zf:
        zf.writestr("xl/workbook.xml", wb)
        zf.writestr("xl/worksheets/sheet1.xml", sheet_v)

    examen_docx = tmp_path / "Midterm1_2024.docx"
    _crear_docx(examen_docx)

    ruta_zip = tmp_path / "mix.zip"
    with zipfile.ZipFile(ruta_zip, "w") as zf:
        zf.write(xlsx_vacio, arcname="Notas_vacias.xlsx")
        zf.write(examen_docx, arcname="Midterm1_2024.docx")

    raiz_trabajo = tmp_path / "trabajo"
    docs = ingestar(ruta_zip, "mix", raiz_trabajo=raiz_trabajo)
    por_id = {d.id: d for d in docs}
    base = raiz_trabajo / "mix"

    assert por_id["Notas_vacias"].necesita_transcripcion is True
    assert "sin texto extraíble" in por_id["Notas_vacias"].notas
    assert not (base / "02_texto" / "Notas_vacias.md").exists()

    assert por_id["Midterm1_2024"].tipo == "examen"
    assert por_id["Midterm1_2024"].necesita_transcripcion is True
    assert (base / "02_texto" / "Midterm1_2024.md").is_file()

