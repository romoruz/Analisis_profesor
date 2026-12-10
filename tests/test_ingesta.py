import hashlib
import zipfile
from pathlib import Path

import pytest

from analisis_profesor.cli import diagnostico, main


def test_respaldos_pdf_orden(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import analisis_profesor.pdf as pdf_mod

    ruta = tmp_path / "doc.pdf"
    ruta.write_bytes(b"%PDF-1.4\n")

    monkeypatch.setattr(pdf_mod, "_con_fitz", lambda _r: ["página 1"])
    monkeypatch.setattr(pdf_mod, "_con_pypdf", lambda _r: ["página pypdf"])
    monkeypatch.setattr(pdf_mod, "_con_pdfplumber", lambda _r: ["página plumber"])
    monkeypatch.setattr(pdf_mod, "_con_pdftotext", lambda _r: ["página poppler"])

    r1 = pdf_mod.extraer_pdf(ruta)
    assert r1.metodo == "pymupdf" and r1.paginas == ["página 1"]

    monkeypatch.setattr(pdf_mod, "_con_fitz", lambda _r: None)
    assert pdf_mod.extraer_pdf(ruta).metodo == "pypdf"

    monkeypatch.setattr(pdf_mod, "_con_pypdf", lambda _r: None)
    assert pdf_mod.extraer_pdf(ruta).metodo == "pdfplumber"

    monkeypatch.setattr(pdf_mod, "_con_pdfplumber", lambda _r: None)
    assert pdf_mod.extraer_pdf(ruta).metodo == "pdftotext"

    monkeypatch.setattr(pdf_mod, "_con_pdftotext", lambda _r: None)
    r5 = pdf_mod.extraer_pdf(ruta)
    assert r5.metodo == "" and r5.paginas == []


def test_extraccion_pdf_real_pymupdf(tmp_path: Path):
    pymupdf = pytest.importorskip("pymupdf")
    from analisis_profesor.pdf import extraer_pdf

    ruta = tmp_path / "prueba.pdf"
    doc = pymupdf.open()
    for idx in (1, 2):
        pagina = doc.new_page()
        lineas = [
            f"Página {idx} línea {k}: contenido de prueba suficientemente largo."
            for k in range(8)
        ]
        pagina.insert_text((72, 72), "\n".join(lineas))
    doc.save(ruta)
    doc.close()

    res = extraer_pdf(ruta)
    assert res.metodo == "pymupdf"
    assert len(res.paginas) == 2
    assert res.chars_por_pagina >= 200


def test_ingesta_zip_sintetico_reglas_y_pendientes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    import analisis_profesor.ingesta as ing_mod
    from analisis_profesor.pdf import TextoPDF

    ruta_zip = tmp_path / "curso.zip"
    with zipfile.ZipFile(ruta_zip, "w") as zf:
        zf.writestr("examenes/Parcial_1_2026-04-10.pdf", b"%PDF-ex")
        zf.writestr("examenes/P2_2026-05-20.jpg", b"\xff\xd8\xff\xe0img")
        zf.writestr("tareas/Tarea_1.pdf", b"%PDF-t1")
        zf.writestr("clases/Escaneo_Clase1.pdf", b"%PDF-scan")
        zf.writestr("suelto.pdf", b"%PDF-suelto")
        zf.writestr("__MACOSX/._Tarea_1.pdf", b"basura")
        zf.writestr(".DS_Store", b"basura")

    falsos = {
        "Parcial_1_2026-04-10.pdf": TextoPDF(["Pregunta 1 de examen. " * 15], "pymupdf"),
        "Tarea_1.pdf": TextoPDF(["Ejercicio 1 de la tarea uno. " * 12], "pymupdf"),
        "Escaneo_Clase1.pdf": TextoPDF(["Escaneo corto"], "pymupdf"),
        "suelto.pdf": TextoPDF(
            ["Temario del curso y bibliografía, 15 de agosto de 2026. " * 6], "pymupdf"
        ),
    }
    monkeypatch.setattr(ing_mod, "extraer_pdf", lambda r: falsos[r.name])

    raiz_trabajo = tmp_path / "trabajo"
    docs = ing_mod.ingestar(ruta_zip, "sintetico", raiz_trabajo=raiz_trabajo)
    base = raiz_trabajo / "sintetico"

    assert len(docs) == 5
    por_id = {d.id: d for d in docs}
    assert set(por_id) == {
        "Parcial_1_2026-04-10",
        "P2_2026-05-20",
        "Tarea_1",
        "Escaneo_Clase1",
        "suelto",
    }

    for d in docs:
        crudo = base / "00_crudo" / d.archivo
        assert crudo.is_file()
        assert d.sha256 == hashlib.sha256(crudo.read_bytes()).hexdigest()

    assert ing_mod.leer_inventario(base / "01_inventario.csv") == docs

    ex1 = por_id["Parcial_1_2026-04-10"]
    assert (ex1.tipo, ex1.fecha, ex1.parcial, ex1.necesita_transcripcion) == (
        "examen",
        "2026-04-10",
        "P1",
        True,
    )
    ex2 = por_id["P2_2026-05-20"]
    assert (ex2.tipo, ex2.fecha, ex2.parcial, ex2.necesita_transcripcion) == (
        "examen",
        "2026-05-20",
        "P2",
        True,
    )
    t1 = por_id["Tarea_1"]
    assert t1.tipo == "tarea" and not t1.necesita_transcripcion
    assert (base / "02_texto" / "Tarea_1.md").is_file()

    c1 = por_id["Escaneo_Clase1"]
    assert c1.tipo == "clase" and c1.necesita_transcripcion
    assert not (base / "02_texto" / "Escaneo_Clase1.md").exists()

    suelto = por_id["suelto"]
    assert (suelto.tipo, suelto.fecha, suelto.necesita_transcripcion) == (
        "temario",
        "2026-08-15",
        False,
    )
    assert (base / "02_texto" / "suelto.md").is_file()

    pendientes = (base / "pendientes_transcripcion.txt").read_text(encoding="utf-8").splitlines()
    assert pendientes == [
        "clases/Escaneo_Clase1.pdf",
        "examenes/P2_2026-05-20.jpg",
        "examenes/Parcial_1_2026-04-10.pdf",
    ]


def test_ingesta_rechaza_zip_slip(tmp_path: Path):
    from analisis_profesor.ingesta import ingestar

    ruta_zip = tmp_path / "malo.zip"
    with zipfile.ZipFile(ruta_zip, "w") as zf:
        zf.writestr("../escape.txt", "contenido malicioso")

    with pytest.raises(ValueError):
        ingestar(ruta_zip, "malo", raiz_trabajo=tmp_path / "trabajo")


def test_adivinar_tipo_bloque_y_taller_como_tarea():
    from analisis_profesor.ingesta import adivinar_tipo

    assert adivinar_tipo("Bloque_3.pdf", "material", "Ejercicios del bloque 3") == "tarea"
    assert adivinar_tipo("Taller_2_termodinamica.pdf", "curso", "Taller 2") == "tarea"


def test_ingesta_zip_ingles_acepta_u1(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Criterio Acepta U.1: zip con nombres en inglés da examen, pauta y clase."""
    import analisis_profesor.ingesta as ing_mod
    from analisis_profesor.pdf import TextoPDF

    ruta_zip = tmp_path / "english_course.zip"
    with zipfile.ZipFile(ruta_zip, "w") as zf:
        zf.writestr("Midterm1_2024.pdf", b"%PDF-m1")
        zf.writestr("PS3_solutions.pdf", b"%PDF-ps3sol")
        zf.writestr("Lecture07_slides.pdf", b"%PDF-lec7")

    monkeypatch.setattr(
        ing_mod,
        "extraer_pdf",
        lambda _r: TextoPDF(["Neutral English course content. " * 15], "pymupdf"),
    )

    docs = ing_mod.ingestar(ruta_zip, "eng_u1", raiz_trabajo=tmp_path / "trabajo")
    por_nombre = {Path(d.archivo).name: d for d in docs}

    assert por_nombre["Midterm1_2024.pdf"].tipo == "examen"
    assert por_nombre["Midterm1_2024.pdf"].parcial == "P1"
    assert por_nombre["PS3_solutions.pdf"].tipo == "pauta"
    assert por_nombre["Lecture07_slides.pdf"].tipo == "clase"


@pytest.mark.parametrize(
    ("nombre", "esperado"),
    [
        ("Midterm_2.pdf", "examen"),
        ("Final_2024.pdf", "examen"),
        ("Exam1.pdf", "examen"),
        ("Quiz_3.pdf", "examen"),
        ("Test2.pdf", "examen"),
        ("Homework_4.pdf", "tarea"),
        ("HW2.pdf", "tarea"),
        ("Assignment_1.pdf", "tarea"),
        ("Problem_Set_3.pdf", "tarea"),
        ("ProblemSet2.pdf", "tarea"),
        ("pset5.pdf", "tarea"),
        ("PS4.pdf", "tarea"),
        ("Worksheet_1.pdf", "tarea"),
        ("Lecture_01.pdf", "clase"),
        ("Slides_week3.pdf", "clase"),
        ("Recitation_2.pdf", "clase"),
        ("Course_notes.pdf", "notas"),
        ("Week2_Notes.pdf", "notas"),
        ("HW1_solutions.pdf", "pauta"),
        ("Exam1_answer_key.pdf", "pauta"),
        ("Exam_answer_keys.pdf", "pauta"),
        ("Syllabus_Fall2024.pdf", "temario"),
        # Casos de no-regresión (falsos positivos y prefijos/ceros iniciales)
        ("Lecture05_hypothesis_test.pdf", "clase"),
        ("Homework3_wald_test.pdf", "tarea"),
        ("PS2_ratio_test.pdf", "tarea"),
        ("Notes_convergence_tests.pdf", "notas"),
        ("Clase_5_test_de_hipotesis.pdf", "clase"),
        ("test_statistic_table.pdf", "otro"),
        ("hw_policy.pdf", "otro"),
        ("PS01.pdf", "tarea"),
        ("PS_1.pdf", "tarea"),
        ("PS-3.pdf", "tarea"),
        ("MIT18_06_ps3.pdf", "tarea"),
    ],
)
def test_adivinar_tipo_palabras_ingles(nombre: str, esperado: str):
    from analisis_profesor.ingesta import adivinar_tipo

    assert adivinar_tipo(nombre) == esperado


def test_adivinar_parcial_y_texto_pauta_ingles():
    from analisis_profesor.ingesta import adivinar_parcial, adivinar_tipo

    assert adivinar_parcial("Midterm01_2024.pdf") == "P1"
    assert adivinar_tipo("doc.pdf", texto="Midterm 1 Solutions\nProblem 1...") == "pauta"
    assert adivinar_tipo("doc.pdf", texto="Problem Set 3 Solutions\n...") == "pauta"


def test_cli_ingesta_subcomando(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    ruta_zip = tmp_path / "mini.zip"
    with zipfile.ZipFile(ruta_zip, "w") as zf:
        zf.writestr("notas/apuntes.txt", "Resumen de ecuaciones lineales.\n")

    monkeypatch.chdir(tmp_path)
    assert main(["ingesta", str(ruta_zip), "--materia", "cli_test"]) == 0
    assert (tmp_path / "trabajo" / "cli_test" / "01_inventario.csv").is_file()
    assert (tmp_path / "trabajo" / "cli_test" / "02_texto" / "apuntes.md").is_file()


@pytest.mark.parametrize("raiz_zip", ["estudio_parciales", "Parciales"])
def test_clasificacion_prioridad_ignora_carpetas_superiores(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, raiz_zip: str
):
    import analisis_profesor.ingesta as ing_mod
    from analisis_profesor.pdf import TextoPDF

    ruta_zip = tmp_path / f"{raiz_zip}.zip"
    with zipfile.ZipFile(ruta_zip, "w") as zf:
        zf.writestr(f"{raiz_zip}/tareas/Tarea_1.pdf", b"%PDF-t1")
        zf.writestr(f"{raiz_zip}/clases/Clase7.pdf", b"%PDF-c7")
        zf.writestr(f"{raiz_zip}/tareas/documento.pdf", b"%PDF-doc")
        zf.writestr(f"{raiz_zip}/examenes/Pauta_Prueba1.pdf", b"%PDF-p1")

    monkeypatch.setattr(
        ing_mod,
        "extraer_pdf",
        lambda _r: TextoPDF(["Contenido neutro del documento. " * 12], "pymupdf"),
    )

    docs = ing_mod.ingestar(ruta_zip, f"raiz_{raiz_zip}", raiz_trabajo=tmp_path / "trabajo")
    por_nombre = {Path(d.archivo).name: d for d in docs}

    assert por_nombre["Tarea_1.pdf"].tipo == "tarea"
    assert por_nombre["Clase7.pdf"].tipo == "clase"
    assert por_nombre["documento.pdf"].tipo == "tarea"
    assert por_nombre["Pauta_Prueba1.pdf"].tipo == "pauta"


def test_extensiones_no_material_formato_no_soportado(tmp_path: Path):
    from analisis_profesor.ingesta import ingestar

    ruta_zip = tmp_path / "mixto.zip"
    with zipfile.ZipFile(ruta_zip, "w") as zf:
        zf.writestr("src/04_modelo_parcial3.py", "print(1)\n")
        zf.writestr("salidas/modelo.json", "{}\n")
        zf.writestr("rasgos.csv", "a,b\n1,2\n")
        zf.writestr("simulacros.tex", "\\documentclass{article}\n")
        zf.writestr("correr.sh", "#!/bin/sh\n")
        zf.writestr("guia.docx", b"PK\x03\x04docx")
        zf.writestr("clase1.pptx", b"PK\x03\x04pptx")
        zf.writestr("examenes/P1_2026-03-04.jpg", b"\xff\xd8\xff\xe0img")

    raiz_trabajo = tmp_path / "trabajo"
    docs = ingestar(ruta_zip, "mixto", raiz_trabajo=raiz_trabajo)
    base = raiz_trabajo / "mixto"
    por_archivo = {d.archivo: d for d in docs}

    no_material = (
        "src/04_modelo_parcial3.py",
        "salidas/modelo.json",
        "rasgos.csv",
        "simulacros.tex",
        "correr.sh",
    )
    for arch in no_material:
        d = por_archivo[arch]
        assert d.tipo == "otro"
        assert d.necesita_transcripcion is False
        assert "formato no soportado" in d.notas
        assert not (base / "02_texto" / f"{d.id}.md").exists()

    # .docx y .pptx ahora son soportados; si están corruptos van a pendientes (U.2)
    for arch in ("guia.docx", "clase1.pptx"):
        d = por_archivo[arch]
        assert d.necesita_transcripcion is True
        assert "formato no soportado" not in d.notas
        assert not (base / "02_texto" / f"{d.id}.md").exists()

    pendientes = (base / "pendientes_transcripcion.txt").read_text(encoding="utf-8").splitlines()
    assert pendientes == ["clase1.pptx", "examenes/P1_2026-03-04.jpg", "guia.docx"]


@pytest.mark.real
def test_ingesta_sd2_real(ruta_zip_sd2: Path, tmp_path: Path):
    from analisis_profesor.ingesta import EXTENSIONES_IMAGEN, ingestar

    raiz_trabajo = tmp_path / "trabajo"
    docs = ingestar(ruta_zip_sd2, "sd2", raiz_trabajo=raiz_trabajo)
    base = raiz_trabajo / "sd2"
    por_archivo = {d.archivo: d for d in docs}

    sd2_datos = [d for d in docs if "sistemas_dinamicos_ii/datos/" in d.archivo]
    assert len(sd2_datos) == 9
    assert sum(1 for d in sd2_datos if d.tipo == "examen") == 4
    assert sum(1 for d in sd2_datos if d.tipo == "tarea") == 5

    clases_lp = [
        d
        for d in docs
        if Path(d.archivo).name.startswith("Clase") and d.archivo.endswith("_LP.pdf")
    ]
    assert len(clases_lp) == 10
    assert all(d.tipo == "clase" for d in clases_lp)

    pautas = [
        d
        for d in docs
        if Path(d.archivo).name.startswith("Pauta_Prueba") and d.archivo.endswith(".pdf")
    ]
    assert len(pautas) == 2
    assert all(d.tipo == "pauta" for d in pautas)

    for d in docs:
        if Path(d.archivo).suffix.lower() in {".py", ".json", ".csv", ".tex", ".sh"}:
            assert d.tipo == "otro"
            assert not d.necesita_transcripcion
            assert "formato no soportado" in d.notas

    if diagnostico()["lector_pdf"] is not None:
        pendientes = (
            (base / "pendientes_transcripcion.txt").read_text(encoding="utf-8").splitlines()
        )
        for foto in (
            "estudio_parciales/cursos/sistemas_dinamicos_ii/datos/examenes/P1_2026-03-04.jpg",
            "estudio_parciales/cursos/sistemas_dinamicos_ii/datos/examenes/P2_2020-04-29.jpg",
            "estudio_parciales/cursos/sistemas_dinamicos_ii/datos/examenes/P2_2026-05-04.jpg",
            "estudio_parciales/cursos/sistemas_dinamicos_ii/datos/examenes/P2_2026-10-19.jpg",
        ):
            assert foto in pendientes
        for arch in pendientes:
            assert (
                Path(arch).suffix.lower() in EXTENSIONES_IMAGEN
                or por_archivo[arch].tipo == "examen"
            )


# --- U.10.1: ingesta en inglés (nombres de la bitácora de generalidad, §4.1) ---

_PAUTAS_BITACORA = [
    "MIT14_01SCF11_exam01_sol.pdf",
    "exam02_soln.pdf",
    "final_soln.pdf",
    "2006_final_sol.pdf",
    "2006_quiz1_sol.pdf",
    "2006_quiz2_sol.pdf",
    "final_f05sol.pdf",
    "final_sol.pdf",
    "quiz3_pract_sol.pdf",
    "MIT18_06S10_Final_Answers.pdf",
    "exam1_s10_sol.pdf",
    "exam2_s10_soln.pdf",
    "exam3_s10_soln.pdf",
]


@pytest.mark.parametrize("nombre", [*_PAUTAS_BITACORA, "exam1sol.pdf"])
def test_u10_1_soluciones_en_ingles_son_pauta(nombre: str):
    from analisis_profesor.ingesta import adivinar_tipo

    assert adivinar_tipo(nombre) == "pauta"


@pytest.mark.parametrize(
    ("nombre", "tipo", "parcial"),
    [
        ("2006_quiz1.pdf", "examen", "P1"),
        ("exam2_s10.pdf", "examen", "P2"),
        ("exam3_s10.pdf", "examen", "P3"),
        ("final_f05.pdf", "examen", "final"),
        ("exam1sol.pdf", "pauta", "P1"),
        ("2006_quiz2_sol.pdf", "pauta", "P2"),
        ("MIT18_06S10_Final_Answers.pdf", "pauta", "final"),
    ],
)
def test_u10_1_quiz_y_exam_numerados_son_parciales(nombre: str, tipo: str, parcial: str):
    from analisis_profesor.ingesta import adivinar_parcial, adivinar_tipo

    assert adivinar_tipo(nombre) == tipo
    assert adivinar_parcial(nombre) == parcial


def test_u10_1_hoja_de_ecuaciones_no_es_examen():
    from analisis_profesor.ingesta import adivinar_tipo

    assert adivinar_tipo("e3equations.pdf") != "examen"
    # Aunque el texto diga "Final Exam", una hoja de ecuaciones no es un examen.
    assert adivinar_tipo("e3equations.pdf", texto="Final Exam Equation Sheet") == "notas"
    assert adivinar_tipo("doc.pdf", texto="Final Exam\nEquation sheet\n...") == "notas"
    # Un examen sobre ecuaciones sigue siendo examen.
    assert adivinar_tipo("exam1_linear_equations.pdf") == "examen"


def test_u10_1_sin_parcial_inventado_por_tokens_internos():
    from analisis_profesor.ingesta import adivinar_parcial, adivinar_tipo

    nombre = "MIT18_06S10_symmbases.pdf"
    assert adivinar_parcial(nombre) == ""
    texto = "Symmetric bases. Let P9 be the projection onto the span."
    tipo = adivinar_tipo(nombre, texto=texto)
    assert adivinar_parcial(nombre, texto=texto, tipo=tipo) == ""
    # En un examen, una P suelta en el texto sigue contando.
    assert adivinar_parcial("doc.pdf", texto="P2 2026", tipo="examen") == "P2"


# --- U.10.2: fechas en inglés ---


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        # Las 5 fechas de la bitácora (§4.2)
        ("October 10th, 2007", "2007-10-10"),
        ("March 1, 2010", "2010-03-01"),
        ("April 7, 2010", "2010-04-07"),
        ("May 18, 2010", "2010-05-18"),
        ("Monday, December 15, 2008", "2008-12-15"),
        # Variantes
        ("Dec. 15, 2008", "2008-12-15"),
        ("Sept 5, 2009", "2009-09-05"),
        ("15 December 2008", "2008-12-15"),
        ("1st of March, 2010", "2010-03-01"),
        ("Exam date: DECEMBER 15 2008", "2008-12-15"),
    ],
)
def test_u10_2_fechas_en_ingles(texto: str, esperado: str):
    from analisis_profesor.ingesta import adivinar_fecha

    assert adivinar_fecha("doc.pdf", texto=texto) == esperado


def test_u10_2_fechas_en_ingles_no_inventan():
    from analisis_profesor.ingesta import adivinar_fecha

    assert adivinar_fecha("doc.pdf", texto="may 2010 is a month") == ""
    assert adivinar_fecha("doc.pdf", texto="February 30, 2010") == ""
    assert adivinar_fecha("doc.pdf", texto="Problem 3 of 20 in 2010") == ""


def test_u10_2_fechas_en_espanol_no_cambian():
    from analisis_profesor.ingesta import adivinar_fecha

    assert adivinar_fecha("doc.pdf", texto="Examen del 19 de octubre de 2026") == "2026-10-19"
    assert adivinar_fecha("doc.pdf", texto="1 de marzo del 2010") == "2010-03-01"
    assert adivinar_fecha("P1_2026-03-04.jpg") == "2026-03-04"
    assert adivinar_fecha("doc.pdf", texto="05/03/2010") == "2010-03-05"


# --- U.10.3: criterio único de transcripción, imágenes por página y matrices partidas ---

_TEXTO_LARGO = "Let A be a matrix and find its eigenvalues. " * 8  # > 200 caracteres


def test_u10_3_criterio_una_pagina_con_imagen_y_poco_texto_va_a_pendientes():
    from analisis_profesor.pdf import criterio_transcripcion

    d = criterio_transcripcion([_TEXTO_LARGO, "x = 1", _TEXTO_LARGO], imagenes=(0, 1, 0))
    assert d.necesita and d.paginas_imagen_poco_texto == (2,)
    assert "página" in d.motivo and "imagen" in d.motivo and "2" in d.motivo
    # Sin imágenes en esa página, o con texto suficiente, el motivo no aparece.
    assert not criterio_transcripcion([_TEXTO_LARGO] * 3, imagenes=(1, 1, 0)).necesita
    d2 = criterio_transcripcion([_TEXTO_LARGO, "x = 1", _TEXTO_LARGO], imagenes=(0, 0, 0))
    assert not d2.paginas_imagen_poco_texto


def test_u10_3_criterio_texto_insuficiente_y_sin_paginas():
    from analisis_profesor.pdf import criterio_transcripcion

    assert criterio_transcripcion([]).necesita
    d = criterio_transcripcion(["corto"] * 3)
    assert d.necesita and d.texto_insuficiente


def test_u10_3_matriz_partida_en_columnas():
    from analisis_profesor.pdf import criterio_transcripcion

    rota = _TEXTO_LARGO + "\nA =\n" + "\n".join(["1", "0", "-2", "3", "4", "5", "6"]) + "\n"
    d = criterio_transcripcion([rota])
    assert d.necesita and d.paginas_matriz_partida == (1,) and "matriz" in d.motivo
    # Una lista corta de números no es una matriz partida.
    assert not criterio_transcripcion([_TEXTO_LARGO + "\n1\n2\n3\n"]).necesita


def test_u10_3_mismo_texto_en_todos_los_lectores_mismo_resultado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """El mismo contenido con el relleno propio de cada lector da el mismo veredicto."""
    import analisis_profesor.pdf as pdf_mod

    ruta = tmp_path / "doc.pdf"
    ruta.write_bytes(b"%PDF-1.4\n")
    base = ["Compute the determinant of A and explain every step carefully. " * 3, "Figure only"]
    # pdftotext -layout rellena con columnas de espacios y saltos extra; fitz no.
    con_layout = [f"   {p.replace(' ', '      ')}\n\n   " for p in base]
    lectores = {
        "_con_fitz": base,
        "_con_pypdf": [p + "\n" for p in base],
        "_con_pdfplumber": [p.strip() for p in base],
        "_con_pdftotext": con_layout,
    }
    monkeypatch.setattr(pdf_mod, "contar_imagenes", lambda _r, n: (0, 1)[:n])
    resultados = []
    for nombre in lectores:
        for otro in lectores:
            monkeypatch.setattr(pdf_mod, otro, lambda _r: None)
        monkeypatch.setattr(pdf_mod, nombre, lambda _r, n=nombre: lectores[n])
        res = pdf_mod.extraer_pdf(ruta)
        d = res.decision()
        resultados.append((d.necesita, d.motivo, d.paginas_imagen_poco_texto))
    assert len(set(resultados)) == 1, resultados
    assert resultados[0][0] and resultados[0][2] == (2,)
    assert "menos de 200" in resultados[0][1]


def test_u10_3_pdf_real_imagen_con_poco_texto_pendiente(tmp_path: Path):
    pymupdf = pytest.importorskip("pymupdf")
    from analisis_profesor.ingesta import ingestar

    ruta_pdf = tmp_path / "tarea_img.pdf"
    doc = pymupdf.open()
    p1 = doc.new_page()
    relleno = "\n".join(f"Línea {k}: texto de relleno largo para la página." for k in range(10))
    p1.insert_text((72, 72), relleno)
    p2 = doc.new_page()
    p2.insert_text((72, 72), "F = ")
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 20), False)
    pix.set_rect(pix.irect, (10, 20, 30))
    p2.insert_image(pymupdf.Rect(100, 60, 200, 110), pixmap=pix)
    doc.save(ruta_pdf)
    doc.close()

    ruta_zip = tmp_path / "c.zip"
    with zipfile.ZipFile(ruta_zip, "w") as zf:
        zf.write(ruta_pdf, "tarea_img.pdf")
    docs = ingestar(ruta_zip, "imgs", raiz_trabajo=tmp_path / "trabajo")
    # Página 1: ~500 caracteres sin imagen; página 2: imagen y 3 caracteres de texto.
    d = docs[0]
    assert d.necesita_transcripcion and "imagen" in d.notas
    pend = (tmp_path / "trabajo" / "imgs" / "pendientes_transcripcion.txt").read_text()
    assert pend.startswith("tarea_img.pdf  # ") and "2" in pend


def test_u10_3_lectores_reales_coinciden(tmp_path: Path):
    """PyMuPDF y pdftotext (si están) dan el mismo veredicto sobre el mismo PDF."""
    pymupdf = pytest.importorskip("pymupdf")
    import shutil

    if not shutil.which("pdftotext"):
        pytest.skip("pdftotext no instalado")
    import analisis_profesor.pdf as pdf_mod

    ruta = tmp_path / "doc.pdf"
    doc = pymupdf.open()
    for k in range(3):
        pag = doc.new_page()
        lineas = [f"P{k} línea {j}: texto de relleno largo y suficiente." for j in range(8)]
        pag.insert_text((72, 72), "\n".join(lineas))
    doc.save(ruta)
    doc.close()

    fitz_pag = pdf_mod._con_fitz(ruta)
    popp_pag = pdf_mod._con_pdftotext(ruta)
    assert fitz_pag is not None and popp_pag is not None and len(fitz_pag) == len(popp_pag) == 3
    d1 = pdf_mod.criterio_transcripcion(fitz_pag, (0, 0, 0))
    d2 = pdf_mod.criterio_transcripcion(popp_pag, (0, 0, 0))
    assert d1 == d2
