import shutil
from pathlib import Path

import pytest

from analisis_profesor.cli import main
from analisis_profesor.config import leer_config_materia
from analisis_profesor.dificultad import calcular_dificultad
from analisis_profesor.esquemas import Etiqueta
from analisis_profesor.estadistica import intervalo_jeffreys
from analisis_profesor.etiquetas import escribir_etiquetas
from analisis_profesor.modelo import calcular_modelo

RAIZ = Path(__file__).resolve().parents[1]


def test_plan_tres_arquetipos_calculado_a_mano():
    from analisis_profesor.plan import calcular_plan_desde_examenes

    arquetipos = {
        "A": ("Tema A", 30.0),
        "B": ("Tema B", 30.0),
        "C": ("Tema C", 30.0),
    }
    examenes = [
        ["A", "B"],
        ["A", "C"],
        ["A", "B"],
        ["B", "C"],
    ]
    dificultad_media = {"A": 6.0, "B": 2.0, "C": 4.0}
    horas_cfg = {"C": 1.0}  # A=1+6/2=4.0 h, B=1+2/2=2.0 h, C=1.0 h

    plan = calcular_plan_desde_examenes(
        examenes,
        arquetipos=arquetipos,
        dificultad_por_arquetipo=dificultad_media,
        horas_config=horas_cfg,
        total_molde=10.0,
    )

    assert plan["n_simulaciones"] == 4
    assert plan["total_puntos_esperados"] == 10.0
    assert plan["horas_totales"] == 7.0

    filas = plan["filas"]
    assert [f["arquetipo"] for f in filas] == ["C", "B", "A"]
    assert [f["orden"] for f in filas] == [1, 2, 3]
    assert [f["horas"] for f in filas] == [1.0, 2.0, 4.0]
    assert [f["horas_acumuladas"] for f in filas] == [1.0, 3.0, 7.0]
    assert [f["origen_horas"] for f in filas] == ["materia.toml", "defecto", "defecto"]
    assert [f["puntos_esperados"] for f in filas] == [2.5, 3.8, 3.8]
    assert [f["puntos_por_hora"] for f in filas] == [2.5, 1.875, 0.9375]
    assert [f["pct_puntos_acumulado"] for f in filas] == [25.0, 62.5, 100.0]
    assert [f["p_al_menos_50_pct"] for f in filas] == [0.5, 1.0, 1.0]

    plan_py = calcular_plan_desde_examenes(
        examenes,
        arquetipos=arquetipos,
        dificultad_por_arquetipo=dificultad_media,
        horas_config=horas_cfg,
        total_molde=10.0,
        usar_scipy=False,
    )
    assert plan == plan_py

    ic_c = [round(v, 4) for v in intervalo_jeffreys(2, 4, nivel=0.90)["ic"]]
    assert filas[0]["ic_p_al_menos_50_pct"] == ic_c
    assert filas[-1]["pct_puntos_acumulado"] == 100.0
    assert all(
        filas[i]["pct_puntos_acumulado"] <= filas[i + 1]["pct_puntos_acumulado"]
        for i in range(len(filas) - 1)
    )


def test_plan_mini_end_to_end_cli_y_reproducible(
    mini_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
):
    from analisis_profesor.plan import calcular_plan

    raiz = tmp_path / "trabajo"
    carpeta = raiz / "mini"
    shutil.copytree(mini_dir, carpeta)

    calcular_dificultad("mini", raiz_trabajo=raiz, semilla=2026)
    calcular_modelo(
        "mini",
        raiz_trabajo=raiz,
        semilla=2026,
        n_simulaciones=400,
        n_rejilla=40,
        n_sorteos=5,
    )

    p_np = calcular_plan("mini", raiz_trabajo=raiz, usar_numpy=True)
    txt_1 = (carpeta / "11_plan.json").read_text(encoding="utf-8")
    calcular_plan("mini", raiz_trabajo=raiz, usar_numpy=True)
    txt_2 = (carpeta / "11_plan.json").read_text(encoding="utf-8")
    assert txt_1 == txt_2

    p_py = calcular_plan("mini", raiz_trabajo=raiz, usar_numpy=False)
    txt_py_1 = (carpeta / "11_plan.json").read_text(encoding="utf-8")
    calcular_plan("mini", raiz_trabajo=raiz, usar_numpy=False, usar_scipy=False)
    txt_py_2 = (carpeta / "11_plan.json").read_text(encoding="utf-8")
    assert txt_py_1 == txt_py_2

    assert p_np["n_simulaciones"] == 400
    assert p_np["exploratorio"] is True
    assert "07_modelo.json" in p_np["procedencia"]["entradas_sha256"]

    for plan_res in (p_np, p_py):
        filas = plan_res["filas"]
        assert len(filas) == 6
        assert filas[-1]["pct_puntos_acumulado"] == 100.0
        assert filas[-1]["p_al_menos_50_pct"] == 1.0
        for i in range(len(filas) - 1):
            assert filas[i]["puntos_por_hora"] >= filas[i + 1]["puntos_por_hora"]
            assert filas[i]["pct_puntos_acumulado"] <= filas[i + 1]["pct_puntos_acumulado"]
            assert filas[i]["p_al_menos_50_pct"] <= filas[i + 1]["p_al_menos_50_pct"]

    monkeypatch.chdir(tmp_path)
    assert main(["plan", "mini"]) == 0
    salida = capsys.readouterr().out
    assert "11_plan.json" in salida


