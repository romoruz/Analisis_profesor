"""Tests de 3.3: MinHash en Python puro y fusión de similitudes con control BH."""
from __future__ import annotations

import json
import random
import shutil
from pathlib import Path

import pytest

from analisis_profesor.cli import main
from analisis_profesor.esquemas import Item, escribir_jsonl
from analisis_profesor.fusion_similitud import (
    benjamini_hochberg,
    calcular_fusion,
    pvalor_binomial_cola,
    pvalor_empirico,
)
from analisis_profesor.minhash import (
    MinHash,
    error_estandar,
    jaccard_estimado,
    jaccard_exacto,
    shingles,
)

# --- MinHash -----------------------------------------------------------------------------


def _conjuntos(n_comun: int, n_a: int, n_b: int) -> tuple[set[str], set[str]]:
    comun = {f"c{i}" for i in range(n_comun)}
    return comun | {f"a{i}" for i in range(n_a)}, comun | {f"b{i}" for i in range(n_b)}


@pytest.mark.parametrize(
    ("n_comun", "n_a", "n_b"),
    [(0, 50, 50), (20, 80, 80), (50, 50, 50), (80, 20, 20), (95, 5, 5), (100, 0, 0)],
)
def test_minhash_128_permutaciones_error_menor_a_0_1(n_comun: int, n_a: int, n_b: int):
    a, b = _conjuntos(n_comun, n_a, n_b)
    mh = MinHash(128, semilla=2026)
    estimado = jaccard_estimado(mh.firma(a), mh.firma(b))
    assert abs(estimado - jaccard_exacto(a, b)) <= 0.1


def test_minhash_texto_con_shingles_reales():
    base = (
        "sea a una matriz simetrica de orden tres con valores propios reales distintos "
        "demuestre que los vectores propios asociados son ortogonales entre si y calcule "
        "una base ortonormal de vectores propios para el caso particular dado"
    )
    copia = base.replace("calcule", "determine")
    otro = (
        "resuelva la ecuacion diferencial lineal de segundo orden con coeficientes constantes "
        "y condiciones iniciales dadas luego analice la estabilidad del punto de equilibrio"
    )
    mh = MinHash(128, 2026)
    fb, fc, fo = (mh.firma_texto(t) for t in (base, copia, otro))
    exacto_bc = jaccard_exacto(shingles(base), shingles(copia))
    assert 0.7 < exacto_bc < 1.0
    assert abs(jaccard_estimado(fb, fc) - exacto_bc) <= 0.1
    assert jaccard_estimado(fb, fb) == 1.0
    assert jaccard_estimado(fb, fo) <= 0.1
    assert mh.firma_texto("") is None


def test_minhash_reproducible_y_distinto_con_otra_semilla():
    a, _ = _conjuntos(10, 30, 0)
    assert MinHash(128, 7).firma(a) == MinHash(128, 7).firma(a)
    assert MinHash(128, 7).firma(a) != MinHash(128, 8).firma(a)


def test_minhash_error_estandar_cubre_el_exacto_en_muchas_semillas():
    """El error estándar binomial sqrt(J(1-J)/m) calibra bien: ~95 % dentro de ±1.96 EE."""
    a, b = _conjuntos(50, 50, 50)  # J = 1/3
    exacto = jaccard_exacto(a, b)
    dentro = 0
    n = 300
    for semilla in range(n):
        mh = MinHash(128, semilla)
        est = jaccard_estimado(mh.firma(a), mh.firma(b))
        dentro += abs(est - exacto) <= 1.96 * error_estandar(exacto, 128)
    assert 0.90 <= dentro / n <= 0.99


def test_firmas_de_distinto_largo_fallan():
    with pytest.raises(ValueError):
        jaccard_estimado((1, 2), (1,))


# --- Benjamini-Hochberg contra scipy ---------------------------------------------------------


