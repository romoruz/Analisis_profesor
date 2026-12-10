import json
import re
import shutil
from pathlib import Path

import pytest

from analisis_profesor.cli import main
from analisis_profesor.config import RASGOS_LEGACY_SD2, leer_config_materia
from analisis_profesor.dificultad import calcular_dificultad
from analisis_profesor.esquemas import Etiqueta
from analisis_profesor.etiquetas import convertir_legacy_csv, escribir_etiquetas
from analisis_profesor.modelo import calcular_modelo
from analisis_profesor.plan import calcular_plan

RAIZ = Path(__file__).resolve().parents[1]

_RE_ENCABEZADO_SECCION = re.compile(r"^##\s+[1-7]\.\s+.*$", re.MULTILINE)
_RE_FECHA = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
_RE_ID_ITEM = re.compile(r"\b[A-Za-z][A-Za-z0-9_.-]*:(?:[A-Za-z]?\d+[a-z]{0,2})\b")
_RE_NUMERO = re.compile(r"(?<![A-Za-z_])[-+]?\d+(?:\.\d+)?")


def _recolectar_numeros_json(obj: object, destino: set[float]) -> None:
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        destino.add(round(float(obj), 6))
        return
    if isinstance(obj, list):
        for el in obj:
            _recolectar_numeros_json(el, destino)
    elif isinstance(obj, dict):
        for val in obj.values():
            _recolectar_numeros_json(val, destino)


def _extraer_numeros_ficha_datos(texto: str) -> list[float]:
    sin_sec = _RE_ENCABEZADO_SECCION.sub("", texto)
    sin_ids = _RE_ID_ITEM.sub(" ", sin_sec)
    sin_fechas = _RE_FECHA.sub(" ", sin_ids)
    sin_fijos = (
        re.sub(r"protocolo v\d+", "protocolo", sin_fechas)
        .replace("Intervalo 90 %", "Intervalo")
        .replace("P(≥ 50 %)", "P_umbral")
        .replace("P(≥ 50 % de los puntos)", "P_umbral")
    )
    return [round(float(m.group(0)), 6) for m in _RE_NUMERO.finditer(sin_fijos)]


def _verificar_numeros_en_jsons(carpeta: Path, ruta_ficha: Path) -> None:
    numeros_json: set[float] = set()
    for nombre in (
        "04_similitud.json",
        "06_dificultad.json",
        "07_modelo.json",
        "11_plan.json",
        "simulacros.json",
    ):
        ruta = carpeta / nombre
        if ruta.is_file():
            _recolectar_numeros_json(json.loads(ruta.read_text(encoding="utf-8")), numeros_json)

    # También las claves enteras de [formato.preguntas] de materia.toml (p. ej. "4", "5", "6")
    cfg = leer_config_materia(carpeta)
    for k_preg in cfg["formato"]["preguntas"]:
        numeros_json.add(round(float(k_preg), 6))

    texto = ruta_ficha.read_text(encoding="utf-8")
    numeros_ficha = _extraer_numeros_ficha_datos(texto)
    assert numeros_ficha, "La ficha debe contener cifras"
    faltantes = [n for n in numeros_ficha if n not in numeros_json]
    assert not faltantes, f"Números en ficha sin respaldo en JSON de entrada: {faltantes}"


def _verificar_secciones_1_a_7(texto: str) -> None:
    for titulo in (
        "## 1. Formato esperado del examen",
        "## 2. Temas",
        "## 3. Grupos (al menos una pregunta del grupo)",
        "## 4. Exámenes más probables",
        "## 5. Plan de cobertura (qué estudiar primero)",
        "## 6. Ejercicios prioritarios por tema",
        "## 7. Tu desempeño (si hay calificaciones)",
    ):
        assert titulo in texto, f"Falta sección {titulo}"


