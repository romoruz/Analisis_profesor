import csv
import os
import re
import shutil
from collections import Counter
from pathlib import Path

import pytest

from analisis_profesor.cli import main
from analisis_profesor.esquemas import Item, leer_jsonl

RAIZ = Path(__file__).resolve().parents[1]
_ROMANOS = {"i": "a", "ii": "b", "iii": "c", "iv": "d"}


def _mapear_fuente_legacy(fuente: str) -> str:
    m = re.fullmatch(r"(T\d+)-(\d+)(i{1,3}|iv|[a-z])?", fuente)
    assert m is not None, f"Formato de fuente inesperado: {fuente!r}"
    doc, num, suf = m.group(1), m.group(2), m.group(3) or ""
    letra = _ROMANOS.get(suf, suf)
    return f"{doc}:{num}{letra}"


def _convertir_corpus_sd2(sd2_dir: Path, destino_texto: Path) -> None:
    destino_texto.mkdir(parents=True, exist_ok=True)
    califs = {"P2_2026-05-04": "0.5, 1, 0.5, 0", "P2_2026-10-19": "2.5, 2, 1, 1.5"}
    corpus = sd2_dir / "corpus"

    for nombre in ("P1_2026-03-04", "P2_2020-04-29", "P2_2026-05-04", "P2_2026-10-19"):
        parcial, fecha = nombre.split("_", maxsplit=1)
        raw = (corpus / "examenes" / f"{nombre}.txt").read_text(encoding="utf-8")
        partes = re.split(r"^Pregunta\s+(\d+)\s*(?:\([^)]+\))?\s*", raw, flags=re.M)
        out = [f"# Sistemas Dinámicos II - {parcial} - {fecha}", "tipo: examen", "duracion_min: 90"]
        if nombre in califs:
            out.append(f"calificacion_alumno: {califs[nombre]}")
        out.append("")
        for i in range(1, len(partes), 2):
            out.extend([f"## Pregunta {partes[i]} (2.5 puntos)", partes[i + 1].strip(), ""])
        (destino_texto / f"{nombre}.md").write_text("\n".join(out), encoding="utf-8")

    for n in range(1, 6):
        lineas = (corpus / "tareas" / f"Tarea_{n}.txt").read_text(encoding="utf-8").splitlines()
        idx = [k for k, line in enumerate(lineas) if re.match(r"^\s{0,4}\d{1,2}\.\s", line)]
        bloques = [
            "\n".join(lineas[a:b]) for a, b in zip(idx, idx[1:] + [len(lineas)], strict=True)
        ]
        if n == 4:
            bloques = bloques[:-2] + [bloques[-2] + "\n" + bloques[-1]]
        out = [f"# Sistemas Dinámicos II - Tarea {n} - 0000-00-00", "tipo: tarea", ""]
        for k, bloque in enumerate(bloques, 1):
            cuerpo = re.sub(r"^\s{0,4}\d{1,2}\.\s*", "", bloque, count=1).strip()
            if n == 4 and k == 3:
                cuerpo = re.sub(r"(?m)^\s*\(([ab])\)\s*$", r"### \1)", cuerpo)
            elif n == 4 and k == 13:
                cuerpo = re.sub(
                    r"(?m)^\s*(i{1,3})\)\s*",
                    lambda m: f"\n### {_ROMANOS[m.group(1)]})\n",
                    cuerpo,
                )
            elif n == 4 and k == 14:
                cuerpo = re.sub(
                    r"(?m)^(?:\s*14\.)?\s*(i{1,2})\)\s*",
                    lambda m: f"\n### {_ROMANOS[m.group(1)]})\n",
                    cuerpo,
                )
            out.extend([f"## Ejercicio {k}", cuerpo.strip(), ""])
        (destino_texto / f"T{n}.md").write_text("\n".join(out), encoding="utf-8")


