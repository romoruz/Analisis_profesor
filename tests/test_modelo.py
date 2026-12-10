import json
import os
import re
import shutil
from datetime import date
from pathlib import Path

import pytest

from analisis_profesor.cli import main
from analisis_profesor.config import RASGOS_LEGACY_SD2, leer_config_materia
from analisis_profesor.esquemas import Etiqueta, Prediccion
from analisis_profesor.etiquetas import convertir_legacy_csv
from analisis_profesor.segmentacion import segmentar_carpeta
from analisis_profesor.similitud import calcular_similitud

RAIZ = Path(__file__).resolve().parents[1]


def _escribir_toml_sd2_modelo(destino: Path) -> None:
    lineas = [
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
        "puntos_por_pregunta = [2.5, 2.5, 2.5, 2.5]",
        "",
        "[arquetipos]",
        'A = ["Método del potencial: U, equilibrios, estabilidad, retrato fase", 25]',
        'B = ["Bifurcación en EDO de 2o orden o escalar: lambda_0, retratos y diagrama", 25]',
        'C = ["Bifurcación en sistema plano: ceroclinas, equilibrios según el parámetro", 30]',
        'D = ["Sistema polarizable sin parámetro: ciclos límite, omega y alfa límites", 25]',
        'E = ["Sistema en polares con parámetro: valores de bifurcación y retratos", 30]',
        'F = ["Existencia o no de órbitas periódicas (anillo atrapante, Dulac, energía)", 20]',
        'G = ["Demostración sobre conjuntos límite (omega(p))", 15]',
        'H = ["Demostración tipo Poincaré-Bendixson / no existencia de órbitas", 15]',
        'I = ["Existencia, unicidad e intervalo maximal; simetría de soluciones", 20]',
        'J = ["Funciones de Lyapunov: estabilidad y cuenca", 20]',
        "",
        "[rasgos]",
    ]
    for nombre, (peso, base, maximo) in RASGOS_LEGACY_SD2.items():
        lineas.append(f"{nombre} = [{peso}, {base}, {maximo}]")
    lineas.extend(
        [
            "",
            "[modelo]",
            "semilla = 2026",
            "beta = 6",
            "suavizado = 0.3",
            "rho = 0.6",
        ]
    )
    destino.write_text("\n".join(lineas) + "\n", encoding="utf-8")


def test_modelo_valor_conocido_simetrico_y_respaldo_puro():
    from analisis_profesor.modelo import corre

    cfg_sim = {
        "arquetipos": {
            "A": ("Tipo A", 20),
            "B": ("Tipo B", 20),
            "C": ("Tipo C", 20),
            "D": ("Tipo D", 20),
        },
        "material": {"A": 2.0, "B": 2.0, "C": 2.0, "D": 2.0},
        "molde": {},
        "pi_molde": (1, 1),
        "rotacion": [],
        "rho": 0.6,
        "N": {2: 1.0},
        "ventana": (30, 50),
        "beta": 6,
        "suavizado": 1.0,
    }
    res_np = corre(cfg_sim, R=20_000, R_rejilla=0, semilla=2026, malla=None, usar_numpy=True)
    res_py = corre(cfg_sim, R=5_000, R_rejilla=0, semilla=2026, malla=None, usar_numpy=False)

    # Con 4 tipos simétricos y N=2 preguntas distintas por examen, P(salir k) = 2/4 = 0.5
    for k in ("A", "B", "C", "D"):
        assert abs(res_np["p_base"][k] - 0.5) <= 0.02
        assert abs(res_py["p_base"][k] - 0.5) <= 0.03
        assert abs(res_py["p_base"][k] - res_np["p_base"][k]) <= 0.03


def test_regresion_exacta_legacy_modelo_sd2():
    from analisis_profesor.modelo import corre, sortea

    ruta_cfg = (
        RAIZ
        / "legacy"
        / "estudio_parciales"
        / "cursos"
        / "sistemas_dinamicos_ii"
        / "src"
        / "config_parcial3.py"
    )
    ruta_ref = (
        RAIZ
        / "legacy"
        / "estudio_parciales"
        / "cursos"
        / "sistemas_dinamicos_ii"
        / "salidas"
        / "modelo_parcial3.json"
    )
    ref = json.loads(ruta_ref.read_text(encoding="utf-8"))

    ns: dict = {}
    exec(compile(ruta_cfg.read_text(encoding="utf-8"), str(ruta_cfg), "exec"), ns)
    cfg = ns["CFG"]
    malla = ns["MALLA"]
    semilla_sorteo = ns["SEMILLA_SORTEO"]
    niveles = ns["NIVELES"]

    out = corre(cfg, R=20_000, R_rejilla=3000, semilla=2026, malla=malla, usar_numpy=True)
    niv, pn = list(niveles), list(niveles.values())

    def _dec(_k, rng):
        return {"nivel": str(rng.choice(niv, p=pn))}

    out["sorteos_independientes"] = sortea(
        cfg, 5, semilla_sorteo, decora=_dec, usar_numpy=True
    )
    out["sorteos"] = sortea(
        cfg, 5, semilla_sorteo, decora=_dec, balancear=out["p_base"], usar_numpy=True
    )

    assert out["K"] == ref["K"]
    assert out["p_base"] == ref["p_base"]
    assert out["p_min"] == ref["p_min"]
    assert out["p_max"] == ref["p_max"]
    assert out["combinaciones_rejilla"] == ref["combinaciones_rejilla"]
    assert [list(c) for c in out["combinaciones_top"]] == ref["combinaciones_top"]
    assert out["sorteos_independientes"] == ref["sorteos_independientes"]
    assert out["sorteos"] == ref["sorteos"]