def test_ficha_tecnica_mini_con_calificaciones_y_cli(
    mini_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
):
    from analisis_profesor.ficha import generar_ficha_tecnica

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
    calcular_plan("mini", raiz_trabajo=raiz)

    ruta_ficha = generar_ficha_tecnica("mini", raiz_trabajo=raiz, fecha="2026-12-04")
    assert ruta_ficha == carpeta / "entregables" / "FICHA_TECNICA.md"
    assert ruta_ficha.is_file()

    texto = ruta_ficha.read_text(encoding="utf-8")
    generar_ficha_tecnica("mini", raiz_trabajo=raiz, fecha="2026-12-04")
    assert ruta_ficha.read_text(encoding="utf-8") == texto
    _verificar_secciones_1_a_7(texto)
    _verificar_numeros_en_jsons(carpeta, ruta_ficha)

    mod = json.loads((carpeta / "07_modelo.json").read_text(encoding="utf-8"))
    for k in mod["K"]:
        assert f"| {k} | {mod['nombres'][k]} | {mod['p_base'][k]:.3f} |" in texto

    # Verifica orden de prioridad en sección 6 para A: T1:1 es fuente de examen, T2:3 es resto
    linea_a = next(ln for ln in texto.splitlines() if ln.startswith("- **A:**"))
    assert "fuentes de examen (`T1:1`)" in linea_a
    assert "resto (`T2:3`)" in linea_a

    # Sección 7 incluye desempeño de mini (tiene calificaciones en P1_2026-04-15)
    assert "P1_2026" not in texto or "Puntos perdidos" in texto
    assert "| F | 2.0 | 2.5 | 80.0 |" in texto or "| F | 2 | 2.5 | 80" in texto

    monkeypatch.chdir(tmp_path)
    assert main(["ficha", "mini"]) == 0
    salida = capsys.readouterr().out
    assert "FICHA_TECNICA.md" in salida


def test_ficha_tecnica_sd2_desde_legacy_y_toml_sd2(tmp_path: Path):
    from analisis_profesor.ficha import generar_ficha_tecnica

    ruta_sd2 = RAIZ / "legacy" / "estudio_parciales" / "cursos" / "sistemas_dinamicos_ii"
    raiz = tmp_path / "trabajo"
    carpeta = raiz / "sd2"
    carpeta.mkdir(parents=True)

    convertir_legacy_csv(ruta_sd2 / "rasgos_dificultad.csv", carpeta / "05_etiquetas.csv")
    txt_toml = (RAIZ / "materias" / "sd2" / "materia.toml").read_text(encoding="utf-8")
    txt_toml = txt_toml.replace('molde = []', 'molde = ["P2_2020-04-29", "P2_2026-10-19"]', 1)
    rasgos_txt = "\n".join(
        f"{k} = [{w}, {b}, {mx}]" for k, (w, b, mx) in RASGOS_LEGACY_SD2.items()
    )
    txt_toml = txt_toml.replace("[rasgos]", f"[rasgos]\n{rasgos_txt}", 1)
    (carpeta / "materia.toml").write_text(txt_toml, encoding="utf-8")

    calcular_dificultad("sd2", raiz_trabajo=raiz, semilla=2026)
    calcular_modelo(
        "sd2",
        raiz_trabajo=raiz,
        semilla=2026,
        n_simulaciones=400,
        n_rejilla=40,
        n_sorteos=5,
    )
    calcular_plan("sd2", raiz_trabajo=raiz)

    ruta_ficha = generar_ficha_tecnica("sd2", raiz_trabajo=raiz)
    texto = ruta_ficha.read_text(encoding="utf-8")
    _verificar_secciones_1_a_7(texto)
    _verificar_numeros_en_jsons(carpeta, ruta_ficha)
    assert "Sistemas Dinámicos II" in texto


