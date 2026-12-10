"""Tests para U.3: sugerir-arquetipos (TF-IDF puro + Ward aglomerativo con semilla)."""
from __future__ import annotations

import csv
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from analisis_profesor.cli import main

RAIZ = Path(__file__).resolve().parents[1]
RUTA_ESTMAT_RONDA3_DEFECTO = Path.home() / "Descargas" / "trabajo" / "estmat"


def test_ward_puro_coincide_con_scipy_y_silueta_con_sklearn():
    """Verifica el algoritmo Ward en Python puro contra scipy y la silueta contra sklearn."""
    np = pytest.importorskip("numpy")
    hierarchy = pytest.importorskip("scipy.cluster.hierarchy")
    metrics = pytest.importorskip("sklearn.metrics")

    from analisis_profesor.arquetipos import (
        _agrupamiento_ward_puro,
        _silueta_media,
        _vectores_tfidf_puro,
    )

    docs = [
        "ecuacion diferencial lineal orden dos coeficientes constantes",
        "ecuacion diferencial lineal homogenea coeficientes constantes",
        "matriz simetrica valores propios vectores propios ortogonales",
        "matriz definida positiva valores propios reales ortogonales",
        "integral definida sustitucion trigonometrica cambio variable",
        "integral impropia convergencia sustitucion cambio variable",
    ]
    vecs, vocab = _vectores_tfidf_puro(docs, min_df=1, max_df_frac=1.0)
    grupos_puro = _agrupamiento_ward_puro(vecs, k=3, semilla=2026)

    # Construye matriz densa en el mismo espacio para scipy
    cols = sorted(vocab)
    idx_col = {t: i for i, t in enumerate(cols)}
    X = np.zeros((len(docs), len(cols)), dtype=float)
    for r, v in enumerate(vecs):
        for t, w in v.items():
            X[r, idx_col[t]] = w

    Z = hierarchy.linkage(X, method="ward")
    etiquetas_scipy = hierarchy.fcluster(Z, t=3, criterion="maxclust")
    grupos_scipy: dict[int, set[int]] = {}
    for i, lb in enumerate(etiquetas_scipy):
        grupos_scipy.setdefault(int(lb), set()).add(i)

    particion_puro = {frozenset(g) for g in grupos_puro}
    particion_scipy = {frozenset(g) for g in grupos_scipy.values()}
    assert particion_puro == particion_scipy

    # Verifica silueta coseno contra sklearn.metrics.silhouette_score (tolerancia <= 1e-6)
    etiquetas_puro = [0] * len(docs)
    for g_idx, miembros in enumerate(grupos_puro):
        for m in miembros:
            etiquetas_puro[m] = g_idx
    sil_puro, _ = _silueta_media(vecs, grupos_puro)
    sil_sk = float(metrics.silhouette_score(X, etiquetas_puro, metric="cosine"))
    assert abs(sil_puro - sil_sk) <= 1e-6


def test_sugerir_arquetipos_mini_reproducible_y_formato(mini_dir: Path, tmp_path: Path):
    """Verifica formato JSON, incertidumbre, reproducibilidad byte a byte y CLI."""
    from analisis_profesor.arquetipos import sugerir_arquetipos
    from analisis_profesor.segmentacion import segmentar_carpeta

    raiz = tmp_path / "trabajo"
    shutil.copytree(mini_dir, raiz / "mini")
    segmentar_carpeta("mini", raiz_trabajo=raiz)

    res1 = sugerir_arquetipos("mini", k=3, semilla=2026, raiz_trabajo=raiz)
    bytes1 = (raiz / "mini" / "05_arquetipos_sugeridos.json").read_bytes()

    res2 = sugerir_arquetipos("mini", k=3, semilla=2026, raiz_trabajo=raiz)
    bytes2 = (raiz / "mini" / "05_arquetipos_sugeridos.json").read_bytes()

    assert bytes1 == bytes2
    assert res1 == res2
    assert res1["nivel"] == "unidad"
    assert res1["k"] == 3
    assert res1["k_origen"] == "explicito"
    assert res1["semilla"] == 2026
    assert res1["n_items"] == 19
    assert res1["exploratorio"] is False
    assert "silueta" in res1
    assert "media" in res1["silueta"] and "rango" in res1["silueta"]
    assert res1["silueta"]["n"] == 19
    assert len(res1["grupos"]) == 3
    assert sum(g["n"] for g in res1["grupos"]) == 19
    for g in res1["grupos"]:
        assert g["ids"]
        assert g["terminos"]