def test_bh_coincide_con_scipy_false_discovery_control():
    np = pytest.importorskip("numpy")
    stats = pytest.importorskip("scipy.stats")
    rng = random.Random(2026)
    for n in (1, 2, 7, 50, 400):
        p = [rng.random() ** 3 for _ in range(n)]  # sesgado a valores chicos
        mio = benjamini_hochberg(p)
        ref = stats.false_discovery_control(np.array(p), method="bh")
        assert mio == pytest.approx(list(ref), abs=1e-12)
    p_con_empates = [0.01, 0.01, 0.04, 0.04, 0.5, 1.0]
    ref = stats.false_discovery_control(np.array(p_con_empates), method="bh")
    assert benjamini_hochberg(p_con_empates) == pytest.approx(list(ref), abs=1e-12)
    assert benjamini_hochberg([]) == []


def test_bh_valores_a_mano():
    # p ordenados 0.01, 0.02, 0.03, 0.5; m=4 -> q = 0.04, 0.04, 0.04, 0.5
    assert benjamini_hochberg([0.03, 0.01, 0.5, 0.02]) == pytest.approx([0.04, 0.04, 0.5, 0.04])


def test_pvalor_empirico_nunca_es_cero():
    nula = [0.1, 0.2, 0.3, 0.4]
    assert pvalor_empirico(0.9, nula) == pytest.approx(1 / 5)
    assert pvalor_empirico(0.25, nula) == pytest.approx(3 / 5)
    assert pvalor_empirico(0.0, nula) == 1.0
    assert pvalor_empirico(0.5, []) == 1.0


def test_cola_binomial_contra_scipy():
    stats = pytest.importorskip("scipy.stats")
    for m, j0 in ((128, 0.05), (128, 0.3), (64, 1 / 64), (128, 0.5)):
        for x in (0, 1, 5, 20, 64, 100, 128):
            ref = float(stats.binom.sf(x - 1, m, j0)) if x > 0 else 1.0
            assert pvalor_binomial_cola(x, m, j0) == pytest.approx(ref, rel=1e-9, abs=1e-300)
    assert pvalor_binomial_cola(129, 128, 0.2) == 0.0


# --- fusión sobre ítems ---------------------------------------------------------------------

_TEMAS = [
    "matrices simetricas valores propios ortogonalidad diagonalizacion espectral",
    "ecuaciones diferenciales lineales coeficientes constantes soluciones homogeneas",
    "series de potencias radio de convergencia criterio del cociente",
    "integrales impropias convergencia comparacion limite funciones continuas",
    "probabilidad condicional teorema de bayes independencia eventos",
    "grafos arboles generadores kruskal coloracion cromatico planar",
    "transformada de fourier senales muestreo teorema de nyquist filtros",
    "optimizacion lagrange multiplicadores restricciones hessiana convexidad",
]


def _texto_tema(k: int, variante: int) -> str:
    random.seed(1000 * k + variante)
    palabras = _TEMAS[k].split()
    relleno = [f"w{k}x{random.randrange(10_000)}" for _ in range(25)]
    return " ".join(["Considere"] + relleno[:12] + palabras + relleno[12:])


def _preparar(tmp_path: Path) -> Path:
    base = tmp_path / "trabajo" / "f"
    base.mkdir(parents=True)
    items = []
    for t in range(6):  # 6 tareas × 8 ejercicios de temas variados: la nula
        for e in range(8):
            items.append(Item(f"T{t}:{e}", f"T{t}", "tarea", str(e), _texto_tema(e, t + 1)))
    literal = items[5].texto  # copia literal de T0:5
    items.append(Item("P1_2026-01-01:Q1", "P1_2026-01-01", "examen", "1", literal))
    items.append(
        Item("P1_2026-01-01:Q2", "P1_2026-01-01", "examen", "2", _texto_tema(3, 99))
    )
    escribir_jsonl(base / "03_items.jsonl", items)
    return tmp_path / "trabajo"


