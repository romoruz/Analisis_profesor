import json
from pathlib import Path

import pytest

from analisis_profesor.cli import main
from analisis_profesor.config import RASGOS_POR_DEFECTO
from analisis_profesor.esquemas import Etiqueta
from analisis_profesor.etiquetas import escribir_etiquetas

RAIZ = Path(__file__).resolve().parents[1]


def _crear_corrida_estmat(
    carpeta: Path,
    *,
    arquetipos: dict[str, str],
    unidades: dict[str, list[str]],
    p_base: dict[str, float],
    fuentes_examen: dict[str, tuple[str, str]],
) -> None:
    carpeta.mkdir(parents=True, exist_ok=True)
    lineas_toml = [
        'id = "estmat"',
        'nombre = "Estadística Matemática"',
        'semestre = "Otoño 2026"',
        "[objetivo]",
        'parcial = "final"',
        "[arquetipos]",
        *[f'{k} = ["{nom}", 30]' for k, nom in arquetipos.items()],
        "[unidades]",
        *[f"{u} = {json.dumps(lst)}" for u, lst in unidades.items()],
    ]
    (carpeta / "materia.toml").write_text("\n".join(lineas_toml) + "\n", encoding="utf-8")

    mod = {
        "semilla": 2026,
        "K": list(arquetipos),
        "p_base": p_base,
    }
    (carpeta / "07_modelo.json").write_text(json.dumps(mod), encoding="utf-8")

    arqs_keys = list(arquetipos)
    etiquetas: list[Etiqueta] = [Etiqueta(item_id="Bloque_3:14", arquetipo=arqs_keys[0])]
    for idx, (ex_id, (fuente, nivel)) in enumerate(sorted(fuentes_examen.items())):
        etiquetas.append(
            Etiqueta(
                item_id=ex_id,
                arquetipo=arqs_keys[idx % len(arqs_keys)],
                fuente=fuente,
                nivel=nivel,
                pasada=1,
            )
        )
    escribir_etiquetas(carpeta / "05_etiquetas.csv", etiquetas, RASGOS_POR_DEFECTO)