def test_sugerir_arquetipos_k_desde_unidades(mini_dir: Path, tmp_path: Path):
    """Si k no se especifica y existen [unidades], usa K = numero de unidades."""
    from analisis_profesor.arquetipos import sugerir_arquetipos
    from analisis_profesor.esquemas import Item, escribir_jsonl
    from analisis_profesor.segmentacion import segmentar_carpeta

    raiz = tmp_path / "trabajo"
    shutil.copytree(mini_dir, raiz / "mini")
    segmentar_carpeta("mini", raiz_trabajo=raiz)
    ruta_toml = raiz / "mini" / "materia.toml"
    ruta_toml.write_text(
        ruta_toml.read_text(encoding="utf-8")
        + '\n[unidades]\nu1 = ["A", "B"]\nu2 = ["C"]\nu3 = ["D", "E"]\nu4 = ["F"]\n',
        encoding="utf-8",
    )

    res = sugerir_arquetipos("mini", raiz_trabajo=raiz)
    assert res["nivel"] == "unidad"
    assert res["k_origen"] == "unidades"
    assert res["k"] == 4
    assert res["unidades_temario"] == ["u1", "u2", "u3", "u4"]
    assert "materia.toml" in res["procedencia"]["entradas_sha256"]

    # También debe leer [unidades] aunque aún no existan [arquetipos] en materia.toml
    base_sin_arq = raiz / "sin_arq"
    base_sin_arq.mkdir(parents=True)
    items = [
        Item(f"T1:{i}", "T1", "tarea", str(i), f"Ejercicio {i} tema matriz vector.")
        for i in range(1, 7)
    ]
    escribir_jsonl(base_sin_arq / "03_items.jsonl", items)
    (base_sin_arq / "materia.toml").write_text(
        '[unidades]\nalgebra = []\ncalculo = []\nprobabilidad = []\n',
        encoding="utf-8",
    )
    res_sa = sugerir_arquetipos("sin_arq", raiz_trabajo=raiz)
    assert res_sa["k_origen"] == "unidades"
    assert res_sa["k"] == 3
    assert res_sa["exploratorio"] is True


def test_sugerir_arquetipos_k_mejor_silueta_sin_unidades(mini_dir: Path, tmp_path: Path):
    """Sin [unidades] ni --k, elige K en 2..14 que maximiza la silueta media."""
    from analisis_profesor.arquetipos import sugerir_arquetipos
    from analisis_profesor.esquemas import Item, escribir_jsonl
    from analisis_profesor.segmentacion import segmentar_carpeta

    raiz = tmp_path / "trabajo"
    base = raiz / "separado"
    base.mkdir(parents=True)
    docs = [
        "ecuacion diferencial lineal orden dos coeficientes constantes",
        "ecuacion diferencial lineal homogenea coeficientes constantes",
        "matriz simetrica valores propios vectores propios ortogonales",
        "matriz definida positiva valores propios reales ortogonales",
        "integral definida sustitucion trigonometrica cambio variable",
        "integral impropia convergencia sustitucion cambio variable",
    ]
    items = [Item(f"E1:{i}", "E1", "examen", str(i), txt) for i, txt in enumerate(docs, start=1)]
    escribir_jsonl(base / "03_items.jsonl", items)

    res = sugerir_arquetipos("separado", raiz_trabajo=raiz)
    assert res["k_origen"] == "silueta"
    assert res["k"] == 3
    assert res["exploratorio"] is True
    assert res["silueta_por_k"]["3"] > res["silueta_por_k"]["2"]
    assert res["silueta_por_k"]["3"] > res["silueta_por_k"]["4"]

    # En mini (materia.toml sin [unidades]), K debe coincidir con el máximo de silueta_por_k
    shutil.copytree(mini_dir, raiz / "mini")
    segmentar_carpeta("mini", raiz_trabajo=raiz)
    res_mini = sugerir_arquetipos("mini", raiz_trabajo=raiz)
    assert res_mini["k_origen"] == "silueta"
    assert 2 <= res_mini["k"] <= 14
    max_sil = max(res_mini["silueta_por_k"].values())
    assert res_mini["silueta_por_k"][str(res_mini["k"])] == max_sil


def test_sugerir_arquetipos_exploratorio_si_n_menor_10(tmp_path: Path):
    """Si n < 10, la salida marca exploratorio: true."""
    from analisis_profesor.arquetipos import sugerir_arquetipos
    from analisis_profesor.esquemas import Item, escribir_jsonl

    raiz = tmp_path / "trabajo"
    base = raiz / "chico"
    base.mkdir(parents=True)
    items = [
        Item(f"T1:{i}", "T1", "tarea", str(i), f"Problema {i} sobre matriz y vector propio.")
        for i in range(1, 6)
    ]
    escribir_jsonl(base / "03_items.jsonl", items)

    res = sugerir_arquetipos("chico", k=2, semilla=42, raiz_trabajo=raiz)
    assert res["n_items"] == 5
    assert res["exploratorio"] is True