def test_segmentar_fixture_mini(mini_dir: Path, tmp_path: Path):
    from analisis_profesor.segmentacion import segmentar_carpeta

    raiz_trabajo = tmp_path / "trabajo"
    shutil.copytree(mini_dir, raiz_trabajo / "mini")

    items = segmentar_carpeta("mini", raiz_trabajo=raiz_trabajo)
    ruta_jsonl = raiz_trabajo / "mini" / "03_items.jsonl"
    assert ruta_jsonl.is_file()
    assert list(leer_jsonl(ruta_jsonl, Item)) == items

    etiquetables = [it for it in items if not it.padre_id]
    with open(mini_dir / "05_etiquetas.csv", encoding="utf-8", newline="") as f:
        ids_csv = {fila["item_id"] for fila in csv.DictReader(f)}
    assert {it.id for it in etiquetables} == ids_csv

    por_id = {it.id: it for it in items}
    hijos_p25 = [it for it in items if it.documento_id == "P1_2025-04-10" and it.padre_id]
    assert {it.id for it in hijos_p25} == {
        "P1_2025-04-10:Q1a",
        "P1_2025-04-10:Q1b",
        "P1_2025-04-10:Q2a",
        "P1_2025-04-10:Q2b",
    }
    assert por_id["P1_2025-04-10:Q1a"].padre_id == "P1_2025-04-10:Q1"
    assert "10$ vértices" in por_id["P1_2025-04-10:Q1a"].texto
    assert "Usa el lema" in por_id["P1_2025-04-10:Q1a"].texto
    for q in range(1, 5):
        it = por_id[f"P1_2025-04-10:Q{q}"]
        assert it.puntos_max == 2.5
        assert it.puntos_obtenidos is None

    hijos_p26 = [it for it in items if it.documento_id == "P1_2026-04-15" and it.padre_id]
    assert {it.id for it in hijos_p26} == {
        "P1_2026-04-15:Q1a",
        "P1_2026-04-15:Q1b",
        "P1_2026-04-15:Q2a",
        "P1_2026-04-15:Q2b",
        "P1_2026-04-15:Q3a",
        "P1_2026-04-15:Q3b",
    }
    assert [por_id[f"P1_2026-04-15:Q{q}"].puntos_obtenidos for q in range(1, 5)] == [
        2.5,
        2.0,
        1.5,
        0.5,
    ]

    t1_items = [it for it in items if it.documento_id == "T1"]
    assert [it.id for it in t1_items] == ["T1:1", "T1:2a", "T1:2b", "T1:3", "T1:4", "T1:5"]
    assert all(not it.padre_id for it in t1_items)
    assert "condición de Hall" in por_id["T1:2a"].texto

    assert [it.id for it in items if it.documento_id == "T2"] == [f"T2:{i}" for i in range(1, 6)]
    c1_items = [it for it in items if it.documento_id == "C1_grafos"]
    assert [it.id for it in c1_items] == ["C1_grafos:1", "C1_grafos:2", "C1_grafos:3"]
    assert all(it.tipo_doc == "clase" for it in c1_items)


