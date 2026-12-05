from pathlib import Path

from analisis_profesor.armado import armar_simulacros
from analisis_profesor.banco import EjercicioBanco, escribir_banco, verificar_banco
from analisis_profesor.config import leer_config_materia
from analisis_profesor.dificultad import calcular_dificultad
from analisis_profesor.esquemas import Etiqueta, Item, escribir_jsonl
from analisis_profesor.etiquetas import escribir_etiquetas
from analisis_profesor.modelo import calcular_modelo

RAIZ = Path(__file__).resolve().parents[1]


def test_asignar_puntos_examen_reglas():
    from analisis_profesor.armado import asignar_puntos_examen

    # 1. Medianas directas que ya suman total_molde=100
    pts = asignar_puntos_examen(
        ["A", "B", "C", "D"],
        mediana_por_arquetipo={"A": 20.0, "B": 20.0, "C": 30.0, "D": 30.0},
        total_molde=100.0,
    )
    assert pts == [20.0, 20.0, 30.0, 30.0]

    # 2. Reescalado proporcional al total del molde
    pts_reesc = asignar_puntos_examen(
        ["A", "B", "C", "D"],
        mediana_por_arquetipo={"A": 20.0, "B": 20.0, "C": 25.0, "D": 25.0},
        total_molde=100.0,
    )
    assert round(sum(pts_reesc), 2) == 100.0
    assert pts_reesc[0] == pts_reesc[1]
    assert pts_reesc[2] == pts_reesc[3]
    assert round(pts_reesc[2] / pts_reesc[0], 3) == 1.25

    # 3. Mezcla: las preguntas sin dato se reparten por igual y conservan proporción en las con dato
    pts_mix = asignar_puntos_examen(
        ["A", "B", "C", "D"],
        mediana_por_arquetipo={"A": 10.0, "B": 30.0},
        total_molde=100.0,
    )
    assert pts_mix == [12.5, 37.5, 25.0, 25.0]
    assert round(sum(pts_mix), 2) == 100.0

    # 4. Con restricciones.puntos + medianas + sin dato
    pts_rest = asignar_puntos_examen(
        ["T", "A", "B", "C"],
        restricciones_puntos={"T": 20.0},
        mediana_por_arquetipo={"A": 20.0, "B": 30.0},
        total_molde=100.0,
    )
    assert pts_rest[0] == 20.0
    assert round(sum(pts_rest), 2) == 100.0
    assert round(pts_rest[2] / pts_rest[1], 3) == 1.5

    # 5. Sin datos ni restricciones: reparte 10.0 por igual
    pts_def = asignar_puntos_examen(["A", "B", "C", "D"])
    assert pts_def == [2.5, 2.5, 2.5, 2.5]


def _armar_curso_con_puntos(
    tmp_path: Path,
    nombre_dir: str,
    toml_txt: str,
    moldes_preguntas: dict[str, list[tuple[str, float]]],
    arqs_banco: list[str],
) -> Path:
    raiz = tmp_path / f"trab_{nombre_dir}"
    carpeta = raiz / nombre_dir
    carpeta.mkdir(parents=True)
    (carpeta / "materia.toml").write_text(toml_txt, encoding="utf-8")

    cfg = leer_config_materia(carpeta)
    rasgos_cfg = cfg["rasgos"]
    rasgos_base = {r: base for r, (_w, base, _mx) in rasgos_cfg.items()}

    items: list[Item] = []
    etiquetas: list[Etiqueta] = []
    for k in arqs_banco:
        for i in (1, 2):
            iid = f"B1:{k}{i}"
            items.append(
                Item(id=iid, documento_id="B1", tipo_doc="tarea", numero=f"{k}{i}", texto=f"T {k}")
            )
            etiquetas.append(Etiqueta(item_id=iid, arquetipo=k, rasgos=dict(rasgos_base)))

    niveles = ("casi copia", "adaptación", "nueva")
    idx_niv = 0
    for doc_id, lista in moldes_preguntas.items():
        for q_idx, (k, pts_max) in enumerate(lista, 1):
            qid = f"{doc_id}:Q{q_idx}"
            items.append(
                Item(
                    id=qid,
                    documento_id=doc_id,
                    tipo_doc="examen",
                    numero=str(q_idx),
                    texto=f"Pregunta {qid}",
                    puntos_max=pts_max,
                )
            )
            etiquetas.append(
                Etiqueta(
                    item_id=qid,
                    arquetipo=k,
                    fuente=f"B1:{k}1",
                    nivel=niveles[idx_niv % 3],
                    rasgos=dict(rasgos_base),
                )
            )
            idx_niv += 1

    escribir_jsonl(carpeta / "03_items.jsonl", items)
    escribir_etiquetas(carpeta / "05_etiquetas.csv", etiquetas, rasgos_cfg)

    ejercicios: list[EjercicioBanco] = []
    for k in arqs_banco:
        for idx, niv in enumerate(niveles, 1):
            for rep in (1, 2):
                ejercicios.append(
                    EjercicioBanco(
                        id=f"E-{k}-{idx}-{rep}",
                        arquetipo=k,
                        nivel=niv,
                        familia=f"fam-{k}-{idx}-{rep}",
                        rasgos=dict(rasgos_base),
                        enunciado=f"Enunciado {k} {niv} {rep}.",
                        solucion=f"Solución {k} {niv} {rep}.",
                        verificacion="assert True",
                    )
                )
    escribir_banco(ejercicios, carpeta / "08_banco.md")
    return raiz