def test_consenso_estmat_6_unidades_32_examenes_y_cli(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
):
    from analisis_profesor.consenso import calcular_consenso

    pred = json.loads(
        (RAIZ / "predicciones" / "estmat" / "final_2026-12-01.json").read_text(encoding="utf-8")
    )
    # 32 IDs de examen históricos (p. ej. 6 parciales)
    examenes_docs = (
        ("P1_2022", 5),
        ("P1_2023", 5),
        ("P1_2025", 5),
        ("P1_2026", 5),
        ("P2_2025", 6),
        ("P2_2026", 6),
    )
    ids_32 = [f"{doc}:Q{q}" for doc, n_q in examenes_docs for q in range(1, n_q + 1)]
    assert len(ids_32) == 32

    fuentes_claude: dict[str, tuple[str, str]] = {}
    fuentes_gemini: dict[str, tuple[str, str]] = {}
    for i, eid in enumerate(ids_32):
        if i < 6:
            f_nom = f"Bloque_{i + 1}:1{i}"
            fuentes_claude[eid] = (f_nom, "casi copia")
            fuentes_gemini[eid] = (f_nom, "casi copia")
        elif i < 12:
            f_nom = f"T{i - 4}:2"
            fuentes_claude[eid] = (f_nom, "adaptación")
            fuentes_gemini[eid] = (f_nom, "adaptación")
        elif i < 16:
            fuentes_claude[eid] = ("T1:9", "adaptación")
            fuentes_gemini[eid] = ("T2:9", "adaptación")
        else:
            fuentes_claude[eid] = ("ninguna" if i % 2 == 0 else "", "nueva")
            fuentes_gemini[eid] = ("", "nueva")

    dir_cl = tmp_path / "estmat_claude"
    dir_ge = tmp_path / "estmat_gemini"
    _crear_corrida_estmat(
        dir_cl,
        arquetipos=pred["corridas"]["claude"]["arquetipos"],
        unidades=pred["mapa_unidades"]["claude"],
        p_base=pred["corridas"]["claude"]["p_base"],
        fuentes_examen=fuentes_claude,
    )
    _crear_corrida_estmat(
        dir_ge,
        arquetipos=pred["corridas"]["gemini"]["arquetipos"],
        unidades=pred["mapa_unidades"]["gemini"],
        p_base=pred["corridas"]["gemini"]["p_base"],
        fuentes_examen=fuentes_gemini,
    )

    res = calcular_consenso([dir_cl, dir_ge], semilla=2026, n_remuestras=200)
    assert res["n_corridas"] == 2
    assert res["n_ids_examen_comunes"] == 32

    esp_u = res["esperadas_por_unidad"]
    assert set(esp_u) == {
        "teoria",
        "muestreo_suficiencia",
        "estimacion_puntual",
        "cicr_rao_blackwell",
        "intervalos",
        "contraste",
    }
    assert esp_u["muestreo_suficiencia"]["diferencia"] == pytest.approx(0.026, abs=1e-3)
    assert esp_u["estimacion_puntual"]["diferencia"] == pytest.approx(0.047, abs=1e-3)
    assert esp_u["contraste"]["diferencia"] == pytest.approx(0.038, abs=1e-3)
    assert esp_u["intervalos"]["diferencia"] == pytest.approx(0.488, abs=1e-3)
    assert esp_u["contraste"]["promedio"] == pytest.approx(1.313, abs=1e-3)
    assert esp_u["contraste"]["rango"] == [1.294, 1.332]

    # Respaldo puro (usar_numpy=False) determinista coincide
    res_puro = calcular_consenso([dir_cl, dir_ge], semilla=2026, n_remuestras=200, usar_numpy=False)
    assert (
        res_puro["acuerdo_reciclaje"]["fuente"]["alfa"]
        == res["acuerdo_reciclaje"]["fuente"]["alfa"]
    )

    ac = res["acuerdo_reciclaje"]
    assert ac["n_ids_examen_comunes"] == 32
    assert ac["fuente"]["n_unidades"] == 32
    assert ac["nivel"]["n_unidades"] == 32
    assert 0.5 < ac["fuente"]["alfa"] < 1.0
    assert len(ac["fuente"]["ic"]) == 2
    assert ac["nivel"]["alfa"] == pytest.approx(1.0, abs=1e-4)

    assert res["n_pares_reciclaje_comunes"] == 12
    assert len(res["desacuerdos_reciclaje"]) == 4
    assert any("cota superior" in av.lower() and "sesgo" in av.lower() for av in res["avisos"])

    # CLI con salida explícita y verificación de reproducibilidad con semilla
    ruta_out = tmp_path / "salida" / "12_consenso.json"
    monkeypatch.chdir(tmp_path)
    assert (
        main(["consenso", str(dir_cl), str(dir_ge), "--salida", str(ruta_out), "--semilla", "2026"])
        == 0
    )
    salida = capsys.readouterr().out
    assert "cota superior" in salida.lower()
    assert ruta_out.is_file()


def test_consenso_tres_corridas_y_nombres_repetidos(tmp_path: Path):
    from analisis_profesor.consenso import calcular_consenso

    arqs = {"A": "Tema A", "B": "Tema B"}
    unis = {"u1": ["A"], "u2": ["B"]}
    f_ex = {f"P1_2025:Q{i}": (f"T{i}:1", "casi copia") for i in range(1, 5)}

    r1 = tmp_path / "claude" / "trabajo" / "estmat"
    r2 = tmp_path / "gemini" / "trabajo" / "estmat"
    r3 = tmp_path / "gpt" / "trabajo" / "estmat"
    _crear_corrida_estmat(
        r1, arquetipos=arqs, unidades=unis, p_base={"A": 0.4, "B": 0.6}, fuentes_examen=f_ex
    )
    _crear_corrida_estmat(
        r2, arquetipos=arqs, unidades=unis, p_base={"A": 0.5, "B": 0.5}, fuentes_examen=f_ex
    )
    _crear_corrida_estmat(
        r3, arquetipos=arqs, unidades=unis, p_base={"A": 0.6, "B": 0.4}, fuentes_examen=f_ex
    )

    res = calcular_consenso([r1, r2, r3], semilla=2026, n_remuestras=200)
    assert res["n_corridas"] == 3
    assert len(res["corridas"]) == 3
    assert set(res["corridas"]) == {
        "claude/trabajo/estmat",
        "gemini/trabajo/estmat",
        "gpt/trabajo/estmat",
    }
    assert res["esperadas_por_unidad"]["u1"]["promedio"] == pytest.approx(0.5, abs=1e-4)
    assert res["esperadas_por_unidad"]["u1"]["diferencia"] == pytest.approx(0.2, abs=1e-4)
    assert (r1 / "12_consenso.json").is_file()


