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
        sin_fechas.replace("protocolo v8", "protocolo")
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
