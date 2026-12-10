"""Tests de 3.2: similitud de fórmulas (árbol de operadores con sympy; Jaccard sin sympy)."""
from __future__ import annotations

import json
import shutil
from collections import Counter
from pathlib import Path

import pytest

from analisis_profesor import formulas as F
from analisis_profesor.cli import main
from analisis_profesor.esquemas import Item, escribir_jsonl

SISTEMA_A = (
    r"Sea el sistema $\dot x = y - x(x^2+y^2)$, $\dot y = -x - y(x^2+y^2)$. "
    "Estudie la estabilidad del origen."
)
# Mismo ejercicio con otros nombres de variable y otros coeficientes.
SISTEMA_B = (
    r"Considere $\dot u = v - 2u(u^2+v^2)$, $\dot v = -u - 3v(u^2+v^2)$. "
    "Determine si el origen es estable."
)
OTRO = r"Calcule $\int_0^1 x e^{x}\,dx$ y $\sum_{k=1}^{n} k$."


def _requiere_sympy() -> None:
    pytest.importorskip("sympy")
    if not F.sympy_disponible():
        pytest.skip("sympy sin parser LaTeX (antlr4-python3-runtime==4.11.* o lark)")


# --- extracción -------------------------------------------------------------------------


def test_extraer_formulas_delimitadores_y_separadores():
    t = r"Sea $a+b=c$ y $$x^2 \quad y_1$$, luego \[ p = q \\ r = s \] y \(u\). Precio \$5."
    assert F.extraer_formulas(t) == ["a+b=c", "x^2", "y_1", "p = q", "r = s", "u"]
    assert F.extraer_formulas(r"$f(x, y) = 1, g = 2$") == ["f(x, y) = 1", "g = 2"]
    assert F.extraer_formulas("sin matemáticas") == []


def test_tokens_latex_letras_y_numeros_canonicos():
    assert F.tokens_latex(r"\dot x = 2y^3") == Counter(
        {"\\dot": 1, "S": 2, "=": 1, "N": 2, "^": 1}
    )
    assert F.tokens_latex("x+10", constantes=True) == Counter({"S": 1, "+": 1, "N10": 1})


# --- Jaccard ponderado frente a una cuenta independiente -------------------------------------


def test_jaccard_ponderado_contra_calculo_independiente():
    np = pytest.importorskip("numpy")
    a = Counter({"p": 3, "q": 1, "r": 2})
    b = Counter({"p": 1, "q": 4, "s": 2})
    claves = sorted(a.keys() | b.keys())
    va = np.array([a[k] for k in claves], dtype=float)
    vb = np.array([b[k] for k in claves], dtype=float)
    esperado = np.minimum(va, vb).sum() / np.maximum(va, vb).sum()  # 2 / 11
    assert F.jaccard_ponderado(a, b) == pytest.approx(float(esperado))
    assert F.jaccard_ponderado(a, b) == pytest.approx(2 / 11)
    assert F.jaccard_ponderado(a, a) == 1.0
    assert F.jaccard_ponderado(Counter(), Counter()) is None


# --- sympy: árbol de operadores -----------------------------------------------------------


def test_arbol_operadores_valores_a_mano():
    _requiere_sympy()
    assert F.arbol_operadores("x^2 + y") == Counter({"Pow(S,N)": 1, "Add(Pow(S,N),S)": 1})
    # Los coeficientes no son estructura salvo que se pidan.
    assert F.arbol_operadores("3x^2") == F.arbol_operadores("x^2") | Counter()
    assert F.arbol_operadores("3x^2", constantes=True) != F.arbol_operadores("x^2", constantes=True)
    assert F.arbol_operadores("\\sin(x) + 1") == Counter({"sin(S)": 1, "Add(N,sin(S))": 1})


def test_sympy_invariante_a_nombres_de_variable_y_coeficientes():
    _requiere_sympy()
    r = F.similitud_formulas(SISTEMA_A, SISTEMA_B, usar_sympy=True)
    assert r["metodo"] == F.METODO_ARBOL and "aviso" not in r
    assert r["n_formulas"] == [2, 2]
    assert r["similitud"] == 1.0  # misma estructura
    assert r["con_constantes"] < r["similitud"]  # pero otros coeficientes
    assert F.similitud_formulas(SISTEMA_A, OTRO, usar_sympy=True)["similitud"] == 0.0
    assert F.similitud_formulas(SISTEMA_A, SISTEMA_A, usar_sympy=True)["con_constantes"] == 1.0