def test_modelo_mini_reproducible_cli_y_respaldo_puro(
    mini_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
):
    from analisis_profesor.modelo import calcular_modelo

    raiz_trabajo = tmp_path / "trabajo"
    shutil.copytree(mini_dir, raiz_trabajo / "mini")

    res1 = calcular_modelo(
        "mini", raiz_trabajo=raiz_trabajo, semilla=2026, n_simulaciones=4000, n_rejilla=500
    )
    ruta_json = raiz_trabajo / "mini" / "07_modelo.json"
    bytes1 = ruta_json.read_text(encoding="utf-8")

    res2 = calcular_modelo(
        "mini", raiz_trabajo=raiz_trabajo, semilla=2026, n_simulaciones=4000, n_rejilla=500
    )
    bytes2 = ruta_json.read_text(encoding="utf-8")
    assert res1 == res2
    assert bytes1 == bytes2

    assert res1["exploratorio"] is True
    assert res1["n_simulaciones"] == 4000
    assert res1["n_examenes_molde"] == 2
    assert res1["parametros_derivados"]["pi_molde"] == [2.0, 4.0]
    dem_inf = res1["demostracion_inferencia"]
    assert dem_inf["n_simulaciones"] == 4000
    assert dem_inf["n_examenes_molde"] == 2
    assert dem_inf["exploratorio"] is True
    assert dem_inf["ic_simulacion"][0] <= dem_inf["p_base"] <= dem_inf["ic_simulacion"][1]
    assert len(res1["predicciones"]) == 6
    for pred_dict in res1["predicciones"]:
        pred = Prediccion(**pred_dict)
        assert 0.0 <= pred.p_q05 <= pred.p_media <= pred.p_q95 <= 1.0
        assert pred.p_min_sensibilidad <= pred.p_media <= pred.p_max_sensibilidad

    res_py = calcular_modelo(
        "mini",
        raiz_trabajo=raiz_trabajo,
        semilla=2026,
        n_simulaciones=2000,
        n_rejilla=300,
        usar_numpy=False,
    )
    for k in res1["K"]:
        assert abs(res_py["p_base"][k] - res1["p_base"][k]) <= 0.05

    monkeypatch.chdir(tmp_path)
    assert main(["modelo", "mini", "--simulaciones", "2000", "--rejilla", "300"]) == 0
    salida_cli = capsys.readouterr().out
    assert "07_modelo.json" in salida_cli
    assert "IC 5-95" in salida_cli


@pytest.mark.real
def test_modelo_sd2_calculado_desde_etiquetas(sd2_dir: Path, tmp_path: Path):
    from analisis_profesor.etiquetas import leer_etiquetas
    from analisis_profesor.modelo import calcular_modelo, construir_cfg_desde_etiquetas

    raiz_trabajo = tmp_path / "trabajo"
    destino_texto = raiz_trabajo / "sd2" / "02_texto"
    preconvertido = RAIZ / "entrada" / "sd2_paso2" / "02_texto"
    if preconvertido.is_dir() and not os.environ.get("AP_SD2_ZIP"):
        shutil.copytree(preconvertido, destino_texto)
    else:
        destino_texto.mkdir(parents=True, exist_ok=True)
        corpus = sd2_dir / "corpus"
        romanos = {"i": "a", "ii": "b", "iii": "c"}
        for nombre in ("P1_2026-03-04", "P2_2020-04-29", "P2_2026-05-04", "P2_2026-10-19"):
            parcial, fecha = nombre.split("_", maxsplit=1)
            raw = (corpus / "examenes" / f"{nombre}.txt").read_text(encoding="utf-8")
            partes = re.split(r"^Pregunta\s+(\d+)\s*(?:\([^)]+\))?\s*", raw, flags=re.M)
            out = [f"# SD-II - {parcial} - {fecha}", "tipo: examen", "duracion_min: 90", ""]
            for i in range(1, len(partes), 2):
                out.extend([f"## Pregunta {partes[i]} (2.5 puntos)", partes[i + 1].strip(), ""])
            (destino_texto / f"{nombre}.md").write_text("\n".join(out), encoding="utf-8")
        for n in range(1, 6):
            lineas = (corpus / "tareas" / f"Tarea_{n}.txt").read_text(encoding="utf-8").splitlines()
            idx = [k for k, ln in enumerate(lineas) if re.match(r"^\s{0,4}\d{1,2}\.\s", ln)]
            bloques = [
                "\n".join(lineas[a:b]) for a, b in zip(idx, idx[1:] + [len(lineas)], strict=True)
            ]
            if n == 4:
                bloques = bloques[:-2] + [bloques[-2] + "\n" + bloques[-1]]
            out = [f"# SD-II - Tarea {n} - 0000-00-00", "tipo: tarea", ""]
            for k, bloque in enumerate(bloques, 1):
                cuerpo = re.sub(r"^\s{0,4}\d{1,2}\.\s*", "", bloque, count=1).strip()
                if n == 4 and k == 3:
                    cuerpo = re.sub(r"(?m)^\s*\(([ab])\)\s*$", r"### \1)", cuerpo)
                elif n == 4 and k in (13, 14):
                    cuerpo = re.sub(
                        r"(?m)^(?:\s*14\.)?\s*(i{1,3})\)\s*",
                        lambda m: f"\n### {romanos[m.group(1)]})\n",
                        cuerpo,
                    )
                out.extend([f"## Ejercicio {k}", cuerpo.strip(), ""])
            (destino_texto / f"T{n}.md").write_text("\n".join(out), encoding="utf-8")

    items = segmentar_carpeta("sd2", raiz_trabajo=raiz_trabajo)
    sim = calcular_similitud("sd2", raiz_trabajo=raiz_trabajo)
    _escribir_toml_sd2_modelo(raiz_trabajo / "sd2" / "materia.toml")
    convertir_legacy_csv(
        sd2_dir / "rasgos_dificultad.csv", raiz_trabajo / "sd2" / "05_etiquetas.csv"
    )

    cfg_mat = leer_config_materia(raiz_trabajo / "sd2")
    etiqs = leer_etiquetas(raiz_trabajo / "sd2" / "05_etiquetas.csv", rasgos=cfg_mat["rasgos"])
    cfg_calc, _ = construir_cfg_desde_etiquetas(
        cfg_mat, etiqs, items=items, similitud=sim
    )

    assert cfg_calc["molde"] == {"A": 2, "B": 2, "D": 1, "E": 1, "G": 2}
    assert cfg_calc["rotacion"] == ["D"]
    assert cfg_calc["pi_molde"] == (4.0, 6.0)
    assert cfg_calc["demostracion"] == {"arquetipos": ["G", "H"], "beta": (3.0, 2.0)}

    ruta_ref = (
        RAIZ
        / "legacy"
        / "estudio_parciales"
        / "cursos"
        / "sistemas_dinamicos_ii"
        / "salidas"
        / "modelo_parcial3.json"
    )
    ref = json.loads(ruta_ref.read_text(encoding="utf-8"))

    res = calcular_modelo("sd2", raiz_trabajo=raiz_trabajo, semilla=2026)
    assert res["exploratorio"] is True
    assert res["n_examenes_molde"] == 2
    diffs = {k: abs(res["p_base"][k] - ref["p_base"][k]) for k in ref["K"]}
    assert max(diffs.values()) <= 0.08
    for pred in res["predicciones"]:
        assert 0.0 <= pred["p_q05"] <= pred["p_media"] <= pred["p_q95"] <= 1.0
    for k in res["K"]:
        assert abs(res["p_muestras_media"][k] - res["p_base"][k]) <= 0.03


