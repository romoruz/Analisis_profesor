"""Tests de U.11: los comandos de docs/GUIA_NUEVA_MATERIA.md corren sobre `mini` y los
ejemplos de materia.toml por perfil cargan con config.py."""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from analisis_profesor.config import PERFILES_RASGOS, leer_config_materia

RAIZ = Path(__file__).resolve().parents[1]
GUIA = RAIZ / "docs" / "GUIA_NUEVA_MATERIA.md"
EJEMPLOS = RAIZ / "docs" / "ejemplos_materia"

_EVENTO = re.compile(
    r"```bash\n(?P<bash>.*?)```|<!-- ia: (?P<ia>[^>]*?) -->", re.DOTALL
)


def _eventos() -> list[tuple[str, str]]:
    """Secuencia ordenada de ('bash', bloque) y ('ia', archivos que escribe la IA)."""
    texto = GUIA.read_text(encoding="utf-8")
    return [
        ("bash", m.group("bash")) if m.group("bash") is not None else ("ia", m.group("ia"))
        for m in _EVENTO.finditer(texto)
    ]


def _comandos(bloque: str) -> list[list[str]]:
    out = []
    for linea in bloque.splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#"):
            continue
        assert linea.startswith("python ap.py "), f"la guía solo usa `python ap.py ...`: {linea}"
        out.append(linea.split()[2:])
    return out


def test_la_guia_tiene_bloques_y_pasos_de_ia():
    ev = _eventos()
    bash = [b for t, b in ev if t == "bash"]
    comandos = [c[0] for b in bash for c in _comandos(b)]
    esperados = (
        "diagnostico", "ingesta", "chequear-transcripcion", "items", "similitud", "dificultad",
        "modelo", "verificar", "armar", "plan", "ficha",
    )
    for esperado in esperados:
        assert esperado in comandos, esperado
    assert [t for t, _ in ev].count("ia") == 3


def test_los_comandos_de_la_guia_corren_tal_cual_sobre_mini(
    mini_dir: Path, tmp_path: Path
):
    # Zip de ejemplo con los textos de `mini` (lo que el usuario copiaría a entrada/).
    (tmp_path / "entrada").mkdir()
    with zipfile.ZipFile(tmp_path / "entrada" / "mini.zip", "w") as zf:
        for md in sorted((mini_dir / "02_texto").glob("*.md")):
            zf.write(md, md.name)

    def correr(args: list[str]) -> None:
        r = subprocess.run(
            [sys.executable, str(RAIZ / "ap.py"), *args],
            cwd=tmp_path, capture_output=True, text=True, check=False,
        )
        assert r.returncode == 0, (
            f"ap.py {' '.join(args)}\nSTDOUT:\n{r.stdout}\nSTDERR:\n{r.stderr}"
        )

    ejecutados = []
    for tipo, contenido in _eventos():
        if tipo == "ia":
            # Aquí la IA escribe estos archivos: se copian los de la fixture.
            destino = tmp_path / "trabajo" / "mini"
            for nombre in contenido.split():
                origen = mini_dir / nombre
                if origen.is_dir():
                    shutil.copytree(origen, destino / nombre, dirs_exist_ok=True)
                else:
                    shutil.copy2(origen, destino / nombre)
            continue
        for args in _comandos(contenido):
            correr(args)
            ejecutados.append(args[0])
    assert ejecutados[0] == "diagnostico" and ejecutados[-1] == "ficha"
    trabajo = tmp_path / "trabajo" / "mini"
    assert (trabajo / "01_inventario.csv").is_file()
    assert (trabajo / "simulacros.json").is_file()
    assert (trabajo / "entregables" / "FICHA_TECNICA.md").is_file()


def test_hay_un_ejemplo_de_materia_toml_por_perfil():
    perfiles = set(PERFILES_RASGOS)
    archivos = {p.stem for p in EJEMPLOS.glob("*.toml")}
    assert archivos == perfiles
    guia = GUIA.read_text(encoding="utf-8")
    for p in sorted(perfiles):
        assert f"ejemplos_materia/{p}.toml" in guia, f"la guía no enlaza el ejemplo de {p}"


@pytest.mark.parametrize("perfil", sorted(PERFILES_RASGOS))
def test_ejemplo_por_perfil_carga_con_config(perfil: str):
    cfg = leer_config_materia(EJEMPLOS / f"{perfil}.toml")
    assert cfg["perfil"] == perfil
    assert cfg["arquetipos"] and cfg["unidades"]
    if perfil != "general":
        assert cfg["rasgos_perfil"] == list(PERFILES_RASGOS[perfil])
        for rasgo in PERFILES_RASGOS[perfil]:
            assert rasgo in cfg["rasgos"]