def test_fusion_detecta_la_copia_literal_y_controla_el_fdr(tmp_path: Path):
    raiz = _preparar(tmp_path)
    res = calcular_fusion("f", raiz_trabajo=raiz, usar_sympy=False)
    q1 = res["preguntas_examen"]["P1_2026-01-01:Q1"]
    assert q1["significativos"], "la copia literal debe ser significativa"
    top = q1["significativos"][0]
    assert top["id"] == "T0:5" and top["q_bh"] <= res["alfa_fdr"]
    assert top["minhash"]["jaccard"] == 1.0 and "error_estandar" in top["minhash"]
    assert top["tfidf"] > 0.99
    # La pregunta nueva sobre el mismo tema (otro relleno) no es copia.
    q2 = res["preguntas_examen"]["P1_2026-01-01:Q2"]
    assert all(m["id"] != "T0:5" for m in q2["significativos"])
    assert res["n_significativos"] == sum(
        len(p["significativos"]) for p in res["preguntas_examen"].values()
    )
    assert res["minhash"] == {"permutaciones": 128, "k_shingle": 3, "semilla": 2026}
    assert res["n_nula"]["tfidf"] == 48 * 47 // 2
    guardado = json.loads((raiz / "f" / "04_similitud_fusion.json").read_text("utf-8"))
    assert guardado["preguntas_examen"] == res["preguntas_examen"]


def test_fusion_sin_copias_no_declara_nada(tmp_path: Path):
    base = tmp_path / "trabajo" / "n"
    base.mkdir(parents=True)
    items = [
        Item(f"T{t}:{e}", f"T{t}", "tarea", str(e), _texto_tema(e, t + 1))
        for t in range(6)
        for e in range(8)
    ]
    items += [
        Item(f"P1_2026-01-01:Q{q}", "P1_2026-01-01", "examen", str(q), _texto_tema(q, 50 + q))
        for q in range(1, 5)
    ]
    escribir_jsonl(base / "03_items.jsonl", items)
    res = calcular_fusion("n", raiz_trabajo=tmp_path / "trabajo", usar_sympy=False)
    assert res["n_hipotesis"] > 0 and res["n_significativos"] == 0
    assert all(not p["significativos"] for p in res["preguntas_examen"].values())


def test_fusion_reproducible(tmp_path: Path):
    raiz = _preparar(tmp_path)
    r1 = calcular_fusion("f", raiz_trabajo=raiz, usar_sympy=False)
    b1 = (raiz / "f" / "04_similitud_fusion.json").read_bytes()
    r2 = calcular_fusion("f", raiz_trabajo=raiz, usar_sympy=False)
    assert r1 == r2 and b1 == (raiz / "f" / "04_similitud_fusion.json").read_bytes()


def test_fusion_sin_examenes_avisa(tmp_path: Path):
    base = tmp_path / "trabajo" / "v"
    base.mkdir(parents=True)
    escribir_jsonl(base / "03_items.jsonl", [Item("T1:1", "T1", "tarea", "1", "Texto de tarea.")])
    res = calcular_fusion("v", raiz_trabajo=tmp_path / "trabajo", usar_sympy=False)
    assert res["n_hipotesis"] == 0 and "aviso" in res


def test_similitud_con_fusion_no_cambia_04_similitud(
    mini_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
):
    from analisis_profesor.segmentacion import segmentar_carpeta

    monkeypatch.chdir(tmp_path)
    shutil.copytree(mini_dir, tmp_path / "trabajo" / "mini")
    segmentar_carpeta("mini", raiz_trabajo=tmp_path / "trabajo")
    ruta = tmp_path / "trabajo" / "mini" / "04_similitud.json"
    assert main(["similitud", "mini"]) == 0
    sin = ruta.read_bytes()
    assert not (ruta.parent / "04_similitud_fusion.json").exists()
    assert main(["similitud", "mini", "--fusion"]) == 0
    assert ruta.read_bytes() == sin
    assert (ruta.parent / "04_similitud_fusion.json").is_file()
    assert "Fusión TF-IDF + MinHash" in capsys.readouterr().out