def test_media_muestras_ic_contra_p_base_mini_y_sd2(mini_dir: Path, tmp_path: Path):
    from analisis_profesor.modelo import calcular_modelo, corre

    raiz_trabajo = tmp_path / "trabajo"
    shutil.copytree(mini_dir, raiz_trabajo / "mini")
    res_mini = calcular_modelo(
        "mini", raiz_trabajo=raiz_trabajo, semilla=2026, n_simulaciones=20_000, n_rejilla=500
    )
    assert "p_muestras_media" in res_mini
    assert res_mini["ic_no_contiene_p_base"] == []
    for k in res_mini["K"]:
        assert abs(res_mini["p_muestras_media"][k] - res_mini["p_base"][k]) <= 0.03
        assert 0.0 <= res_mini["p_q05"][k] <= res_mini["p_base"][k] <= res_mini["p_q95"][k] <= 1.0

    ruta_cfg = (
        RAIZ
        / "legacy"
        / "estudio_parciales"
        / "cursos"
        / "sistemas_dinamicos_ii"
        / "src"
        / "config_parcial3.py"
    )
    ns: dict = {}
    exec(compile(ruta_cfg.read_text(encoding="utf-8"), str(ruta_cfg), "exec"), ns)
    res_sd2 = corre(
        ns["CFG"], R=20_000, R_rejilla=0, semilla=2026, malla=None, incluir_intervalos=True
    )
    assert "p_muestras_media" in res_sd2
    assert res_sd2["ic_no_contiene_p_base"] == [] and res_sd2["avisos_modelo"] == []
    for k in res_sd2["K"]:
        assert abs(res_sd2["p_muestras_media"][k] - res_sd2["p_base"][k]) <= 0.03
        assert 0.0 <= res_sd2["p_q05"][k] <= res_sd2["p_base"][k] <= res_sd2["p_q95"][k] <= 1.0


def test_rotacion_solo_semestre_en_curso_ignora_examen_viejo_otro_parcial():
    from analisis_profesor.modelo import (
        construir_cfg_desde_etiquetas,
        corre,
        examen_en_semestre_actual,
    )

    assert examen_en_semestre_actual("2026-10-19", semestre="2026-II") is True
    assert examen_en_semestre_actual("2026-03-04", semestre="2026-II") is False
    assert examen_en_semestre_actual("2026-03-04", semestre="2026-I") is True
    assert examen_en_semestre_actual("2025-10-19", semestre="2026-I") is False
    assert examen_en_semestre_actual("2026-08-20", inicio_semestre="2026-08-15") is True
    assert examen_en_semestre_actual("2026-05-04", inicio_semestre="2026-08-15") is False
    assert examen_en_semestre_actual("", semestre="2026-II") is False
    # Nombres de periodo antes del año
    assert examen_en_semestre_actual("2026-10-19", semestre="Otoño 2026") is True
    assert examen_en_semestre_actual("2026-03-04", semestre="Otoño 2026") is False
    assert examen_en_semestre_actual("2027-03-10", semestre="Primavera 2027") is True
    assert examen_en_semestre_actual("2027-09-10", semestre="Primavera 2027") is False
    assert examen_en_semestre_actual("2026-10-19", semestre="semestre raro") is False

    rasgos = {"r": (1.0, 0, 5)}
    cfg_mat = {
        "id": "prueba_rot",
        "semestre": "2026-II",
        "objetivo": {
            "parcial": "P3",
            "fecha": "2026-11-25",
            "molde": ["P3_2025-11-20"],
            "ya_examinado_este_semestre": [],
            "inicio_semestre": "",
        },
        "formato": {"preguntas": {"2": 1.0}, "minutos": [30, 50]},
        "arquetipos": {
            "A": ("Tema A", 20),
            "B": ("Tema B", 20),
            "C": ("Tema C", 20),
            "D": ("Tema D", 20),
        },
        "rasgos": rasgos,
        "modelo": {"semilla": 2026, "beta": 6.0, "suavizado": 0.3, "rho": 0.6},
    }
    base_et = [
        Etiqueta(item_id="T1:1", arquetipo="A", rasgos={"r": 1}),
        Etiqueta(item_id="T1:2", arquetipo="B", rasgos={"r": 1}),
        Etiqueta(item_id="T1:3", arquetipo="C", rasgos={"r": 1}),
        Etiqueta(item_id="T1:4", arquetipo="D", rasgos={"r": 1}),
        Etiqueta(item_id="P3_2025-11-20:Q1", arquetipo="A", fuente="T1:1", nivel="adaptación"),
        Etiqueta(item_id="P3_2025-11-20:Q2", arquetipo="B", fuente="T1:2", nivel="adaptación"),
        # Examen viejo de otro parcial y semestre anterior (2026-I): NO debe rotar
        Etiqueta(item_id="P1_2026-03-04:Q1", arquetipo="A", fuente="T1:1", nivel="casi copia"),
        # Examen reciente del semestre en curso (2026-II): SÍ debe rotar
        Etiqueta(item_id="P2_2026-10-19:Q1", arquetipo="D", fuente="T1:4", nivel="adaptación"),
    ]
    cfg_calc, deriv = construir_cfg_desde_etiquetas(cfg_mat, base_et)
    assert cfg_calc["rotacion"] == ["D"]
    assert "A" not in cfg_calc["rotacion"]
    assert deriv["examenes_rotacion"] == ["P2_2026-10-19"]

    # Con inicio_semestre explícito en 2026-09-01: 2026-05-04 tampoco rota, 2026-09-10 sí
    cfg_mat_ini = {
        **cfg_mat,
        "semestre": "",
        "objetivo": {**cfg_mat["objetivo"], "inicio_semestre": "2026-09-01"},
    }
    et_ini = base_et[:-2] + [
        Etiqueta(item_id="P1_2026-05-04:Q1", arquetipo="C", fuente="T1:3", nivel="adaptación"),
        Etiqueta(item_id="P2_2026-09-10:Q1", arquetipo="D", fuente="T1:4", nivel="adaptación"),
    ]
    cfg_ini, deriv_ini = construir_cfg_desde_etiquetas(cfg_mat_ini, et_ini)
    assert cfg_ini["rotacion"] == ["D"]
    assert deriv_ini["examenes_rotacion"] == ["P2_2026-09-10"]

    # Verifica que A no queda castigado en el modelo final respecto a no tener P1_2026-03-04
    res_con_viejo = corre(cfg_calc, R=4000, R_rejilla=0, semilla=2026, malla=None)
    cfg_sin_viejo, _ = construir_cfg_desde_etiquetas(
        cfg_mat, [e for e in base_et if not e.item_id.startswith("P1_2026-03-04:")]
    )
    assert cfg_sin_viejo["rotacion"] == cfg_calc["rotacion"]
    res_sin_viejo = corre(cfg_sin_viejo, R=4000, R_rejilla=0, semilla=2026, malla=None)
    assert abs(res_con_viejo["p_base"]["A"] - res_sin_viejo["p_base"]["A"]) <= 0.02

    # Si `semestre` no está vacío pero no es interpretable, debe emitir aviso en derivación
    cfg_raro = {**cfg_mat, "semestre": "Cuatrimestre Z"}
    cfg_out_raro, deriv_raro = construir_cfg_desde_etiquetas(cfg_raro, base_et)
    assert deriv_raro["avisos_rotacion"]
    assert "Cuatrimestre Z" in deriv_raro["avisos_rotacion"][0]
    assert deriv_raro["examenes_rotacion"] == []
    assert cfg_out_raro["rotacion"] == []
    assert deriv["avisos_rotacion"] == []