def test_ficha_tecnica_estmat_con_grupos_y_restricciones(tmp_path: Path):
    from analisis_profesor.ficha import generar_ficha_tecnica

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
        etiquetas.append(
            Etiqueta(
                item_id=f"B1:{k}2",
                arquetipo=k,
                fuente=f"B1:{k}1",
                nivel="casi copia",
                rasgos=dict(base_vals),
            )
        )
        etiquetas.append(
            Etiqueta(
                item_id=f"B2:{k}1",
                arquetipo=k,
                fuente=f"B1:{k}1",
                nivel="adaptación",
                rasgos=dict(base_vals),
            )
        )
        etiquetas.append(Etiqueta(item_id=f"B3:{k}1", arquetipo=k, rasgos=dict(base_vals)))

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

    # Modificamos estmat sintético para que las tareas NO tengan `nivel` (como en datos reales)
    # y dependan de `04_similitud.json` para clasificar casi copias y adaptaciones.
    etiquetas_sin_nivel_tarea: list[Etiqueta] = []
    for k in arqs:
        etiquetas_sin_nivel_tarea.append(
            Etiqueta(item_id=f"B1:{k}1", arquetipo=k, rasgos=dict(base_vals))
        )
        etiquetas_sin_nivel_tarea.append(
            Etiqueta(item_id=f"B1:{k}2", arquetipo=k, rasgos=dict(base_vals))
        )
        etiquetas_sin_nivel_tarea.append(
            Etiqueta(item_id=f"B2:{k}1", arquetipo=k, rasgos=dict(base_vals))
        )
        etiquetas_sin_nivel_tarea.append(
            Etiqueta(item_id=f"B3:{k}1", arquetipo=k, rasgos=dict(base_vals))
        )
    etiquetas_sin_nivel_tarea.extend(
        et for et in etiquetas if et.item_id.startswith(("P1_", "P2_"))
    )
    escribir_etiquetas(carpeta / "05_etiquetas.csv", etiquetas_sin_nivel_tarea, rasgos_cfg)

    sim_04 = {
        "umbral_copia": 0.5,
        "linea_base": {"n_items": 20, "n_pares": 190, "media": 0.1, "p95": 0.24},
        "preguntas_examen": {
            "P1_2022:Q2": {
                "mas_parecidos": [["B1:A2", 0.72], ["B2:A1", 0.35], ["B3:A1", 0.12]],
                "clasificacion": "casi copia",
                "linea_base_p95": 0.24,
            },
            "P2_2026:Q5": {
                "mas_parecidos": [["B2:G1", 0.41], ["B1:C2", 0.61], ["B2:E1", 0.29]],
                "clasificacion": "adaptación",
                "linea_base_p95": 0.24,
            },
        },
        "tareas_entre_si": {},
    }
    (carpeta / "04_similitud.json").write_text(json.dumps(sim_04), encoding="utf-8")

    calcular_dificultad("estmat", raiz_trabajo=raiz, semilla=2026)
    calcular_modelo(
        "estmat",
        raiz_trabajo=raiz,
        semilla=2026,
        n_simulaciones=400,
        n_rejilla=40,
        n_sorteos=5,
    )
    calcular_plan("estmat", raiz_trabajo=raiz)

    ruta_ficha = generar_ficha_tecnica("estmat", raiz_trabajo=raiz)
    texto = ruta_ficha.read_text(encoding="utf-8")
    _verificar_secciones_1_a_7(texto)
    _verificar_numeros_en_jsons(carpeta, ruta_ficha)

    assert "contraste" in texto
    linea_a = next(ln for ln in texto.splitlines() if ln.startswith("- **A:**"))
    assert "fuentes de examen (`B1:A1`)" in linea_a
    assert "casi copias (`B1:A2`)" in linea_a
    assert "adaptaciones (`B2:A1`)" in linea_a
    assert "resto (`B3:A1`)" in linea_a
    for arq_req in ("C", "E", "G"):
        linea_k = next(ln for ln in texto.splitlines() if ln.startswith(f"- **{arq_req}:**"))
        assert "casi copias (—), adaptaciones (—)" not in linea_k

    # H.1: `07_modelo.json` contiene `esperadas_por_unidad` antes de la tabla de arquetipos
    mod_est = json.loads((carpeta / "07_modelo.json").read_text(encoding="utf-8"))
    esp_u = mod_est["esperadas_por_unidad"]
    assert set(esp_u) == set(cfg["unidades"])
    assert 1.0 <= esp_u["contraste"]["q05"] <= esp_u["contraste"]["q95"] <= 2.0
    assert texto.index("### Preguntas esperadas por unidad") < texto.index("| Tipo | Tema |")