def test_consenso_edge_cases_csv_legacy_fuentes_y_taxonomia(tmp_path: Path):
    from analisis_profesor.consenso import calcular_consenso

    # 1. CSV escrito directamente con `adaptacion` (sin tilde), `-`, `casi_copia`, `bloom=-`,
    #    variantes de fuente (`t1:2a`, `T1 : 2a`, `T2:1; T2:2` vs `T2:2, T2:1`),
    #    incisos Q1a excluidos y `esperadas_por_unidad` con q05/q95 en 07_modelo.json.
    c1 = tmp_path / "corrida1"
    c2 = tmp_path / "corrida2"
    for carp, mult in ((c1, 1.0), (c2, 1.2)):
        carp.mkdir(parents=True)
        (carp / "materia.toml").write_text(
            '[arquetipos]\nA = ["Tema A", 20]\nB = ["Tema B", 20]\n'
            '[unidades]\nu1 = ["A"]\nu2 = ["B"]\n',
            encoding="utf-8",
        )
        mod = {
            "K": ["A", "B"],
            "p_base": {"A": 0.5, "B": 0.5},
            "esperadas_por_unidad": {
                "u1": {"arquetipos": ["A"], "media": 0.5 * mult, "q05": 0.3, "q95": 0.7},
                "u2": {"arquetipos": ["B"], "media": 0.5, "q05": 0.2, "q95": 0.8},
            },
        }
        (carp / "07_modelo.json").write_text(json.dumps(mod), encoding="utf-8")

    enc = "item_id,arquetipo,fuente,nivel,alg,bloom,pasada\n"
    (c1 / "05_etiquetas.csv").write_text(
        enc
        + 'P1_2025:Q1,A,t1:2a,adaptacion,1,-,1\n'
        + 'P1_2025:Q1a,A,t1:2a,adaptacion,1,-,1\n'
        + 'P1_2025:Q2,B,"T2:2; T2:1",casi_copia,2,aplicar,1\n'
        + "P1_2025:Q3,A,-,nueva,0,recordar,1\n",
        encoding="utf-8",
    )
    (c2 / "05_etiquetas.csv").write_text(
        enc
        + 'P1_2025:Q1,A,"T1 : 2a",adaptación,1,-,1\n'
        + 'P1_2025:Q1a,A,"T1 : 2a",adaptación,1,-,1\n'
        + 'P1_2025:Q2,B,"t2:1, t2:2",casi copia,2,aplicar,1\n'
        + "P1_2025:Q3,A,ninguna,-,0,recordar,1\n",
        encoding="utf-8",
    )

    res = calcular_consenso([c1, c2], semilla=2026, n_remuestras=100)
    # Q1a excluido sin 03_items.jsonl -> solo Q1, Q2, Q3 (3 IDs comunes)
    assert res["n_ids_examen_comunes"] == 3
    assert res["acuerdo_reciclaje"]["fuente"]["alfa"] == pytest.approx(1.0, abs=1e-4)
    assert res["acuerdo_reciclaje"]["nivel"]["alfa"] == pytest.approx(1.0, abs=1e-4)
    assert res["n_pares_reciclaje_comunes"] == 2
    assert res["esperadas_por_unidad"]["u1"]["ic_90_por_corrida"] == {
        "corrida1": [0.3, 0.7],
        "corrida2": [0.3, 0.7],
    }

    # 2. Taxonomía incompatible sin [unidades] en corrida2 -> NO hereda [unidades] de corrida1
    c_incomp1 = tmp_path / "incomp1"
    c_incomp2 = tmp_path / "incomp2"
    c_incomp1.mkdir()
    c_incomp2.mkdir()
    (c_incomp1 / "materia.toml").write_text(
        '[arquetipos]\nA = ["Suficiencia", 25]\n[unidades]\nsuficiencia = ["A"]\n',
        encoding="utf-8",
    )
    (c_incomp1 / "07_modelo.json").write_text(
        json.dumps({"K": ["A"], "nombres": {"A": "Suficiencia"}, "p_base": {"A": 0.9}}),
        encoding="utf-8",
    )
    (c_incomp2 / "07_modelo.json").write_text(
        json.dumps({"K": ["A"], "nombres": {"A": "Teoria distinta"}, "p_base": {"A": 0.5}}),
        encoding="utf-8",
    )
    res_inc = calcular_consenso([c_incomp1, c_incomp2], semilla=2026, n_remuestras=50)
    assert len(res_inc["esperadas_por_unidad"]["suficiencia"]["por_corrida"]) == 1
    assert any("no se heredan las unidades" in av for av in res_inc["avisos"])