def test_ventana_deducida_moldes_90_y_90_con_holgura(mini_dir: Path, tmp_path: Path):
    from analisis_profesor.config import leer_config_materia
    from analisis_profesor.etiquetas import leer_etiquetas
    from analisis_profesor.modelo import calcular_modelo, construir_cfg_desde_etiquetas

    for etiqueta_caso in ("lista_vacia", "sin_clave"):
        raiz_trabajo = tmp_path / f"trab_{etiqueta_caso}"
        carpeta = raiz_trabajo / "mini"
        shutil.copytree(mini_dir, carpeta)
        ruta_toml = carpeta / "materia.toml"
        txt = ruta_toml.read_text(encoding="utf-8")
        if etiqueta_caso == "lista_vacia":
            txt = txt.replace("minutos = [75, 95]", "minutos = []")
        else:
            txt = txt.replace("minutos = [75, 95]\n", "")
        ruta_toml.write_text(txt, encoding="utf-8")

        cfg_mat = leer_config_materia(carpeta)
        assert cfg_mat["formato"]["minutos"] == []
        etiquetas = leer_etiquetas(carpeta / "05_etiquetas.csv", rasgos=cfg_mat["rasgos"])
        cfg_calc, deriv = construir_cfg_desde_etiquetas(cfg_mat, etiquetas)

        assert cfg_calc["ventana"] == (72.0, 103.5)
        assert deriv["ventana"] == [72.0, 103.5]
        assert deriv["ventana_origen"] == "molde"
        assert deriv["minutos_molde"] == {"P1_2025-04-10": 90.0, "P1_2026-04-15": 90.0}

        for usar_np in (True, False):
            res = calcular_modelo(
                "mini",
                raiz_trabajo=raiz_trabajo,
                semilla=2026,
                n_simulaciones=400,
                n_rejilla=50,
                n_sorteos=3,
                usar_numpy=usar_np,
            )
            assert res["ventana_minutos"] == [72.0, 103.5]
            assert res["n_aceptados_simulacion"] == 400
            assert res["n_intentos_simulacion"] >= 400
            assert res["tasa_aceptacion"] > 0.20
            assert res["avisos_modelo"] == []

    # Caso sintético: 4 arquetipos (15, 20, 25, 30 min) y 2 moldes de 90 y 90 min sin clave minutos
    from analisis_profesor.config import RASGOS_POR_DEFECTO
    from analisis_profesor.etiquetas import escribir_etiquetas

    raiz_sin = tmp_path / "trab_sint"
    carpeta_sin = raiz_sin / "sint"
    carpeta_sin.mkdir(parents=True)
    (carpeta_sin / "materia.toml").write_text(
        "\n".join(
            [
                'id = "sint"',
                'nombre = "Sintético 90-90"',
                'profesor = "Test"',
                'semestre = "2026-II"',
                "",
                "[objetivo]",
                'parcial = "P1"',
                'molde = ["P1_2025-04-01", "P1_2026-04-01"]',
                "",
                "[formato]",
                'preguntas = { "4" = 1.0 }',
                "",
                "[arquetipos]",
                'A = ["Tema A", 15]',
                'B = ["Tema B", 20]',
                'C = ["Tema C", 25]',
                'D = ["Tema D", 30]',
                "",
            ]
        ),
        encoding="utf-8",
    )
    et_sint = [
        Etiqueta(item_id="T1:1", arquetipo="A"),
        Etiqueta(item_id="T1:2", arquetipo="B"),
        Etiqueta(item_id="T1:3", arquetipo="C"),
        Etiqueta(item_id="T1:4", arquetipo="D"),
        Etiqueta(item_id="P1_2025-04-01:Q1", arquetipo="A", fuente="T1:1", nivel="casi copia"),
        Etiqueta(item_id="P1_2025-04-01:Q2", arquetipo="B", fuente="T1:2", nivel="casi copia"),
        Etiqueta(item_id="P1_2025-04-01:Q3", arquetipo="C", fuente="T1:3", nivel="adaptación"),
        Etiqueta(item_id="P1_2025-04-01:Q4", arquetipo="D", fuente="T1:4", nivel="nueva"),
        Etiqueta(item_id="P1_2026-04-01:Q1", arquetipo="A", fuente="T1:1", nivel="casi copia"),
        Etiqueta(item_id="P1_2026-04-01:Q2", arquetipo="B", fuente="T1:2", nivel="adaptación"),
        Etiqueta(item_id="P1_2026-04-01:Q3", arquetipo="C", fuente="T1:3", nivel="nueva"),
        Etiqueta(item_id="P1_2026-04-01:Q4", arquetipo="D", fuente="T1:4", nivel="casi copia"),
    ]
    escribir_etiquetas(carpeta_sin / "05_etiquetas.csv", et_sint, RASGOS_POR_DEFECTO)
    res_sint = calcular_modelo(
        "sint",
        raiz_trabajo=raiz_sin,
        semilla=2026,
        n_simulaciones=400,
        n_rejilla=50,
        n_sorteos=1,
    )
    assert res_sint["ventana_minutos"] == [72.0, 103.5]
    assert res_sint["parametros_derivados"]["minutos_molde"] == {
        "P1_2025-04-01": 90.0,
        "P1_2026-04-01": 90.0,
    }
    assert res_sint["tasa_aceptacion"] > 0.20


