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
    assert res1["k"] == 3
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