def test_r34_consenso_marca_segmentaciones_distintas_y_lista_documentos(tmp_path: Path):
    from analisis_profesor.consenso import calcular_consenso

    enc = "item_id,arquetipo,fuente,nivel,pasada\n"
    mod = json.dumps({"K": ["A"], "nombres": {"A": "Unidad A"}, "p_base": {"A": 1.0}})

    # 1. > 20 % no compartidos: P1_2022 segmentado distinto (5 vs 1), FINAL_muestra_2023 vs
    #    Final_2023 distintos, P2_2025 idéntico en ambas corridas.
    a1 = tmp_path / "claude"
    a2 = tmp_path / "gemini"
    for d in (a1, a2):
        d.mkdir()
        (d / "07_modelo.json").write_text(mod, encoding="utf-8")

    (a1 / "05_etiquetas.csv").write_text(
        enc
        + "P1_2022:Q1,A,T1:1,adaptación,1\n"
        + "P1_2022:Q2,A,T1:2,nueva,1\n"
        + "P1_2022:Q3,A,T1:3,casi copia,1\n"
        + "P1_2022:Q4,A,T1:4,nueva,1\n"
        + "P2_2025:Q1,A,T2:1,adaptación,1\n"
        + "P2_2025:Q2,A,T2:2,nueva,1\n"
        + "FINAL_muestra_2023:Q1,A,T3:1,nueva,1\n",
        encoding="utf-8",
    )
    (a2 / "05_etiquetas.csv").write_text(
        enc
        + "P1_2022:Q1,A,T1:1,adaptación,1\n"
        + "P2_2025:Q1,A,T2:1,adaptación,1\n"
        + "P2_2025:Q2,A,T2:2,nueva,1\n"
        + "Final_2023:Q1,A,T3:1,adaptación,1\n",
        encoding="utf-8",
    )
    res_dist = calcular_consenso([a1, a2], semilla=2026, n_remuestras=50)
    seg = res_dist["segmentacion_examen"]
    assert seg["n_ids_examen_comunes"] == 3
    assert seg["n_ids_examen_union"] == 8
    assert seg["fraccion_no_compartidos"] > 0.2
    assert seg["causa_probable_bajo_alfa"] is True
    docs_dist = {d["documento"]: d for d in seg["documentos_con_segmentacion_distinta"]}
    assert set(docs_dist) == {"P1_2022", "FINAL_muestra_2023", "Final_2023"}
    assert "P2_2025" not in docs_dist
    assert docs_dist["P1_2022"]["motivo"] == "ids_distintos"
    assert any(
        "causa probable" in av.lower() and "P1_2022" in av for av in res_dist["avisos"]
    )

    # 2. <= 20 % no compartidos (9 comunes de 10 totales = 10 %) -> no marca causa probable
    b1 = tmp_path / "b1"
    b2 = tmp_path / "b2"
    for d in (b1, b2):
        d.mkdir()
        (d / "07_modelo.json").write_text(mod, encoding="utf-8")
    comunes_csv = "".join(f"P1_2025:Q{i},A,T1:{i},adaptación,1\n" for i in range(1, 10))
    (b1 / "05_etiquetas.csv").write_text(
        enc + comunes_csv + "P1_2025:Q10,A,T1:10,nueva,1\n", encoding="utf-8"
    )
    (b2 / "05_etiquetas.csv").write_text(enc + comunes_csv, encoding="utf-8")
    res_ok = calcular_consenso([b1, b2], semilla=2026, n_remuestras=50)
    assert res_ok["segmentacion_examen"]["fraccion_no_compartidos"] == pytest.approx(0.1, abs=1e-4)
    assert res_ok["segmentacion_examen"]["causa_probable_bajo_alfa"] is False
    assert not any("causa probable" in av.lower() for av in res_ok["avisos"])