def test_puntos_sd2_4x25_y_estmat_T20_total_100(tmp_path: Path):
    # (a) SD-II con puntos_por_pregunta vacío y moldes 4 x 2.5 -> simulacros 4 x 2.5
    sd2_toml = "\n".join(
        [
            'id = "sd2"',
            'nombre = "Sistemas Dinámicos II"',
            'profesor = "SD-II"',
            'semestre = "2026-II"',
            "",
            "[objetivo]",
            'parcial = "P3"',
            'molde = ["P2_2020-04-29", "P2_2026-05-04"]',
            "",
            "[formato]",
            'preguntas = { "4" = 1.0 }',
            "minutos = [75, 100]",
            "puntos_por_pregunta = []",
            "",
            "[arquetipos]",
            'A = ["Potencial", 25]',
            'B = ["Bifurcación escalar", 25]',
            'C = ["Bifurcación plana", 30]',
            'D = ["Polares sin parámetro", 25]',
            'E = ["Polares con parámetro", 30]',
            'F = ["Órbitas periódicas", 20]',
            'G = ["Conjuntos límite", 15]',
            'H = ["Poincaré-Bendixson", 15]',
            'I = ["Existencia y unicidad", 20]',
            'J = ["Lyapunov", 20]',
            "",
        ]
    )
    arqs_sd2 = list("ABCDEFGHIJ")
    moldes_sd2 = {
        "P2_2020-04-29": [("A", 2.5), ("B", 2.5), ("D", 2.5), ("G", 2.5)],
        "P2_2026-05-04": [("A", 2.5), ("B", 2.5), ("E", 2.5), ("G", 2.5)],
    }
    raiz_sd2 = _armar_curso_con_puntos(tmp_path, "sd2", sd2_toml, moldes_sd2, arqs_sd2)
    calcular_dificultad("sd2", raiz_trabajo=raiz_sd2, semilla=2026)
    mod_sd2 = calcular_modelo(
        "sd2", raiz_trabajo=raiz_sd2, semilla=2026, n_simulaciones=500, n_rejilla=50, n_sorteos=5
    )
    assert mod_sd2["parametros_derivados"]["puntos_molde"]["total"] == 10.0
    verificar_banco("sd2", raiz_trabajo=raiz_sd2, timeout_s=10.0)
    sim_sd2 = armar_simulacros(
        "sd2", raiz_trabajo=raiz_sd2, n_simulacros=5, semilla=2026, compilar_pdf=False
    )
    for ex in sim_sd2["examenes"]:
        assert [q["puntos"] for q in ex["preguntas"]] == [2.5, 2.5, 2.5, 2.5]
        assert ex["puntos_total"] == 10.0

    # (b) estmat con T=20 fijo, moldes total=100, medianas heterogéneas y K sin dato en moldes
    est_toml = (RAIZ / "materias" / "estmat" / "materia.toml").read_text(encoding="utf-8")
    arqs_est = ["T", "A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K"]
    moldes_est = {
        "P1_2022": [("T", 20.0), ("A", 15.0), ("B", 20.0), ("C", 25.0), ("D", 20.0)],
        "P1_2023": [("T", 20.0), ("A", 15.0), ("E", 30.0), ("H", 15.0), ("F", 20.0)],
        "P1_2025": [("T", 20.0), ("C", 25.0), ("D", 20.0), ("I", 20.0), ("G", 15.0)],
        "P1_2026": [("T", 20.0), ("E", 30.0), ("J", 25.0), ("F", 25.0)],
        "P2_2025": [("T", 20.0), ("G", 15.0), ("H", 15.0), ("I", 25.0), ("A", 25.0)],
        "P2_2026": [("T", 20.0), ("E", 30.0), ("J", 25.0), ("H", 15.0), ("B", 10.0)],
    }
    raiz_est = _armar_curso_con_puntos(tmp_path, "estmat", est_toml, moldes_est, arqs_est)
    calcular_dificultad("estmat", raiz_trabajo=raiz_est, semilla=2026)
    mod_est = calcular_modelo(
        "estmat", raiz_trabajo=raiz_est, semilla=2026, n_simulaciones=500, n_rejilla=50, n_sorteos=5
    )
    pts_info = mod_est["parametros_derivados"]["puntos_molde"]
    assert pts_info["total"] == 100.0
    assert pts_info["por_arquetipo"]["T"] == 20.0
    assert pts_info["por_arquetipo"]["E"] == 30.0
    assert "K" not in pts_info["por_arquetipo"]

    verificar_banco("estmat", raiz_trabajo=raiz_est, timeout_s=10.0)
    sim_est = armar_simulacros(
        "estmat", raiz_trabajo=raiz_est, n_simulacros=5, semilla=2026, compilar_pdf=False
    )
    for ex in sim_est["examenes"]:
        pts_t = [q["puntos"] for q in ex["preguntas"] if q["arq"] == "T"]
        assert pts_t == [20.0]
        assert ex["puntos_total"] == 100.0
        assert round(sum(q["puntos"] for q in ex["preguntas"]), 2) == 100.0
        por_q = {q["arq"]: q["puntos"] for q in ex["preguntas"]}
        if "E" in por_q and "H" in por_q:
            assert por_q["E"] > por_q["H"]

    md_sim = (raiz_est / "estmat" / "entregables" / "SIMULACROS.md").read_text(encoding="utf-8")
    assert "(20 puntos)" in md_sim