# --- respaldo sin sympy: lo dice en la salida ---------------------------------------------------


def test_sin_sympy_cae_a_jaccard_y_lo_dice(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(F, "_parsear_latex", lambda _f: None)
    assert F.sympy_disponible() is False
    r = F.similitud_formulas(SISTEMA_A, SISTEMA_B)
    assert r["metodo"] == F.METODO_TOKENS
    assert "Jaccard" in r["aviso"] and "sympy" in r["aviso"]
    assert 0.5 < r["similitud"] <= 1.0
    assert F.similitud_formulas(SISTEMA_A, OTRO)["similitud"] < r["similitud"]


def test_usar_sympy_false_fuerza_jaccard():
    r = F.similitud_formulas(SISTEMA_A, SISTEMA_B, usar_sympy=False)
    assert r["metodo"] == F.METODO_TOKENS and "Jaccard" in r["aviso"]


# --- sobre ítems: examen vs tarea ---------------------------------------------------------


def _preparar(tmp_path: Path) -> Path:
    base = tmp_path / "trabajo" / "sd"
    base.mkdir(parents=True)
    items = [
        Item("T4:3a", "T4", "tarea", "3a", SISTEMA_A, fecha="2026-05-01"),
        Item("T4:4", "T4", "tarea", "4", OTRO, fecha="2026-05-01"),
        Item("T4:5", "T4", "tarea", "5", r"Resuelva $y'' + 3y' + 2y = 0$.", fecha="2026-05-01"),
        Item("T3:1", "T3", "tarea", "1", "Defina estabilidad de Lyapunov sin fórmulas."),
        Item("P2_2026-10-19:Q1", "P2_2026-10-19", "examen", "1", SISTEMA_B, fecha="2026-10-19"),
        Item("P2_2026-10-19:Q2", "P2_2026-10-19", "examen", "2", "Texto sin fórmulas."),
    ]
    escribir_jsonl(base / "03_items.jsonl", items)
    return tmp_path / "trabajo"


@pytest.mark.parametrize("usar_sympy", [True, False])
def test_q1_se_parece_a_t4_3a(tmp_path: Path, usar_sympy: bool):
    if usar_sympy:
        _requiere_sympy()
    raiz = _preparar(tmp_path)
    res = F.calcular_similitud_formulas("sd", raiz_trabajo=raiz, usar_sympy=usar_sympy)
    q1 = res["preguntas_examen"]["P2_2026-10-19:Q1"]
    assert q1["mas_parecidos"][0]["id"] == "T4:3a"
    assert q1["mas_parecidos"][0]["similitud"] > q1["mas_parecidos"][1]["similitud"]
    assert q1["sobre_p95_material"] is True
    assert "P2_2026-10-19:Q2" not in res["preguntas_examen"]  # sin fórmulas: no comparable
    esperado = F.METODO_ARBOL if usar_sympy else F.METODO_TOKENS
    assert res["metodo"] == esperado and q1["mas_parecidos"][0]["metodo"] == esperado
    assert ("aviso" in res) is (not usar_sympy)
    guardado = json.loads((raiz / "sd" / "04_similitud_formulas.json").read_text("utf-8"))
    assert guardado["preguntas_examen"] == res["preguntas_examen"]
    assert "03_items.jsonl" in guardado["procedencia"]["entradas_sha256"]


# --- 1.5 no cambia si no se activa ---------------------------------------------------------


def test_similitud_sin_formulas_no_cambia(
    mini_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from analisis_profesor.segmentacion import segmentar_carpeta

    monkeypatch.chdir(tmp_path)
    shutil.copytree(mini_dir, tmp_path / "trabajo" / "mini")
    segmentar_carpeta("mini", raiz_trabajo=tmp_path / "trabajo")
    ruta = tmp_path / "trabajo" / "mini" / "04_similitud.json"

    assert main(["similitud", "mini"]) == 0
    sin = json.loads(ruta.read_text(encoding="utf-8"))
    assert not (ruta.parent / "04_similitud_formulas.json").exists()

    assert main(["similitud", "mini", "--formulas"]) == 0
    con = json.loads(ruta.read_text(encoding="utf-8"))
    assert con == sin  # 04_similitud.json idéntico con o sin la opción
    adicional = json.loads((ruta.parent / "04_similitud_formulas.json").read_text("utf-8"))
    assert adicional["n_items"] > 0 and "preguntas_examen" in adicional