def test_aviso_tasa_aceptacion_menor_5_por_ciento(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
):
    from analisis_profesor.cli import main
    from analisis_profesor.config import RASGOS_POR_DEFECTO
    from analisis_profesor.etiquetas import escribir_etiquetas
    from analisis_profesor.modelo import corre

    raiz = tmp_path / "trabajo"
    carpeta = raiz / "estrecho"
    carpeta.mkdir(parents=True)
    (carpeta / "materia.toml").write_text(
        "\n".join(
            [
                'id = "estrecho"',
                'nombre = "Prueba Ventana Estrecha"',
                'profesor = "Test"',
                'semestre = "2026-II"',
                "",
                "[objetivo]",
                'parcial = "P1"',
                'molde = ["P1_2026-04-01"]',
                "",
                "[formato]",
                'preguntas = { "4" = 1.0 }',
                "minutos = [100, 100]",
                "",
                "[arquetipos]",
                'A = ["Tema A", 20]',
                'B = ["Tema B", 20]',
                'C = ["Tema C", 20]',
                'D = ["Tema D", 20]',
                'E = ["Tema E", 25]',
                'F = ["Tema F", 35]',
                "",
                "[modelo]",
                "semilla = 2026",
                "beta = 6",
                "suavizado = 0.2",
                "rho = 0.6",
                "",
            ]
        ),
        encoding="utf-8",
    )

    etiquetas = [
        *[Etiqueta(item_id=f"T1:{i}", arquetipo="A") for i in range(1, 5)],
        *[Etiqueta(item_id=f"T2:{i}", arquetipo="B") for i in range(1, 5)],
        *[Etiqueta(item_id=f"T3:{i}", arquetipo="C") for i in range(1, 5)],
        *[Etiqueta(item_id=f"T4:{i}", arquetipo="D") for i in range(1, 5)],
        Etiqueta(item_id="T5:1", arquetipo="E", examinable=False),
        Etiqueta(item_id="T6:1", arquetipo="F", examinable=False),
        Etiqueta(item_id="P1_2026-04-01:Q1", arquetipo="A", fuente="T1:1", nivel="casi copia"),
        Etiqueta(item_id="P1_2026-04-01:Q2", arquetipo="B", fuente="T2:1", nivel="casi copia"),
        Etiqueta(item_id="P1_2026-04-01:Q3", arquetipo="C", fuente="T3:1", nivel="casi copia"),
        Etiqueta(item_id="P1_2026-04-01:Q4", arquetipo="D", fuente="T4:1", nivel="casi copia"),
    ]
    escribir_etiquetas(carpeta / "05_etiquetas.csv", etiquetas, RASGOS_POR_DEFECTO)

    # Caso rápido con corre para verificar umbral < 5 % en blanco y negro
    cfg_lenta = {
        "arquetipos": {
            "A": ("A", 20),
            "B": ("B", 20),
            "C": ("C", 20),
            "D": ("D", 20),
            "E": ("E", 25),
            "F": ("F", 35),
        },
        "material": {"A": 8.0, "B": 8.0, "C": 8.0, "D": 8.0, "E": 0.5, "F": 0.5},
        "molde": {"A": 1, "B": 1, "C": 1, "D": 1},
        "pi_molde": (1.0, 1.0),
        "N": {4: 1.0},
        "ventana": (100.0, 100.0),
        "beta": 6.0,
        "suavizado": 0.2,
    }
    res_rapido = corre(cfg_lenta, R=300, R_rejilla=0, semilla=2026, malla=None)
    assert 0.0 < res_rapido["tasa_aceptacion"] < 0.05
    assert res_rapido["avisos_modelo"]
    assert "5 %" in res_rapido["avisos_modelo"][0]

    monkeypatch.chdir(tmp_path)
    rc = main(
        ["modelo", "estrecho", "--simulaciones", "300", "--rejilla", "20", "--sorteos", "2"]
    )
    assert rc == 0
    salida = capsys.readouterr().out
    assert "tasa_acept=" in salida
    assert "Aviso" in salida

    modelo_json = json.loads((carpeta / "07_modelo.json").read_text(encoding="utf-8"))
    assert 0.0 < modelo_json["tasa_aceptacion"] < 0.05
    assert modelo_json["avisos_modelo"]


def test_final_acumulativo_pesa_cada_parcial_por_igual():
    from analisis_profesor.modelo import construir_cfg_desde_etiquetas

    etiquetas: list[Etiqueta] = [
        Etiqueta(item_id="T1:1", arquetipo="A"),
        Etiqueta(item_id="T2:1", arquetipo="B"),
        Etiqueta(item_id="T3:1", arquetipo="C"),
        Etiqueta(item_id="T4:1", arquetipo="D"),
    ]
    # 3 exámenes de P1 (todos preguntan A) y 1 examen de P2 (pregunta B), 4 preguntas c/u
    for ex_id in ("P1_2024-03-01", "P1_2025-03-01", "P1_2026-03-01"):
        for q in range(1, 5):
            etiquetas.append(Etiqueta(item_id=f"{ex_id}:Q{q}", arquetipo="A", nivel="nueva"))
    for q in range(1, 5):
        etiquetas.append(Etiqueta(item_id=f"P2_2026-04-01:Q{q}", arquetipo="B", nivel="nueva"))

    cfg_base = {
        "semestre": "2026-II",
        "arquetipos": {
            "A": ("Tema A", 20.0),
            "B": ("Tema B", 20.0),
            "C": ("Tema C", 20.0),
            "D": ("Tema D", 20.0),
        },
        "formato": {"preguntas": {"4": 1.0}, "minutos": [60, 120]},
        "modelo": {"beta": 6.0, "suavizado": 0.3, "rho": 0.6},
    }

    # 1. Con parcial="final" y moldes de P1 (3) + P2 (1): P1 y P2 pesan igual en molde
    cfg_final = {
        **cfg_base,
        "objetivo": {
            "parcial": "final",
            "molde": ["P1_2024-03-01", "P1_2025-03-01", "P1_2026-03-01", "P2_2026-04-01"],
        },
    }
    out_final, res_final = construir_cfg_desde_etiquetas(cfg_final, etiquetas)
    assert out_final["molde"]["A"] == pytest.approx(8.0, abs=1e-6)
    assert out_final["molde"]["B"] == pytest.approx(8.0, abs=1e-6)
    assert res_final["molde"] == out_final["molde"]

    # 2. Con parcial="final" y molde=[] (sin exámenes etiquetados `final`): usa todos por igual
    cfg_auto = {**cfg_base, "objetivo": {"parcial": "final", "molde": []}}
    out_auto, _ = construir_cfg_desde_etiquetas(cfg_auto, etiquetas)
    assert out_auto["molde"]["A"] == pytest.approx(8.0, abs=1e-6)
    assert out_auto["molde"]["B"] == pytest.approx(8.0, abs=1e-6)

    # 3. Sin parcial="final" (p. ej. P1), no repondera por parcial
    cfg_p1 = {
        **cfg_base,
        "objetivo": {
            "parcial": "P1",
            "molde": ["P1_2024-03-01", "P1_2025-03-01", "P1_2026-03-01", "P2_2026-04-01"],
        },
    }
    out_p1, _ = construir_cfg_desde_etiquetas(cfg_p1, etiquetas)
    assert out_p1["molde"] == {"A": 12, "B": 4}



