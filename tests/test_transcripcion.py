"""Tests de 3.4: `ap.py chequear-transcripcion` (LaTeX, puntos, numeración, [ilegible])."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from analisis_profesor.cli import main
from analisis_profesor.transcripcion import chequear_transcripcion, problemas_latex

P1 = "P1_2025-04-10.md"


@pytest.fixture
def trabajo(mini_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    raiz = tmp_path / "trabajo"
    shutil.copytree(mini_dir, raiz / "mini")
    monkeypatch.chdir(tmp_path)
    return raiz


def _editar(raiz: Path, nombre: str, antes: str, despues: str) -> None:
    ruta = raiz / "mini" / "02_texto" / nombre
    texto = ruta.read_text(encoding="utf-8")
    assert antes in texto, f"{antes!r} no está en {nombre}"
    ruta.write_text(texto.replace(antes, despues, 1), encoding="utf-8")


def _codigos(res: dict) -> list[tuple[str, str]]:
    return [(h["codigo"], h["documento"]) for h in res["hallazgos"]]


def test_mini_sale_limpio(trabajo: Path, capsys: pytest.CaptureFixture[str]):
    res = chequear_transcripcion("mini", raiz_trabajo=trabajo)
    assert res["limpio"] and res["documentos"] == 5 and res["hallazgos"] == []
    assert main(["chequear-transcripcion", "mini"]) == 0
    assert "0 errores, 0 avisos" in capsys.readouterr().out


def test_llave_sin_cerrar(trabajo: Path):
    _editar(trabajo, P1, "$G$ tiene", "$G_{1$ tiene")
    res = chequear_transcripcion("mini", raiz_trabajo=trabajo)
    assert [h["codigo"] for h in res["hallazgos"]] == ["latex"]
    assert "P1_2025-04-10" in res["hallazgos"][0]["documento"]
    assert "Pregunta 1" in res["hallazgos"][0]["ubicacion"]
    assert "llave" in res["hallazgos"][0]["detalle"]
    assert main(["chequear-transcripcion", "mini"]) == 1


def test_dolar_impar_y_left_right_y_entornos():
    assert problemas_latex("Sea $x + 1 = 2.") == ["`$` sin cerrar (cantidad impar)"]
    assert problemas_latex(r"Cuesta \$5 y $x$ vale 1.") == []
    assert problemas_latex(r"$\left( x \right)$ y $$a$$") == []
    assert any("\\left" in p for p in problemas_latex(r"$\left( x )$"))
    assert any("sin `\\end`" in p for p in problemas_latex(r"\begin{pmatrix} 1 & 2"))
    assert any("sin `\\begin`" in p for p in problemas_latex(r"1 & 2 \end{pmatrix}"))
    assert problemas_latex(r"\begin{pmatrix} 1 & 2 \end{pmatrix}") == []
    assert any("sin abrir" in p for p in problemas_latex(r"$x}$"))


def test_puntos_que_no_suman(trabajo: Path):
    _editar(trabajo, P1, "## Pregunta 3 (2.5 puntos)", "## Pregunta 3 (3 puntos)")
    res = chequear_transcripcion("mini", raiz_trabajo=trabajo)
    assert _codigos(res) == [("puntos", "P1_2025-04-10")]
    detalle = res["hallazgos"][0]["detalle"]
    assert "suman 10.5" in detalle and "esperaban 10" in detalle


def test_puntos_total_en_la_cabecera_manda(trabajo: Path):
    _editar(trabajo, P1, "duracion_min: 90", "duracion_min: 90\npuntos_total: 12")
    res = chequear_transcripcion("mini", raiz_trabajo=trabajo)
    assert _codigos(res) == [("puntos", "P1_2025-04-10")]
    assert "puntos_total del documento" in res["hallazgos"][0]["detalle"]


def test_pregunta_sin_puntos(trabajo: Path):
    _editar(trabajo, P1, "## Pregunta 2 (2.5 puntos)", "## Pregunta 2")
    res = chequear_transcripcion("mini", raiz_trabajo=trabajo)
    assert _codigos(res) == [("puntos", "P1_2025-04-10")]
    assert "sin puntos: 2" in res["hallazgos"][0]["detalle"]


def test_q3_sin_q2(trabajo: Path):
    ruta = trabajo / "mini" / "02_texto" / P1
    texto = ruta.read_text(encoding="utf-8")
    ini = texto.index("## Pregunta 2")
    fin = texto.index("## Pregunta 3")
    ruta.write_text(texto[:ini] + texto[fin:], encoding="utf-8")
    res = chequear_transcripcion("mini", raiz_trabajo=trabajo)
    cods = {c for c, _ in _codigos(res)}
    assert "numeracion" in cods
    num = next(h for h in res["hallazgos"] if h["codigo"] == "numeracion")
    assert "faltan preguntas: 2" in num["detalle"]


def test_tarea_con_ejercicios_sueltos_3_5_7_es_solo_aviso(trabajo: Path):
    ruta = trabajo / "mini" / "02_texto" / "T3.md"
    ruta.write_text(
        "# Mini - Tarea 3 - 2026-09-01\ntipo: tarea\n\n"
        + "\n".join(f"## Ejercicio {n}\nEnunciado ${n}$ del libro.\n" for n in (3, 5, 7)),
        encoding="utf-8",
    )
    res = chequear_transcripcion("mini", raiz_trabajo=trabajo)
    assert res["errores"] == 0 and res["avisos"] == 1
    h = res["hallazgos"][0]
    assert (h["documento"], h["codigo"], h["severidad"]) == ("T3", "numeracion", "aviso")
    assert "faltan ejercicios: 1, 2, 4, 6" in h["detalle"]
    assert main(["chequear-transcripcion", "mini"]) == 0
    # Repetido sí es error, también en tareas.
    ruta.write_text(ruta.read_text(encoding="utf-8") + "\n## Ejercicio 5\nOtra vez.\n", "utf-8")
    res = chequear_transcripcion("mini", raiz_trabajo=trabajo)
    assert res["errores"] == 1 and "Ejercicio 5 repetida" in res["hallazgos"][0]["detalle"]
    assert main(["chequear-transcripcion", "mini"]) == 1


def test_numeracion_repetida_e_incisos_fuera_de_orden(trabajo: Path):
    _editar(trabajo, P1, "## Pregunta 2 (2.5 puntos)", "## Pregunta 1 (2.5 puntos)")
    _editar(trabajo, "T1.md", "### a)", "### b)")
    res = chequear_transcripcion("mini", raiz_trabajo=trabajo)
    detalles = [h["detalle"] for h in res["hallazgos"] if h["codigo"] == "numeracion"]
    assert any("Pregunta 1 repetida" in d for d in detalles)
    assert any("faltan preguntas: 2" in d for d in detalles)
    assert any("incisos b" in d for d in detalles)


def test_dos_ilegibles_se_cuentan_como_aviso(trabajo: Path, capsys: pytest.CaptureFixture[str]):
    _editar(trabajo, P1, "Construye un ejemplo", "Construye un [ilegible] ejemplo [ilegible]")
    res = chequear_transcripcion("mini", raiz_trabajo=trabajo)
    assert res["errores"] == 0 and res["avisos"] == 1 and not res["limpio"]
    h = res["hallazgos"][0]
    assert (h["codigo"], h["severidad"]) == ("ilegible", "aviso")
    assert "2 marca(s)" in h["detalle"]
    # Un aviso no hace fallar el comando, pero se imprime.
    assert main(["chequear-transcripcion", "mini"]) == 0
    assert "[aviso]" in capsys.readouterr().out


def test_copia_con_todos_los_danos_da_cada_error(trabajo: Path):
    ruta = trabajo / "mini" / "02_texto" / P1
    texto = ruta.read_text(encoding="utf-8")
    texto = texto.replace("$G$ tiene", "$G_{1$ tiene", 1)  # llave sin cerrar
    texto = texto.replace("## Pregunta 4 (2.5 puntos)", "## Pregunta 4 (4 puntos)", 1)  # puntos
    texto = texto.replace("## Pregunta 2 (", "## Pregunta 5 (", 1)  # numeración con hueco
    texto = texto.replace("Demuestra", "[ilegible] [ilegible]", 1)
    ruta.write_text(texto, encoding="utf-8")
    res = chequear_transcripcion("mini", raiz_trabajo=trabajo)
    assert {h["codigo"] for h in res["hallazgos"]} == {"latex", "puntos", "numeracion", "ilegible"}
    assert all(h["documento"] == "P1_2025-04-10" for h in res["hallazgos"])


def test_sin_carpeta_de_texto_es_error_de_uso(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    monkeypatch.chdir(tmp_path)
    assert main(["chequear-transcripcion", "nada"]) == 1
    assert "no existe" in capsys.readouterr().err