def test_cli_y_python_aislado_sugerir_arquetipos(
    mini_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Subcomando `ap.py sugerir-arquetipos` funciona en CLI y en modo `python3 -I`."""
    from analisis_profesor.segmentacion import segmentar_carpeta

    shutil.copytree(mini_dir, tmp_path / "trabajo" / "mini")
    segmentar_carpeta("mini", raiz_trabajo=tmp_path / "trabajo")
    monkeypatch.chdir(tmp_path)
    assert main(["sugerir-arquetipos", "mini", "--k", "3", "--semilla", "2026"]) == 0
    salida_cli = (tmp_path / "trabajo" / "mini" / "05_arquetipos_sugeridos.json").read_bytes()

    proc = subprocess.run(
        [
            sys.executable,
            "-I",
            str(RAIZ / "ap.py"),
            "sugerir-arquetipos",
            "mini",
            "--k",
            "3",
            "--semilla",
            "2026",
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    salida_iso = (tmp_path / "trabajo" / "mini" / "05_arquetipos_sugeridos.json").read_bytes()
    assert salida_iso == salida_cli


@pytest.mark.real
@pytest.mark.xfail(
    strict=True,
    reason=(
        "Contradicción empírica U.3: sobre los 144 ítems reales de estmat ronda 3, "
        "TF-IDF + Ward aglomerativo puro recupera 5/12 arquetipos con pureza >= 0.6 "
        "(pureza ponderada 0.5000; en sklearn hasta 6/12), aunque recupera 5/5 unidades "
        "(pureza ponderada 0.7083); no alcanza 8/12."
    ),
)
def test_acepta_u3_estmat_ronda3_real(tmp_path: Path):
    """Criterio Acepta U.3 sobre los ítems reales de estmat ronda 3 (sin bajar umbrales)."""
    from analisis_profesor.arquetipos import evaluar_pureza, sugerir_arquetipos

    ruta_env = os.environ.get("AP_ESTMAT_RONDA3")
    origen = Path(ruta_env) if ruta_env else RUTA_ESTMAT_RONDA3_DEFECTO
    if not (origen / "03_items.jsonl").is_file() or not (origen / "05_etiquetas.csv").is_file():
        pytest.skip(f"No existe corrida real de estmat ronda 3 en {origen}")

    raiz = tmp_path / "trabajo"
    destino = raiz / "estmat"
    destino.mkdir(parents=True)
    shutil.copy2(origen / "03_items.jsonl", destino / "03_items.jsonl")

    res = sugerir_arquetipos("estmat", k=12, semilla=2026, raiz_trabajo=raiz)
    with open(origen / "05_etiquetas.csv", encoding="utf-8", newline="") as f:
        et_map = {fila["item_id"]: fila["arquetipo"] for fila in csv.DictReader(f)}

    ev = evaluar_pureza(res["grupos"], et_map, umbral=0.6)
    assert ev["n_evaluados"] == 144
    assert len(ev["arquetipos_recuperados"]) >= 8


@pytest.mark.real
def test_acepta_u3_unidades_estmat_ronda3_real(tmp_path: Path):
    """Acepta U.3 redefinido: sobre estmat real, recupera >= 4 unidades con pureza >= 0.6.

    Verifica ambos caminos contra las [unidades] oficiales de `materias/estmat/materia.toml`:
    sin `materia.toml` (K por silueta = 14) y con `materia.toml` (K = 6 unidades).
    """
    from analisis_profesor.arquetipos import evaluar_pureza, sugerir_arquetipos
    from analisis_profesor.config import leer_config_materia

    ruta_env = os.environ.get("AP_ESTMAT_RONDA3")
    origen = Path(ruta_env) if ruta_env else RUTA_ESTMAT_RONDA3_DEFECTO
    if not (origen / "03_items.jsonl").is_file() or not (origen / "05_etiquetas.csv").is_file():
        pytest.skip(f"No existe corrida real de estmat ronda 3 en {origen}")

    unidades_oficial = leer_config_materia(RAIZ / "materias" / "estmat" / "materia.toml")[
        "unidades"
    ]
    arq_a_unidad = {arq: uni for uni, arqs in unidades_oficial.items() for arq in arqs}
    with open(origen / "05_etiquetas.csv", encoding="utf-8", newline="") as f:
        et_unidad = {
            fila["item_id"]: arq_a_unidad[fila["arquetipo"]]
            for fila in csv.DictReader(f)
            if fila["arquetipo"] in arq_a_unidad
        }

    raiz = tmp_path / "trabajo"
    destino = raiz / "estmat"
    destino.mkdir(parents=True)
    shutil.copy2(origen / "03_items.jsonl", destino / "03_items.jsonl")

    # 1) Sin materia.toml -> K elegido por silueta
    res_sil = sugerir_arquetipos("estmat", semilla=2026, raiz_trabajo=raiz)
    assert res_sil["k_origen"] == "silueta"
    ev_sil = evaluar_pureza(res_sil["grupos"], et_unidad, umbral=0.6)
    assert ev_sil["n_evaluados"] == 144
    assert len(ev_sil["arquetipos_recuperados"]) >= 4
    assert ev_sil["pureza_ponderada"] >= 0.6

    # 2) Con materia.toml oficial -> K = número de [unidades] (6)
    shutil.copy2(RAIZ / "materias" / "estmat" / "materia.toml", destino / "materia.toml")
    res_uni = sugerir_arquetipos("estmat", semilla=2026, raiz_trabajo=raiz)
    assert res_uni["k_origen"] == "unidades"
    assert res_uni["k"] == len(unidades_oficial)
    ev_uni = evaluar_pureza(res_uni["grupos"], et_unidad, umbral=0.6)
    assert ev_uni["n_evaluados"] == 144
    assert len(ev_uni["arquetipos_recuperados"]) >= 4
    assert ev_uni["pureza_ponderada"] >= 0.6


# --- U.10.4: sin comandos LaTeX ni muletillas de examen en los términos característicos ---

_COMANDOS_PROHIBIDOS = {"begin", "end", "pmatrix", "frac", "text"}
_MULETILLAS_PROHIBIDAS = {"true", "false", "always", "pts", "multiple", "choice"}


def _items_ingles_con_latex() -> list:
    from analisis_profesor.esquemas import Item

    matr = r"A = \begin{pmatrix} 1 & 2 \\ 3 & 4 \end{pmatrix}"
    algebra = [
        rf"True or false (10 pts): the matrix {matr} is always invertible, with eigenvalues "
        rf"\frac{{1}}{{2}} and \text{{multiple choice}} {k}. Find the determinant and the "
        "eigenvalues of the matrix."
        for k in range(6)
    ]
    fisica = [
        rf"True or false (10 pts): the force \vec{{F}} = -\frac{{k}}{{r^2}}\hat{{r}} always "
        rf"\text{{conserves}} energy {k}. Compute the orbit, the angular momentum and the "
        "potential energy of the planet."
        for k in range(6)
    ]
    textos = algebra + fisica
    return [
        Item(f"P1_2010-03-01:Q{i}", "P1_2010-03-01", "examen", str(i), t)
        for i, t in enumerate(textos, 1)
    ]


def test_u10_4_terminos_sin_latex_ni_muletillas(tmp_path: Path):
    from analisis_profesor.arquetipos import sugerir_arquetipos
    from analisis_profesor.esquemas import escribir_jsonl

    base = tmp_path / "trabajo" / "ingles"
    base.mkdir(parents=True)
    escribir_jsonl(base / "03_items.jsonl", _items_ingles_con_latex())
    res = sugerir_arquetipos("ingles", k=2, semilla=2026, raiz_trabajo=tmp_path / "trabajo")

    terminos = [t for g in res["grupos"] for t in g["terminos"]]
    assert terminos
    palabras = {w for t in terminos for w in t.split()}
    assert not palabras & _COMANDOS_PROHIBIDOS, palabras
    assert not palabras & _MULETILLAS_PROHIBIDAS, palabras
    # El contenido temático sí aparece y separa los dos temas.
    assert any(w in palabras for w in ("determinant", "eigenvalues"))
    assert any(w in palabras for w in ("orbit", "angular", "planet"))
    assert sorted(g["n"] for g in res["grupos"]) == [6, 6]


def test_u10_4_sin_la_limpieza_los_terminos_si_estaban_contaminados():
    """Contraprueba: el TF-IDF crudo (sin limpiar) sí sacaba estos tokens."""
    import re

    from analisis_profesor.similitud import norm

    crudo = " ".join(norm(it.texto) for it in _items_ingles_con_latex())
    palabras = set(re.findall(r"[a-z0-9]+", crudo))
    assert {"begin", "pmatrix", "frac", "text", "true", "pts"} <= palabras