def test_ficha_puntos_total_aviso_optativas_y_segmentacion(tmp_path: Path):
    from analisis_profesor.ficha import generar_ficha_tecnica
    from analisis_profesor.segmentacion import segmentar_carpeta

    raiz = tmp_path / "trabajo"
    carpeta = raiz / "opt"
    (carpeta / "02_texto").mkdir(parents=True)
    # 1) Examen con pregunta optativa segmentada: no debe inflar el total (queda en 100)
    (carpeta / "02_texto" / "P1_2026-04-01.md").write_text(
        "# Materia - P1 - 2026-04-01\n"
        "tipo: examen\n"
        "duracion_min: 90\n\n"
        "## Pregunta 1 (25 puntos)\nP1.\n\n"
        "## Pregunta 2 (25 puntos)\nP2.\n\n"
        "## Pregunta 3 (25 puntos)\nP3.\n\n"
        "## Pregunta 4 (25 puntos)\nP4.\n\n"
        "## Pregunta 5 (20 puntos, optativa)\nExtra optativa.\n",
        encoding="utf-8",
    )
    items_seg = segmentar_carpeta("opt", raiz_trabajo=raiz)
    q5 = next(it for it in items_seg if it.id == "P1_2026-04-01:Q5")
    assert q5.optativa is True
    assert next(it for it in items_seg if it.id == "P1_2026-04-01:Q4").optativa is False
    # La optativa Q5 tampoco infla la suma del molde en modelo/plan
    from analisis_profesor.modelo import derivar_puntos_molde

    ets_opt = [
        Etiqueta(item_id=f"P1_2026-04-01:Q{i}", arquetipo=arq, nivel="nueva")
        for i, arq in enumerate(("A", "B", "C", "D", "E"), start=1)
    ]
    molde_opt = derivar_puntos_molde(
        items_seg, ets_opt, ["P1_2026-04-01"], ["A", "B", "C", "D", "E"]
    )
    assert molde_opt["total"] == 100.0

    # 2) Caso sin puntos_total en materia.toml y moldes sumando 120 (sin marca optativa) -> aviso
    raiz2 = tmp_path / "trab_aviso"
    c2 = raiz2 / "aviso"
    (c2 / "02_texto").mkdir(parents=True)
    (c2 / "02_texto" / "P1_2026-04-01.md").write_text(
        "# Materia - P1 - 2026-04-01\n"
        "tipo: examen\n"
        "duracion_min: 90\n\n"
        "## Pregunta 1 (30 puntos)\nP1.\n\n"
        "## Pregunta 2 (30 puntos)\nP2.\n\n"
        "## Pregunta 3 (30 puntos)\nP3.\n\n"
        "## Pregunta 4 (30 puntos)\nP4.\n",
        encoding="utf-8",
    )
    segmentar_carpeta("aviso", raiz_trabajo=raiz2)
    toml_base = (
        'id = "aviso"\n'
        'nombre = "Aviso Optativas"\n'
        'semestre = "2026-I"\n\n'
        "[objetivo]\n"
        'parcial = "P1"\n'
        'molde = ["P1_2026-04-01"]\n\n'
        "[formato]\n"
        'preguntas = { "4" = 1.0 }\n'
        "minutos = [60, 120]\n\n"
        "[arquetipos]\n"
        'A = ["A", 20]\n'
        'B = ["B", 20]\n'
        'C = ["C", 20]\n'
        'D = ["D", 20]\n'
    )
    (c2 / "materia.toml").write_text(toml_base, encoding="utf-8")
    cfg2 = leer_config_materia(c2)
    rasgos_b = {r: b for r, (_w, b, _mx) in cfg2["rasgos"].items()}
    ets2 = [
        Etiqueta(item_id="P1_2026-04-01:Q1", arquetipo="A", nivel="nueva", rasgos=rasgos_b),
        Etiqueta(item_id="P1_2026-04-01:Q2", arquetipo="B", nivel="nueva", rasgos=rasgos_b),
        Etiqueta(item_id="P1_2026-04-01:Q3", arquetipo="C", nivel="nueva", rasgos=rasgos_b),
        Etiqueta(item_id="P1_2026-04-01:Q4", arquetipo="D", nivel="nueva", rasgos=rasgos_b),
    ]
    escribir_etiquetas(c2 / "05_etiquetas.csv", ets2, cfg2["rasgos"])
    calcular_dificultad("aviso", raiz_trabajo=raiz2, semilla=2026)
    calcular_modelo(
        "aviso", raiz_trabajo=raiz2, semilla=2026, n_simulaciones=200, n_rejilla=20, n_sorteos=1
    )
    calcular_plan("aviso", raiz_trabajo=raiz2)
    f_aviso = generar_ficha_tecnica("aviso", raiz_trabajo=raiz2).read_text(encoding="utf-8")
    assert "los moldes suman 120; ¿hay preguntas optativas?" in f_aviso

    # 3) Con puntos_total = 100 en materia.toml -> manda 100 sobre 120 y desaparece el aviso
    (c2 / "materia.toml").write_text(
        toml_base.replace("minutos = [60, 120]", "minutos = [60, 120]\npuntos_total = 100"),
        encoding="utf-8",
    )
    plan_fijo = calcular_plan("aviso", raiz_trabajo=raiz2)
    assert plan_fijo["total_puntos_esperados"] == 100.0
    f_sin_aviso = generar_ficha_tecnica("aviso", raiz_trabajo=raiz2).read_text(encoding="utf-8")
    assert "los moldes suman" not in f_sin_aviso
    assert "| 100 |" in f_sin_aviso

    proto = (RAIZ / "PROTOCOLO.md").read_text(encoding="utf-8")
    assert "(optativa)" in proto