def test_r32_mayor_residuo_y_multiplos_de_5_y_enteros(tmp_path: Path):
    from analisis_profesor.armado import asignar_puntos_examen

    # 1. Paso=1 (enteros) por método del mayor residuo conserva total
    pts_int = asignar_puntos_examen(
        ["A", "B", "C", "D"],
        mediana_por_arquetipo={"A": 10.0, "B": 30.0},
        total_molde=100.0,
        paso=1.0,
    )
    assert pts_int == [13.0, 37.0, 25.0, 25.0]
    assert sum(pts_int) == 100.0

    # 2. Paso=5 (múltiplos de 5): 80 repartidos proporcionalmente a [30, 15, 15, 10]
    #    crudos = [34.2857, 17.1429, 17.1429, 11.4286] -> [35, 20, 15, 10]
    pts_m5 = asignar_puntos_examen(
        ["T", "E", "A", "H", "K"],
        restricciones_puntos={"T": 20.0},
        mediana_por_arquetipo={"E": 30.0, "A": 15.0, "H": 15.0, "K": 10.0},
        total_molde=100.0,
        paso=5.0,
    )
    assert pts_m5 == [20.0, 35.0, 20.0, 15.0, 10.0]
    assert sum(pts_m5) == 100.0

    # 3. Armado de estmat con proporciones no exactas (antes daba decimales tipo 34.29, 17.14)
    est_toml = (RAIZ / "materias" / "estmat" / "materia.toml").read_text(encoding="utf-8")
    arqs_est = ["T", "A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K"]
    moldes_m5 = {
        "P1_2022": [("T", 20.0), ("A", 15.0), ("B", 20.0), ("C", 25.0), ("D", 20.0)],
        "P1_2023": [("T", 20.0), ("A", 15.0), ("E", 30.0), ("H", 15.0), ("F", 20.0)],
        "P1_2025": [("T", 20.0), ("C", 25.0), ("D", 20.0), ("I", 20.0), ("G", 15.0)],
        "P1_2026": [("T", 20.0), ("E", 30.0), ("J", 25.0), ("F", 25.0)],
        "P2_2025": [("T", 20.0), ("G", 15.0), ("H", 15.0), ("I", 25.0), ("A", 25.0)],
        "P2_2026": [("T", 20.0), ("E", 30.0), ("J", 25.0), ("H", 15.0), ("B", 10.0)],
        "Final_2023": [
            ("T", 20.0),
            ("A", 15.0),
            ("E", 25.0),
            ("G", 15.0),
            ("H", 15.0),
            ("K", 10.0),
        ],
    }
    raiz_est = _armar_curso_con_puntos(tmp_path, "estmat_m5", est_toml, moldes_m5, arqs_est)
    calcular_dificultad("estmat_m5", raiz_trabajo=raiz_est, semilla=2026)
    mod = calcular_modelo(
        "estmat_m5",
        raiz_trabajo=raiz_est,
        semilla=2026,
        n_simulaciones=500,
        n_rejilla=50,
        n_sorteos=5,
    )
    assert mod["parametros_derivados"]["puntos_molde"]["todos_enteros"] is True
    assert mod["parametros_derivados"]["puntos_molde"]["todos_multiplos_5"] is True
    verificar_banco("estmat_m5", raiz_trabajo=raiz_est, timeout_s=10.0)
    sim_m5 = armar_simulacros(
        "estmat_m5", raiz_trabajo=raiz_est, n_simulacros=5, semilla=2026, compilar_pdf=False
    )
    for ex in sim_m5["examenes"]:
        assert ex["puntos_total"] == 100.0
        assert [q["puntos"] for q in ex["preguntas"] if q["arq"] == "T"] == [20.0]
        for q in ex["preguntas"]:
            assert float(q["puntos"]).is_integer()
            assert int(round(q["puntos"])) % 5 == 0

    # 4. Molde con enteros no múltiplos de 5 -> reparte enteros (sin decimales), total=100, T=20
    moldes_int = {
        "P1_2022": [("T", 20.0), ("A", 18.0), ("B", 22.0), ("C", 23.0), ("D", 17.0)],
        "P1_2023": [("T", 20.0), ("E", 27.0), ("F", 18.0), ("G", 19.0), ("H", 16.0)],
    }
    est_int_toml = est_toml.replace(
        '["Final_2023", "P1_2022", "P1_2023", "P1_2025", "P1_2026", "P2_2025", "P2_2026"]',
        '["P1_2022", "P1_2023"]',
    )
    raiz_int = _armar_curso_con_puntos(tmp_path, "estmat_int", est_int_toml, moldes_int, arqs_est)
    calcular_dificultad("estmat_int", raiz_trabajo=raiz_int, semilla=2026)
    mod_int = calcular_modelo(
        "estmat_int",
        raiz_trabajo=raiz_int,
        semilla=2026,
        n_simulaciones=500,
        n_rejilla=50,
        n_sorteos=5,
    )
    assert mod_int["parametros_derivados"]["puntos_molde"]["todos_enteros"] is True
    assert mod_int["parametros_derivados"]["puntos_molde"]["todos_multiplos_5"] is False
    verificar_banco("estmat_int", raiz_trabajo=raiz_int, timeout_s=10.0)
    sim_int = armar_simulacros(
        "estmat_int", raiz_trabajo=raiz_int, n_simulacros=5, semilla=2026, compilar_pdf=False
    )
    for ex in sim_int["examenes"]:
        assert ex["puntos_total"] == 100.0
        assert [q["puntos"] for q in ex["preguntas"] if q["arq"] == "T"] == [20.0]
        assert all(float(q["puntos"]).is_integer() for q in ex["preguntas"])