def _cfg_seis_arquetipos(n: dict[int, float], **extra) -> dict:
    letras = "ABCDEF"
    cfg = {
        "arquetipos": {k: (f"Tipo {k}", 20) for k in letras},
        "material": {k: 1.0 for k in letras},
        "molde": {},
        "pi_molde": (1, 1),
        "rotacion": [],
        "rho": 0.6,
        "N": n,
        "ventana": (60, 400),
        "beta": 6,
        "suavizado": 1.0,
    }
    cfg.update(extra)
    return cfg


def test_max_por_arquetipo_default_identico_y_q_mayor_que_K_se_acepta():
    """U.10.7: q = 9 con 6 arquetipos solo se acepta si se permiten repetidos."""
    from analisis_profesor.modelo import (
        _crear_rng,
        _intentar_examen_bajo_theta,
        _preparar_contexto_simulacion,
        _sortear_theta,
        corre,
    )

    def tasa_q9(cfg: dict, n_intentos: int = 600) -> float:
        ctx = _preparar_contexto_simulacion(cfg, usar_np=True)
        rng = _crear_rng(7, usar_numpy=True)
        acc = 0
        for _ in range(n_intentos):
            th_m, th_n, p_mol = _sortear_theta(ctx, rng)
            elig, _ = _intentar_examen_bajo_theta(ctx, rng, th_m, th_n, p_mol)
            if elig is not None:
                acc += 1
                assert len(elig) == 9
                assert max(elig.count(j) for j in set(elig)) <= cfg.get("max_por_arquetipo", 1)
        return acc / n_intentos

    assert tasa_q9(_cfg_seis_arquetipos({9: 1.0})) == 0.0
    assert tasa_q9(_cfg_seis_arquetipos({9: 1.0}, max_por_arquetipo=2)) > 0.0

    # Default explícito (1) == sin la clave: mismas salidas con la misma semilla.
    cfg_def = _cfg_seis_arquetipos({4: 0.6, 5: 0.4})
    r0 = corre(cfg_def, R=2000, R_rejilla=0, semilla=11, malla=None, incluir_intervalos=False)
    r1 = corre(
        {**cfg_def, "max_por_arquetipo": 1},
        R=2000,
        R_rejilla=0,
        semilla=11,
        malla=None,
        incluir_intervalos=False,
    )
    assert r0 == r1
    assert r0["avisos_modelo"] == []

    # Mezcla {4, 9}: con max=1 q=9 no entra (aviso); con max=2 sí y las p suman E[q].
    mezcla = _cfg_seis_arquetipos({4: 0.5, 9: 0.5})
    r_1 = corre(mezcla, R=2000, R_rejilla=0, semilla=3, malla=None, incluir_intervalos=False)
    assert any("q = [9]" in a for a in r_1["avisos_modelo"])
    assert abs(sum(r_1["p_base"].values()) - 4.0) < 0.01  # solo q=4 (p_base a 3 decimales)

    r_2 = corre(
        {**mezcla, "max_por_arquetipo": 2},
        R=4000,
        R_rejilla=0,
        semilla=3,
        malla=None,
        incluir_intervalos=True,
        n_bloques_ic=40,
        tam_bloque_ic=20,
    )
    assert not any("q = [9]" in a for a in r_2["avisos_modelo"])
    # Entran exámenes de q = 9 (E[q] > 4); la aceptación de q = 9 es baja pero > 0 porque los
    # sorteos con theta concentrada no llenan 9 lugares dentro de los 100 intentos del lazo.
    assert sum(r_2["p_base"].values()) > 4.05
    for k in r_2["K"]:
        assert r_2["p_q05"][k] <= r_2["p_base"][k] <= r_2["p_q95"][k]


def test_max_por_arquetipo_en_materia_toml_y_sorteos(tmp_path: Path):
    from analisis_profesor.config import leer_config_materia
    from analisis_profesor.modelo import sortea

    carpeta = tmp_path / "rep"
    carpeta.mkdir()
    base_toml = "\n".join(
        [
            'id = "rep"',
            'nombre = "Repetidos"',
            'profesor = "Test"',
            'semestre = "2026-II"',
            "",
            "[objetivo]",
            'parcial = "P1"',
            "",
            "[formato]",
            'preguntas = { "9" = 1.0 }',
            "minutos = [100, 400]",
            "",
            "[arquetipos]",
            *[f'{k} = ["Tema {k}", 20]' for k in "ABCDEF"],
            "",
            "[modelo]",
        ]
    )
    (carpeta / "materia.toml").write_text(base_toml + "\nmax_por_arquetipo = 2\n", encoding="utf-8")
    assert leer_config_materia(carpeta)["modelo"]["max_por_arquetipo"] == 2
    (carpeta / "materia.toml").write_text(base_toml + "\nsemilla = 1\n", encoding="utf-8")
    assert leer_config_materia(carpeta)["modelo"]["max_por_arquetipo"] == 1
    (carpeta / "materia.toml").write_text(base_toml + "\nmax_por_arquetipo = 0\n", encoding="utf-8")
    with pytest.raises(ValueError, match="max_por_arquetipo"):
        leer_config_materia(carpeta)

    cfg = _cfg_seis_arquetipos({9: 1.0}, max_por_arquetipo=2)
    sorteos = sortea(cfg, 3, 5)
    assert len(sorteos) == 3
    for s in sorteos:
        arqs = [q["arquetipo"] for q in s["preguntas"]]
        assert len(arqs) == 9
        assert all(arqs.count(k) <= 2 for k in set(arqs))
        assert s["minutos"] == 180