def test_unidades_config_modelo_y_bitacora_claude_gemini(tmp_path: Path):
    from analisis_profesor.ficha import generar_ficha_tecnica

    cfg_estmat = leer_config_materia(RAIZ / "materias" / "estmat" / "materia.toml")
    assert cfg_estmat["unidades"]["contraste"] == ["H", "I", "J", "K"]
    assert leer_config_materia(RAIZ / "materias" / "sd2" / "materia.toml")["unidades"] == {
        "potencial": ["A"],
        "bifurcacion": ["B", "C", "E"],
        "polares": ["D"],
        "orbitas_periodicas": ["F"],
        "demostraciones": ["G", "H"],
        "existencia_unicidad": ["I"],
        "lyapunov": ["J"],
    }

    # Validación de [unidades]: arquetipo desconocido o duplicado falla
    bad_toml = tmp_path / "bad.toml"
    bad_toml.write_text(
        '[arquetipos]\nA = ["A", 20]\n[unidades]\nu1 = ["Z"]\n', encoding="utf-8"
    )
    with pytest.raises(ValueError, match="unidades"):
        leer_config_materia(bad_toml)

    bad_toml.write_text(
        '[arquetipos]\nA = ["A", 20]\n[unidades]\nu1 = ["A"]\nu2 = ["A"]\n', encoding="utf-8"
    )
    with pytest.raises(ValueError, match="unidades"):
        leer_config_materia(bad_toml)

    # Verifica sobre ambos 07_modelo.json históricos (Claude y Gemini) contra la bitácora (±0.01)
    pred = json.loads(
        (RAIZ / "predicciones" / "estmat" / "final_2026-12-01.json").read_text(encoding="utf-8")
    )
    bitacora = {
        "claude": {
            "teoria": 0.51,
            "muestreo_suficiencia": 0.94,
            "estimacion_puntual": 0.93,
            "cicr_rao_blackwell": 0.52,
            "intervalos": 0.94,
            "contraste": 1.29,
        },
        "gemini": {
            "teoria": 0.70,
            "muestreo_suficiencia": 0.91,
            "estimacion_puntual": 0.89,
            "cicr_rao_blackwell": 0.73,
            "intervalos": 1.43,
            "contraste": 1.33,
        },
    }

    for ia in ("claude", "gemini"):
        raiz = tmp_path / ia
        carp = raiz / "estmat"
        carp.mkdir(parents=True)
        arqs_ia = pred["corridas"][ia]["arquetipos"]
        p_base_ia = pred["corridas"][ia]["p_base"]
        mapa_u = pred["mapa_unidades"][ia]

        lineas_toml = [
            'id = "estmat"',
            'nombre = "Estadística Matemática"',
            'semestre = "Otoño 2026"',
            "[objetivo]",
            'parcial = "final"',
            "[formato]",
            'preguntas = { "5" = 0.6, "6" = 0.4 }'
            if ia == "claude"
            else 'preguntas = { "6" = 1.0 }',
            "puntos_total = 100",
            "[arquetipos]",
            *[f'{k} = ["{v}", 30]' for k, v in arqs_ia.items()],
            "[unidades]",
            *[f"{u} = {json.dumps(lst)}" for u, lst in mapa_u.items()],
        ]
        (carp / "materia.toml").write_text("\n".join(lineas_toml) + "\n", encoding="utf-8")

        # 07_modelo.json sin `esperadas_por_unidad` (formato previo a H.1)
        mod_hist = {
            "semilla": 2026,
            "n_simulaciones": 20000,
            "n_examenes_molde": 6,
            "exploratorio": True,
            "K": list(arqs_ia),
            "nombres": arqs_ia,
            "minutos": {k: 30.0 for k in arqs_ia},
            "ventana_minutos": [120.0, 165.0],
            "p_base": p_base_ia,
            "p_q05": p_base_ia,
            "p_q95": p_base_ia,
            "p_min": pred["corridas"][ia]["p_min"],
            "p_max": pred["corridas"][ia]["p_max"],
            "combinaciones_top": [],
            "p_grupos": {},
        }
        (carp / "07_modelo.json").write_text(json.dumps(mod_hist), encoding="utf-8")
        (carp / "06_dificultad.json").write_text(
            json.dumps({"objetivo": {k: {"objetivo": 2.0} for k in arqs_ia}}),
            encoding="utf-8",
        )
        (carp / "11_plan.json").write_text(
            json.dumps(
                {
                    "total_puntos_esperados": 100.0,
                    "filas": [
                        {
                            "orden": i,
                            "arquetipo": k,
                            "horas": 2.0,
                            "horas_acumuladas": 2.0 * i,
                            "puntos_esperados": 10.0,
                            "pct_puntos_acumulado": round(100.0 * i / len(arqs_ia), 2),
                            "p_al_menos_50_pct": 0.5,
                            "ic_p_al_menos_50_pct": [0.4, 0.6],
                        }
                        for i, k in enumerate(arqs_ia, start=1)
                    ],
                }
            ),
            encoding="utf-8",
        )

        ruta_f = generar_ficha_tecnica("estmat", raiz_trabajo=raiz, fecha="2026-12-01")
        ficha_txt = ruta_f.read_text(encoding="utf-8")
        idx_unidad = ficha_txt.index("| Unidad |")
        idx_arq = ficha_txt.index("| Tipo | Tema | p(sale) |")
        assert idx_unidad < idx_arq

        for u_nom, esp_bit in bitacora[ia].items():
            fila_u = next(ln for ln in ficha_txt.splitlines() if ln.startswith(f"| {u_nom} |"))
            valor = float(fila_u.split("|")[3].strip())
            assert abs(valor - esp_bit) <= 0.01, f"{ia}/{u_nom}: {valor} vs {esp_bit}"


def test_4_1_ficha_muestra_intervalo_creible_de_cada_arquetipo(mini_dir: Path, tmp_path: Path):
    from analisis_profesor.ficha import generar_ficha_tecnica

    raiz = tmp_path / "trabajo"
    carpeta = raiz / "mini"
    shutil.copytree(mini_dir, carpeta)
    calcular_dificultad("mini", raiz_trabajo=raiz, semilla=2026)
    mod = calcular_modelo(
        "mini", raiz_trabajo=raiz, semilla=2026, n_simulaciones=500, n_rejilla=40, n_sorteos=3
    )
    calcular_plan("mini", raiz_trabajo=raiz)
    texto = generar_ficha_tecnica("mini", raiz_trabajo=raiz, fecha="2026-12-04").read_text(
        encoding="utf-8"
    )
    for k in mod["K"]:
        assert f"[{mod['p_q05'][k]:.3f}, {mod['p_q95'][k]:.3f}]" in texto, k