def test_plan_sin_etiquetas_usa_parametros_derivados_y_horas_toml(
    mini_dir: Path, tmp_path: Path
):
    from analisis_profesor.plan import calcular_plan

    raiz = tmp_path / "trabajo"
    carpeta = raiz / "mini"
    shutil.copytree(mini_dir, carpeta)
    ruta_toml = carpeta / "materia.toml"
    ruta_toml.write_text(
        ruta_toml.read_text(encoding="utf-8") + "\n[horas_estudio]\nA = 1.5\n",
        encoding="utf-8",
    )
    cfg = leer_config_materia(carpeta)
    assert cfg["horas_estudio"] == {"A": 1.5}

    calcular_dificultad("mini", raiz_trabajo=raiz, semilla=2026)
    calcular_modelo(
        "mini",
        raiz_trabajo=raiz,
        semilla=2026,
        n_simulaciones=300,
        n_rejilla=30,
        n_sorteos=3,
    )
    (carpeta / "05_etiquetas.csv").unlink()

    plan = calcular_plan("mini", raiz_trabajo=raiz)
    por_arq = {f["arquetipo"]: f for f in plan["filas"]}
    assert por_arq["A"]["horas"] == 1.5
    assert por_arq["A"]["origen_horas"] == "materia.toml"
    assert plan["filas"][-1]["pct_puntos_acumulado"] == 100.0

    ruta_toml.write_text(
        ruta_toml.read_text(encoding="utf-8").replace("A = 1.5", "A = 0"),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="horas_estudio"):
        leer_config_materia(carpeta)

    from analisis_profesor.plan import calcular_plan_desde_examenes

    with pytest.raises(ValueError, match="horas_estudio"):
        calcular_plan_desde_examenes(
            [["A", "B"]],
            arquetipos={"A": ("A", 20.0), "B": ("B", 20.0)},
            horas_config={"ZZ": 2.0},
        )


def test_plan_estmat_con_restricciones_y_puntos(tmp_path: Path):
    from analisis_profesor.plan import calcular_plan

    raiz = tmp_path / "trabajo"
    carpeta = raiz / "estmat"
    carpeta.mkdir(parents=True)
    shutil.copy2(RAIZ / "materias" / "estmat" / "materia.toml", carpeta / "materia.toml")

    cfg = leer_config_materia(carpeta)
    rasgos_cfg = cfg["rasgos"]
    base_vals = {r: b for r, (_w, b, _mx) in rasgos_cfg.items()}
    arqs = list(cfg["arquetipos"])

    etiquetas: list[Etiqueta] = []
    for k in arqs:
        etiquetas.append(Etiqueta(item_id=f"B1:{k}1", arquetipo=k, rasgos=dict(base_vals)))

    moldes = {
        "P1_2022": ["T", "A", "B", "C", "D"],
        "P1_2023": ["T", "A", "C", "E", "H"],
        "P1_2025": ["T", "B", "D", "F", "I"],
        "P1_2026": ["T", "C", "E", "G", "J"],
        "P2_2025": ["T", "F", "G", "H", "K"],
        "P2_2026": ["T", "E", "F", "I", "K", "A"],
    }
    for doc_id, lista_k in moldes.items():
        for q_idx, k in enumerate(lista_k, 1):
            etiquetas.append(
                Etiqueta(
                    item_id=f"{doc_id}:Q{q_idx}",
                    arquetipo=k,
                    fuente=f"B1:{k}1",
                    nivel="casi copia",
                    puntos=20.0 if k == "T" else 16.0,
                    rasgos=dict(base_vals),
                )
            )
    escribir_etiquetas(carpeta / "05_etiquetas.csv", etiquetas, rasgos_cfg)

    calcular_dificultad("estmat", raiz_trabajo=raiz, semilla=2026)
    calcular_modelo(
        "estmat",
        raiz_trabajo=raiz,
        semilla=2026,
        n_simulaciones=400,
        n_rejilla=40,
        n_sorteos=5,
    )
    plan = calcular_plan("estmat", raiz_trabajo=raiz)
    assert plan["total_puntos_esperados"] == 100.0
    por_arq = {f["arquetipo"]: f for f in plan["filas"]}
    assert por_arq["T"]["puntos_esperados"] == 20.0
    assert plan["filas"][-1]["pct_puntos_acumulado"] == 100.0


def test_plan_puntos_total_toml_y_ponderar_desempeno(
    mini_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from analisis_profesor.plan import calcular_plan

    raiz = tmp_path / "trabajo"
    carpeta = raiz / "mini"
    shutil.copytree(mini_dir, carpeta)
    ruta_toml = carpeta / "materia.toml"
    ruta_toml.write_text(
        ruta_toml.read_text(encoding="utf-8").replace(
            "puntos_por_pregunta = [2.5, 2.5, 2.5, 2.5]",
            "puntos_por_pregunta = []\npuntos_total = 100",
        ),
        encoding="utf-8",
    )

    calcular_dificultad("mini", raiz_trabajo=raiz, semilla=2026)
    calcular_modelo(
        "mini",
        raiz_trabajo=raiz,
        semilla=2026,
        n_simulaciones=300,
        n_rejilla=30,
        n_sorteos=3,
    )

    plan_base = calcular_plan("mini", raiz_trabajo=raiz)
    assert plan_base["total_puntos_esperados"] == 100.0
    assert plan_base["ponderado_por_desempeno"] is False

    # F perdió 80% (2.0/2.5) en mini y D perdió 0%, así que F sube su peso efectivo (1 + 0.8 = 1.8)
    plan_pond = calcular_plan("mini", raiz_trabajo=raiz, ponderar_desempeno=True)
    assert plan_pond["ponderado_por_desempeno"] is True
    base_f = next(f for f in plan_base["filas"] if f["arquetipo"] == "F")
    pond_f = next(f for f in plan_pond["filas"] if f["arquetipo"] == "F")
    assert pond_f["puntos_esperados"] > base_f["puntos_esperados"]

    monkeypatch.chdir(tmp_path)
    assert main(["plan", "mini", "--ponderar-desempeno"]) == 0