@pytest.mark.parametrize("usar_numpy", [True, False])
def test_p_base_cuenta_repetidos_como_preguntas_esperadas(usar_numpy: bool):
    """Con repetidos, sum(p_base) = media de preguntas por examen (en ambos caminos)."""
    from analisis_profesor.modelo import _crear_rng, simula

    cfg = _cfg_seis_arquetipos({7: 1.0}, max_por_arquetipo=2)
    rng = _crear_rng(5, usar_numpy=usar_numpy)
    probs, ex = simula(cfg, 300, rng, guardar=True)
    assert all(len(e) == 7 for e in ex)
    assert any(len(set(e)) < 7 for e in ex)  # hay exámenes con tipos repetidos
    assert abs(sum(float(v) for v in probs) - 7.0) < 1e-9


def test_muestreo_por_cdf_igual_a_generator_choice_con_mismo_flujo():
    """U.10.8: bisect sobre la CDF reproduce `Generator.choice(p=...)` y consume 1 uniforme."""
    from bisect import bisect_right

    import numpy as np

    from analisis_profesor.modelo import _cdf_numpy

    base = np.random.default_rng(123)
    for k in (2, 6, 10, 15):
        for _ in range(20):
            p = base.dirichlet(np.full(k, 0.7))
            cdf = _cdf_numpy(p.tolist())
            semilla = int(base.integers(1 << 30))
            r1 = np.random.default_rng(semilla)
            r2 = np.random.default_rng(semilla)
            for _ in range(200):
                esperado = int(r1.choice(k, p=p))
                obtenido = bisect_right(cdf, r2.random())
                assert obtenido == esperado
            # Mismo estado final: ambos consumieron exactamente un uniforme por sorteo.
            assert r1.bit_generator.state == r2.bit_generator.state


def test_modelo_numpy_y_puro_concuerdan_tras_muestreo_por_cdf():
    """El camino NumPy sigue siendo el de `legacy/` (ver `test_regresion_exacta_legacy_...`)
    y las estimaciones del camino Python puro coinciden con él dentro del error MC."""
    from analisis_profesor.modelo import corre

    cfg = _cfg_seis_arquetipos({4: 1.0})
    a = corre(cfg, R=20_000, R_rejilla=0, semilla=2026, malla=None, usar_numpy=True)
    b = corre(cfg, R=20_000, R_rejilla=0, semilla=2026, malla=None, usar_numpy=False)
    for k in a["K"]:
        assert abs(a["p_base"][k] - b["p_base"][k]) < 0.03


@pytest.mark.parametrize("usar_numpy", [True, False])
def test_4_1_intervalos_creibles_por_arquetipo_en_todos_los_modos(
    mini_dir: Path, tmp_path: Path, usar_numpy: bool
):
    """4.1: `07_modelo.json` trae `p_q05`/`p_q95` por arquetipo, con q05 <= p <= q95."""
    from analisis_profesor.modelo import calcular_modelo

    raiz = tmp_path / "trabajo"
    shutil.copytree(mini_dir, raiz / "mini")
    res = calcular_modelo(
        "mini",
        raiz_trabajo=raiz,
        semilla=2026,
        n_simulaciones=3000,
        n_rejilla=100,
        n_sorteos=3,
        usar_numpy=usar_numpy,
    )
    en_disco = json.loads((raiz / "mini" / "07_modelo.json").read_text(encoding="utf-8"))
    assert en_disco["p_q05"] == res["p_q05"] and en_disco["p_q95"] == res["p_q95"]
    assert set(res["p_q05"]) == set(res["p_q95"]) == set(res["K"])
    assert en_disco["metodo_ic"] == "bloques_rechazo"
    assert en_disco["ic_no_contiene_p_base"] == []
    assert not any("no contiene" in a for a in en_disco["avisos_modelo"])
    for k in res["K"]:
        assert 0.0 <= res["p_q05"][k] <= res["p_base"][k] <= res["p_q95"][k] <= 1.0
    # Los intervalos no son degenerados para todos los arquetipos y la lista de predicciones
    # (la que consume `evaluar`) repite exactamente los mismos números.
    assert any(res["p_q95"][k] > res["p_q05"][k] for k in res["K"])
    for pred in res["predicciones"]:
        k = pred["arquetipo"]
        assert (pred["p_q05"], pred["p_q95"]) == (res["p_q05"][k], res["p_q95"][k])


def test_4_1_si_el_intervalo_no_contiene_p_base_se_reporta_sin_tocar_los_numeros(
    monkeypatch: pytest.MonkeyPatch,
):
    """Caso construido: cuantiles fuera de `p_base` se reportan y se avisa; no se modifican."""
    from analisis_profesor import modelo
    from analisis_profesor.modelo import corre

    def _cuantiles_fuera(muestras, n_cols, *, usar_np):
        ceros = [0.0] * n_cols
        return ceros, ceros, ceros

    monkeypatch.setattr(modelo, "_cuantiles_muestras", _cuantiles_fuera)
    res = corre(
        _cfg_seis_arquetipos({4: 1.0}),
        R=500,
        R_rejilla=0,
        semilla=1,
        malla=None,
        incluir_intervalos=True,
        n_bloques_ic=5,
        tam_bloque_ic=5,
    )
    assert sorted(res["ic_no_contiene_p_base"]) == sorted(res["K"])
    for k in res["K"]:
        assert res["p_q05"][k] == 0.0
        assert res["p_q95"][k] == 0.0  # los números no se tocan
    assert any("no contiene a p_base" in a and "tam_bloque_ic" in a for a in res["avisos_modelo"])


def _etiquetas_dos_examenes(rasgos):
    from analisis_profesor.esquemas import Etiqueta

    base = {r: b for r, (_w, b, _m) in rasgos.items()}
    ets = []
    for k in "ABCDEF":
        ets.append(Etiqueta(item_id=f"T1:{k}", arquetipo=k, rasgos=dict(base)))
    # Examen viejo (2022): A, B, C, D. Examen reciente (2026): C, D, E, F.
    for doc, ks in (("P1_2022-04-10", "ABCD"), ("P1_2026-04-10", "CDEF")):
        for i, k in enumerate(ks, 1):
            ets.append(Etiqueta(item_id=f"{doc}:Q{i}", arquetipo=k, rasgos=dict(base)))
    return ets


