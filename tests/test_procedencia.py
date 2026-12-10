import shutil
from pathlib import Path

from analisis_profesor.dificultad import CLAVES_CONFIG_USADAS, calcular_dificultad
from analisis_profesor.procedencia import verificar_procedencia_trabajo


def test_u10_9_procedencia_de_dificultad_solo_depende_de_las_claves_que_usa(
    mini_dir: Path, tmp_path: Path
):
    raiz = tmp_path / "trabajo"
    carpeta = raiz / "mini"
    shutil.copytree(mini_dir, carpeta)
    res = calcular_dificultad("mini", raiz_trabajo=raiz, semilla=2026)
    proc = res["procedencia"]
    assert "materia.toml" in proc["entradas_sha256"]
    assert proc["claves_config"]["materia.toml"] == sorted(CLAVES_CONFIG_USADAS)
    assert verificar_procedencia_trabajo(carpeta) == ([], [], [])

    ruta_toml = carpeta / "materia.toml"
    original = ruta_toml.read_text(encoding="utf-8")

    # Añadir [grupos] (y cambiar [modelo] / [objetivo]) no desfasa 06_dificultad.json.
    ruta_toml.write_text(
        original.replace("[modelo]", '[grupos]\ng = ["A", "B"]\n\n[modelo]', 1).replace(
            "beta = 6", "beta = 8", 1
        ),
        encoding="utf-8",
    )
    desfasadas, avisos, errores = verificar_procedencia_trabajo(carpeta)
    assert desfasadas == [] and errores == [] and avisos == []

    # Cambiar [rasgos] sí la desfasa.
    ruta_toml.write_text(
        original.replace("[rasgos]", "[rasgos]\npasos = [1.0, 1, 5]", 1), encoding="utf-8"
    )
    desfasadas, _avisos, errores = verificar_procedencia_trabajo(carpeta)
    assert [(d["salida"], d["entrada"], d["motivo"]) for d in desfasadas] == [
        ("06_dificultad.json", "materia.toml", "modificada")
    ]
    assert errores

    # El resto de las entradas se siguen verificando por archivo completo.
    ruta_toml.write_text(original, encoding="utf-8")
    assert verificar_procedencia_trabajo(carpeta) == ([], [], [])
    csv_ = carpeta / "05_etiquetas.csv"
    csv_.write_text(csv_.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    desfasadas, _, _ = verificar_procedencia_trabajo(carpeta)
    assert {(d["salida"], d["entrada"]) for d in desfasadas} == {
        ("06_dificultad.json", "05_etiquetas.csv")
    }
