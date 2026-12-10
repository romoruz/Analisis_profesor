import json
import shutil
from pathlib import Path

import pytest

from analisis_profesor.chequeo_predictivo import (
    chequeo_predictivo,
    percentil_medio,
    simular_fracciones_nivel,
)

NIVELES = {"casi copia": 0.2, "adaptación": 0.3, "nueva": 0.5}


def test_percentil_medio_valores_conocidos():
    muestra = [1.0, 2.0, 3.0, 4.0, 5.0]
    assert percentil_medio(muestra, 3.0) == pytest.approx(50.0)  # (2 + 0.5) / 5
    assert percentil_medio(muestra, 0.0) == 0.0
    assert percentil_medio(muestra, 6.0) == 100.0
    assert percentil_medio(muestra, 5.0) == pytest.approx(90.0)  # (4 + 0.5) / 5
    # Empates: constante = percentil 50.
    assert percentil_medio([4.0] * 10, 4.0) == pytest.approx(50.0)
    with pytest.raises(ValueError):
        percentil_medio([], 1.0)


def test_chequeo_avisa_cuando_el_examen_observado_cae_fuera_de_5_95():
    sim = [["A", "B", "C", "D"]] * 150 + [["A", "B", "C", "D", "E"]] * 50  # q: 75 % 4, 25 % 5
    minutos = {k: 20.0 for k in "ABCDE"}
    niv_ok = {"casi copia": 1, "adaptación": 1, "nueva": 2}
    niv_largo = {"casi copia": 0, "adaptación": 0, "nueva": 7}
    observados = {
        "P1_ok": {"q": 4, "minutos": 80.0, "niveles": niv_ok},
        "P1_largo": {"q": 7, "minutos": 200.0, "niveles": niv_largo},
    }
    res = chequeo_predictivo(sim, minutos, observados, NIVELES, semilla=1)
    assert res["n_simulaciones"] == 200

    # q = 4 con 75 % de simulados en 4: percentil = (0 + 0.5 * 150) / 200 * 100 = 37.5.
    assert res["examenes"]["P1_ok"]["q"]["percentil"] == pytest.approx(37.5)
    assert res["examenes"]["P1_ok"]["q"]["n"] == 200
    assert res["examenes"]["P1_ok"]["minutos"]["percentil"] == pytest.approx(37.5)
    assert not any(m["fuera_5_95"] for m in [res["examenes"]["P1_ok"]["q"]])

    largo = res["examenes"]["P1_largo"]
    assert largo["q"]["percentil"] == 100.0 and largo["q"]["fuera_5_95"]
    assert largo["minutos"]["percentil"] == 100.0
    # Examen con 100 % "nueva": la fracción máxima posible en 7 preguntas es rara con p = 0.5.
    assert largo["niveles"]["nueva"]["fuera_5_95"]
    assert any("P1_largo" in a and "número de preguntas" in a for a in res["avisos"])
    assert any("P1_largo" in a and "minutos" in a for a in res["avisos"])
    assert not any(a.startswith("P1_ok") and "preguntas" in a for a in res["avisos"])
    assert "nota" in res


def test_fracciones_nivel_son_reproducibles_y_cercanas_a_la_probabilidad():
    longitudes = [4] * 3000
    f1 = simular_fracciones_nivel(longitudes, NIVELES, 7)
    f2 = simular_fracciones_nivel(longitudes, NIVELES, 7)
    assert f1 == f2
    for nv, p in NIVELES.items():
        media = sum(f1[nv]) / len(f1[nv])
        assert abs(media - p) < 0.02  # error MC de la media ≈ 0.007
    assert all(
        sum(f1[nv][i] for nv in NIVELES) == pytest.approx(1.0) for i in range(len(longitudes))
    )


def test_4_5_07_modelo_reporta_percentiles_por_molde_con_n(mini_dir: Path, tmp_path: Path):
    from analisis_profesor.modelo import calcular_modelo

    raiz = tmp_path / "trabajo"
    shutil.copytree(mini_dir, raiz / "mini")
    res = calcular_modelo(
        "mini",
        raiz_trabajo=raiz,
        semilla=2026,
        n_simulaciones=1500,
        n_rejilla=40,
        n_sorteos=2,
        fecha_prediccion="2026-01-01",
    )
    en_disco = json.loads((raiz / "mini" / "07_modelo.json").read_text(encoding="utf-8"))
    chq = en_disco["chequeo_predictivo"]
    assert chq == json.loads(json.dumps(res["chequeo_predictivo"]))
    assert chq["n_simulaciones"] == 1500
    assert set(chq["examenes"]) == {"P1_2025-04-10", "P1_2026-04-15"}
    for fila in chq["examenes"].values():
        assert fila["q"]["n"] == 1500 and fila["minutos"]["n"] == 1500
        assert set(fila["niveles"]) == {"casi copia", "adaptación", "nueva"}
        for med in (fila["q"], fila["minutos"], *fila["niveles"].values()):
            assert 0.0 <= med["percentil"] <= 100.0
            assert med["fuera_5_95"] == (not 5.0 <= med["percentil"] <= 95.0)
    # Los avisos del chequeo no se mezclan con los de ventana/aceptación de `avisos_modelo`.
    assert all(a not in en_disco["avisos_modelo"] for a in chq["avisos"])

    # Reproducible: misma semilla y fecha, mismo JSON.
    texto1 = (raiz / "mini" / "07_modelo.json").read_text(encoding="utf-8")
    calcular_modelo(
        "mini",
        raiz_trabajo=raiz,
        semilla=2026,
        n_simulaciones=1500,
        n_rejilla=40,
        n_sorteos=2,
        fecha_prediccion="2026-01-01",
    )
    assert (raiz / "mini" / "07_modelo.json").read_text(encoding="utf-8") == texto1


def test_4_5_percentiles_de_minutos_coinciden_con_calculo_directo():
    """Referencia independiente: percentil de minutos recontado a mano sobre los simulados."""
    from analisis_profesor.modelo import corre

    letras = "ABCDEF"
    cfg = {
        "arquetipos": {k: (f"T{k}", 10.0 * (i + 1)) for i, k in enumerate(letras)},
        "material": dict.fromkeys(letras, 1.0),
        "molde": {},
        "pi_molde": (1, 1),
        "rotacion": [],
        "rho": 0.6,
        "N": {3: 0.5, 4: 0.5},
        "ventana": (30, 160),
        "beta": 6,
        "suavizado": 1.0,
    }
    out = corre(cfg, R=800, R_rejilla=0, semilla=3, malla=None, devolver_examenes=True)
    sim = out["_examenes"]
    assert len(sim) == 800
    mins = [sum(cfg["arquetipos"][k][1] for k in e) for e in sim]
    obs = 90.0
    esperado = 100.0 * (sum(m < obs for m in mins) + 0.5 * sum(m == obs for m in mins)) / 800
    res = chequeo_predictivo(
        sim,
        {k: v[1] for k, v in cfg["arquetipos"].items()},
        {"X": {"q": 4, "minutos": obs, "niveles": {}}},
        NIVELES,
        semilla=1,
    )
    assert res["examenes"]["X"]["minutos"]["percentil"] == pytest.approx(esperado, abs=0.05)
    qs = [len(e) for e in sim]
    esperado_q = 100.0 * (sum(q < 4 for q in qs) + 0.5 * sum(q == 4 for q in qs)) / 800
    assert res["examenes"]["X"]["q"]["percentil"] == pytest.approx(esperado_q, abs=0.05)