def test_calificacion_alumno_longitud_invalida(tmp_path: Path):
    from analisis_profesor.segmentacion import segmentar_documento

    ruta = tmp_path / "P1_2026-01-01.md"
    ruta.write_text(
        "# Curso - P1 - 2026-01-01\n"
        "tipo: examen\n"
        "duracion_min: 60\n"
        "calificacion_alumno: 2.0, 1.0\n\n"
        "## Pregunta 1 (2.5 puntos)\nUno.\n\n"
        "## Pregunta 2 (2.5 puntos)\nDos.\n\n"
        "## Pregunta 3 (2.5 puntos)\nTres.\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        segmentar_documento(ruta)


def test_cli_items_conteo_salida(
    mini_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
):
    shutil.copytree(mini_dir / "02_texto", tmp_path / "trabajo" / "mini" / "02_texto")
    monkeypatch.chdir(tmp_path)

    assert main(["items", "mini"]) == 0
    salida = capsys.readouterr().out
    assert "P1_2025-04-10" in salida
    assert "T1" in salida
    assert (tmp_path / "trabajo" / "mini" / "03_items.jsonl").is_file()


def test_segmentacion_alias_encabezados_ingles(tmp_path: Path):
    """Criterio U.1: alias ## Question N, ## Problem N y ## Exercise N."""
    from analisis_profesor.segmentacion import segmentar_documento

    examen = tmp_path / "P1_2024-10-15.md"
    examen.write_text(
        "# Physics - P1 - 2024-10-15\n"
        "tipo: examen\n"
        "duracion_min: 90\n\n"
        "## Question 1 (25 points)\nFind the velocity.\n\n"
        "### a)\nAt t = 0.\n\n"
        "## Problem 2 (25 pts)\nCompute the energy.\n\n"
        "## Exercise 3 (10 points, optional)\nBonus derivation.\n",
        encoding="utf-8",
    )
    items_ex = segmentar_documento(examen)
    etiquetables_ex = [it for it in items_ex if not it.padre_id]
    assert [it.id for it in etiquetables_ex] == [
        "P1_2024-10-15:Q1",
        "P1_2024-10-15:Q2",
        "P1_2024-10-15:Q3",
    ]
    assert [it.puntos_max for it in etiquetables_ex] == [25.0, 25.0, 10.0]
    assert [it.optativa for it in etiquetables_ex] == [False, False, True]
    assert [it.id for it in items_ex if it.padre_id] == ["P1_2024-10-15:Q1a"]

    tarea = tmp_path / "PS1.md"
    tarea.write_text(
        "# Physics - PS1 - 0000-00-00\n"
        "tipo: tarea\n\n"
        "## Problem 1\nSolve F = ma.\n\n"
        "## Exercise 2\nIntegrate the force.\n\n"
        "### a)\nLinear case.\n\n"
        "### b)\nQuadratic case.\n\n"
        "## Question 3\nInterpret the result.\n",
        encoding="utf-8",
    )
    items_t = segmentar_documento(tarea)
    assert [it.id for it in items_t] == ["PS1:1", "PS1:2a", "PS1:2b", "PS1:3"]


@pytest.mark.real
def test_items_sd2_real(sd2_dir: Path, tmp_path: Path):
    from analisis_profesor.segmentacion import segmentar_carpeta

    raiz_trabajo = tmp_path / "trabajo"
    destino_texto = raiz_trabajo / "sd2" / "02_texto"
    preconvertido = RAIZ / "entrada" / "sd2_paso2" / "02_texto"
    if preconvertido.is_dir() and not os.environ.get("AP_SD2_ZIP"):
        shutil.copytree(preconvertido, destino_texto)
    else:
        _convertir_corpus_sd2(sd2_dir, destino_texto)

    items = segmentar_carpeta("sd2", raiz_trabajo=raiz_trabajo)
    etiquetables = [it for it in items if not it.padre_id]
    conteos = Counter(it.documento_id for it in etiquetables)

    assert conteos["P1_2026-03-04"] == 4
    assert conteos["P2_2020-04-29"] == 4
    assert conteos["P2_2026-05-04"] == 4
    assert conteos["P2_2026-10-19"] == 4

    por_id = {it.id: it for it in etiquetables}
    assert [por_id[f"P2_2026-05-04:Q{q}"].puntos_obtenidos for q in range(1, 5)] == [
        0.5,
        1.0,
        0.5,
        0.0,
    ]
    assert [por_id[f"P2_2026-10-19:Q{q}"].puntos_obtenidos for q in range(1, 5)] == [
        2.5,
        2.0,
        1.0,
        1.5,
    ]

    assert conteos["T1"] == 19
    assert conteos["T2"] == 8
    assert conteos["T3"] == 11
    assert conteos["T4"] == 18
    assert conteos["T5"] == 10

    ruta_legacy = (
        RAIZ / "legacy" / "estudio_parciales" / "cursos"
        / "sistemas_dinamicos_ii" / "rasgos_dificultad.csv"
    )
    with open(ruta_legacy, encoding="utf-8", newline="") as f:
        fuentes_mapeadas = {
            _mapear_fuente_legacy(fila["fuente"])
            for fila in csv.DictReader(f)
            if fila["tipo"] == "examen"
            and fila["fuente"] not in ("", "clase")
            and not fila["fuente"].startswith("E")
        }

    assert {"T4:3a", "T4:13b", "T4:13c", "T4:14a", "T1:19"}.issubset(fuentes_mapeadas)
    ids_en_jsonl = {it.id for it in leer_jsonl(raiz_trabajo / "sd2" / "03_items.jsonl", Item)}
    assert fuentes_mapeadas.issubset(ids_en_jsonl)


# --- U.10.3: encabezados de ítems en inglés sobre texto crudo ---


def _escribir_crudo(tmp_path: Path, nombre: str, tipo: str, cuerpo: str) -> Path:
    ruta = tmp_path / f"{nombre}.md"
    ruta.write_text(f"# curso - P1 - 2010-03-01\ntipo: {tipo}\n\n{cuerpo}\n", encoding="utf-8")
    return ruta


def test_u10_3_items_crudo_numerado_con_puntos(tmp_path: Path):
    from analisis_profesor.segmentacion import segmentar_documento

    ruta = _escribir_crudo(
        tmp_path,
        "P1_2010-03-01",
        "examen",
        "Name: ____\n\n1. (25 points) Find the eigenvalues of A.\nShow work.\n\n"
        "2. (30 points) Solve Ax = b. See Problem 3 below.\n\n"
        "3. (45 points) Prove it.\n",
    )
    items = segmentar_documento(ruta)
    assert [(it.id, it.puntos_max) for it in items] == [
        ("P1_2010-03-01:Q1", 25.0),
        ("P1_2010-03-01:Q2", 30.0),
        ("P1_2010-03-01:Q3", 45.0),
    ]
    assert "eigenvalues" in items[0].texto and "(25 points)" not in items[0].texto
    assert items[0].parcial == "P1" and items[0].fecha == "2010-03-01"


def test_u10_3_items_crudo_problem_n_con_puntos(tmp_path: Path):
    from analisis_profesor.segmentacion import segmentar_documento

    ruta = _escribir_crudo(
        tmp_path,
        "P2_2010-04-07",
        "examen",
        "Problem 1: (20 points) Compute the determinant.\n"
        "Problem 2 (30 pts): Find the null space.\n"
        "Problem 3. Short answer, 50 points total.\n(50 points)\n",
    )
    items = segmentar_documento(ruta)
    assert [it.numero for it in items] == ["1", "2", "3"]
    assert [it.puntos_max for it in items] == [20.0, 30.0, 50.0]
    assert items[0].texto.startswith("Compute the determinant")


def test_u10_3_items_crudo_mezcla_y_sin_encabezados(tmp_path: Path):
    from analisis_profesor.segmentacion import segmentar_documento

    # Referencias a "Problem 3" dentro del texto no abren un ítem fuera de secuencia.
    cuerpo = "Problem 1: Do this. See Problem 3 in the book.\nProblem 2: Do that."
    ruta = _escribir_crudo(tmp_path, "T1", "tarea", cuerpo)
    assert [it.numero for it in segmentar_documento(ruta)] == ["1", "2"]
    vacio = _escribir_crudo(tmp_path, "P9", "examen", "Just some prose without headers.")
    assert segmentar_documento(vacio) == []


def test_u10_3_formato_con_encabezados_h2_no_cambia(tmp_path: Path):
    from analisis_profesor.segmentacion import segmentar_documento

    ruta = _escribir_crudo(
        tmp_path, "P1_2026-01-01", "examen", "## Pregunta 1 (2.5 puntos)\nTexto uno.\n"
        "## Pregunta 2 (2.5 puntos)\n1. (25 points) texto interno.\n",
    )
    items = segmentar_documento(ruta)
    assert [it.id for it in items] == ["P1_2026-01-01:Q1", "P1_2026-01-01:Q2"]
    assert items[0].puntos_max == 2.5