def test_4_2_recencia_pesa_mas_al_examen_reciente_y_sin_ella_todo_igual():
    """4.2: `[modelo] semivida_semestres` pondera el molde; sin ella la salida no cambia."""
    from analisis_profesor.config import RASGOS_POR_DEFECTO
    from analisis_profesor.modelo import (
        DIAS_POR_SEMESTRE,
        construir_cfg_desde_etiquetas,
        corre,
    )

    config = {
        "arquetipos": {k: (f"Tipo {k}", 20) for k in "ABCDEF"},
        "semestre": "2026-I",
        "formato": {"preguntas": {"4": 1.0}, "minutos": [60, 100]},
        "objetivo": {"parcial": "P1", "fecha": "2026-10-10", "molde": []},
        "modelo": {"semilla": 2026, "beta": 6.0, "suavizado": 0.3, "rho": 0.6},
    }
    ets = _etiquetas_dos_examenes(RASGOS_POR_DEFECTO)
    cfg_sin, der_sin = construir_cfg_desde_etiquetas(config, ets)
    cfg_none, der_none = construir_cfg_desde_etiquetas(
        {**config, "modelo": {**config["modelo"], "semivida_semestres": None}}, ets
    )
    assert cfg_sin == cfg_none and der_sin == der_none
    assert "pesos_recencia" not in der_sin
    assert cfg_sin["molde"] == {"A": 1, "B": 1, "C": 2, "D": 2, "E": 1, "F": 1}

    # Con semivida de 1 semestre: examen de 2022-04 (9 semestres antes de 2026-10) pesa ~0.
    cfg_rec, der_rec = construir_cfg_desde_etiquetas(
        {**config, "modelo": {**config["modelo"], "semivida_semestres": 1.0}}, ets
    )
    w = der_rec["pesos_recencia"]
    assert w["P1_2026-04-10"] > w["P1_2022-04-10"]
    edad_nuevo = (date(2026, 10, 10) - date(2026, 4, 10)).days / DIAS_POR_SEMESTRE
    assert w["P1_2026-04-10"] == pytest.approx(0.5**edad_nuevo, abs=1e-4)
    assert cfg_rec["molde"]["E"] > cfg_rec["molde"]["A"]
    assert cfg_rec["molde"]["C"] == pytest.approx(w["P1_2022-04-10"] + w["P1_2026-04-10"], abs=1e-3)

    # La probabilidad de los tipos del examen reciente sube y la de los viejos baja.
    res_sin = corre(cfg_sin, R=6000, R_rejilla=0, semilla=5, malla=None)
    res_rec = corre(cfg_rec, R=6000, R_rejilla=0, semilla=5, malla=None)
    assert res_rec["p_base"]["E"] > res_sin["p_base"]["E"] + 0.02
    assert res_rec["p_base"]["A"] < res_sin["p_base"]["A"] - 0.02


def test_4_2_pesos_recencia_valor_conocido_y_validacion(tmp_path: Path):
    from analisis_profesor.config import leer_config_materia
    from analisis_profesor.modelo import pesos_recencia

    # Una semivida = 2 semestres = 365.25 días: el peso es 0.5; a 4 semestres, 0.25.
    pesos = pesos_recencia(
        {"a": "2026-01-01", "b": "2025-01-01", "c": "2024-01-01", "d": "", "e": "2026-06-01"},
        "2026-01-01",
        2.0,
    )
    assert pesos["a"] == 1.0
    assert pesos["b"] == pytest.approx(0.5 ** (365 / 182.625 / 2.0), abs=1e-9)
    assert pesos["c"] == pytest.approx(0.5 ** (731 / 182.625 / 2.0), abs=1e-9)
    assert pesos["d"] == 1.0  # sin fecha no se penaliza
    assert pesos["e"] == 1.0  # fecha posterior a la de referencia: antigüedad 0
    # Sin fecha de referencia válida se usa el examen más reciente.
    assert pesos_recencia({"a": "2026-01-01", "b": "2025-07-02"}, "", 1.0)["a"] == 1.0

    carpeta = tmp_path / "m"
    carpeta.mkdir()
    base_toml = 'id = "m"\nnombre = "M"\nprofesor = "P"\nsemestre = "2026-I"\n[modelo]\n'
    (carpeta / "materia.toml").write_text(base_toml + "semivida_semestres = 3\n", encoding="utf-8")
    assert leer_config_materia(carpeta)["modelo"]["semivida_semestres"] == 3.0
    (carpeta / "materia.toml").write_text(base_toml + "semilla = 1\n", encoding="utf-8")
    assert "semivida_semestres" not in leer_config_materia(carpeta)["modelo"]
    (carpeta / "materia.toml").write_text(base_toml + "semivida_semestres = 0\n", encoding="utf-8")
    with pytest.raises(ValueError, match="semivida_semestres"):
        leer_config_materia(carpeta)


def test_u10_7_1_p_al_menos_uno_solo_con_repetidos_y_igual_al_recuento_directo():
    """Con `max_por_arquetipo > 1` el JSON trae `p_al_menos_uno`; con 1, nada cambia."""
    from analisis_profesor.modelo import corre

    sin = corre(_cfg_seis_arquetipos({4: 1.0}), R=500, R_rejilla=0, semilla=2, malla=None)
    assert "p_al_menos_uno" not in sin
    explicito = corre(
        _cfg_seis_arquetipos({4: 1.0}, max_por_arquetipo=1),
        R=500,
        R_rejilla=0,
        semilla=2,
        malla=None,
    )
    assert explicito == sin

    cfg = _cfg_seis_arquetipos({9: 1.0}, max_por_arquetipo=3)  # q = 9 > |K| = 6
    out = corre(cfg, R=600, R_rejilla=0, semilla=2, malla=None, devolver_examenes=True)
    sim = out["_examenes"]
    assert len(sim) == 600 and all(len(e) == 9 for e in sim)
    assert any(len(set(e)) < len(e) for e in sim)  # hay repetidos
    for k in out["K"]:
        esperado = round(sum(1 for e in sim if k in e) / len(sim), 3)
        assert out["p_al_menos_uno"][k] == esperado
        assert 0.0 <= out["p_al_menos_uno"][k] <= 1.0
        assert out["p_base"][k] >= out["p_al_menos_uno"][k]  # nº esperado >= prob. de presencia
    assert max(out["p_base"].values()) > 1.0 or sum(out["p_base"].values()) == pytest.approx(
        9.0, abs=0.01
    )
