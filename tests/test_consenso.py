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

    r1 = tmp_path / "claude" / "estmat"
    r2 = tmp_path / "gemini" / "estmat"
    r3 = tmp_path / "gpt" / "estmat"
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
    assert set(res["corridas"]) == {"claude/estmat", "gemini/estmat", "gpt/estmat"}
    assert res["esperadas_por_unidad"]["u1"]["promedio"] == pytest.approx(0.5, abs=1e-4)
    assert res["esperadas_por_unidad"]["u1"]["diferencia"] == pytest.approx(0.2, abs=1e-4)
    assert (r1 / "12_consenso.json").is_file()
