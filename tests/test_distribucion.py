"""Tests de la Fase 5 (distribución): release, skill, instrucciones de GPT/Gem y comandos."""
from __future__ import annotations

import re
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]


# --- 5.1: workflow de release y empaquetado ------------------------------------------------


def test_release_yml_en_tags_v_con_permiso_de_escritura_pytest_y_zip():
    ruta = RAIZ / ".github" / "workflows" / "release.yml"
    assert ruta.is_file(), "Falta .github/workflows/release.yml"
    txt = ruta.read_text(encoding="utf-8")
    assert "tags:" in txt and '"v*"' in txt
    assert "branches:" not in txt  # solo tags
    assert "permissions:" in txt and "contents: write" in txt
    # Orden: pruebas -> empaquetado -> publicación.
    i_pytest = txt.index("run: pytest")
    i_pack = txt.index("scripts/empaquetar_kit.sh")
    i_pub = txt.index("gh release")
    assert i_pytest < i_pack < i_pub
    assert "dist/kit_analisis_profesor.zip" in txt[i_pub:]
    assert "secrets." not in txt.replace("github.token", "")  # sin secretos propios


@pytest.mark.skipif(
    shutil.which("bash") is None or shutil.which("git") is None, reason="sin bash/git"
)
def test_el_zip_del_kit_incluye_distribucion_y_no_legacy_ni_tests():
    r = subprocess.run(
        ["bash", str(RAIZ / "scripts" / "empaquetar_kit.sh")],
        capture_output=True,
        text=True,
        cwd=RAIZ,
        check=False,
    )
    if r.returncode != 0 and "not a git repository" in r.stderr:
        pytest.skip("no es un checkout de git")
    assert r.returncode == 0, r.stderr
    zf = zipfile.ZipFile(RAIZ / "dist" / "kit_analisis_profesor.zip")
    nombres = zf.namelist()
    assert any(n.endswith("/distribucion/README.md") for n in nombres)
    assert not any("/legacy/" in n or "/tests/" in n for n in nombres)


# --- 5.2: Claude Skill ----------------------------------------------------------------------

SKILL = RAIZ / "distribucion" / "claude-skill" / "SKILL.md"
# Lo que `scripts/empaquetar_kit.sh` mete en el zip del kit.
RUTAS_DEL_KIT = ("PROTOCOLO.md", "README.md", "LICENSE", "ap.py", "pyproject.toml", "src",
                 "plantillas", "materias", "distribucion")
PATRON_LLAVE = re.compile(
    r"sk-[A-Za-z0-9_-]{16,}|AIza[0-9A-Za-z_-]{20,}|(?i:api[_-]?key)\s*[:=]\s*['\"]?[A-Za-z0-9]{12,}"
)


def _frontmatter(texto: str) -> dict[str, str]:
    assert texto.startswith("---\n"), "el frontmatter debe abrir en la primera línea"
    cierre = texto.index("\n---\n", 4)
    campos: dict[str, str] = {}
    for linea in texto[4:cierre].splitlines():
        clave, sep, valor = linea.partition(":")
        assert sep, f"línea de frontmatter inválida: {linea!r}"
        campos[clave.strip()] = valor.strip()
    return campos


def test_skill_frontmatter_valido():
    campos = _frontmatter(SKILL.read_text(encoding="utf-8"))
    assert set(campos) == {"name", "description"}
    assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", campos["name"]) and len(campos["name"]) <= 64
    assert 40 <= len(campos["description"]) <= 1024


def test_skill_sin_llaves_de_api():
    assert not PATRON_LLAVE.search(SKILL.read_text(encoding="utf-8"))
    assert PATRON_LLAVE.search("api_key = abcdef1234567890")  # el detector detecta


SALIDAS_DEL_PROTOCOLO = frozenset(
    {"supuestos.md", "FICHA_TECNICA.md", "GUIA_PARCIAL.md", "SIMULACROS.md", "SOLUCIONES.md"}
)


def archivos_citados(texto: str) -> set[str]:
    """Rutas entre comillas invertidas que el documento cita como archivos del kit."""
    out = set()
    for c in re.findall(r"`([^`\s]+)`", texto):
        if c.startswith((".", "http", "trabajo")) or "<" in c or c in SALIDAS_DEL_PROTOCOLO:
            continue
        if "/" in c or re.search(r"\.(?:md|py|toml|sh|zip)$", c):
            out.add(c)
    return out


def test_skill_archivos_citados_existen_en_el_kit():
    texto = SKILL.read_text(encoding="utf-8")
    citados = archivos_citados(texto)
    assert {"PROTOCOLO.md", "ap.py", "scripts/empaquetar_kit.sh"} <= citados
    for ruta in sorted(citados):
        if ruta in ("kit_analisis_profesor.zip", "scripts/empaquetar_kit.sh"):
            continue  # el zip es el kit; el script que lo arma vive en el repo, no dentro
        assert (RAIZ / ruta.rstrip("/")).exists(), f"SKILL.md cita {ruta} y no existe"
        assert ruta.split("/")[0] in RUTAS_DEL_KIT, f"{ruta} no viaja en el kit"
    assert (RAIZ / "scripts" / "empaquetar_kit.sh").is_file()
    assert "python ap.py" in texto


# --- 5.3: Custom GPT y Gem -----------------------------------------------------------------

LIMITE_INSTRUCCIONES = 8000  # caracteres que admite el campo Instructions de un Custom GPT
PLATAFORMAS = ("chatgpt.md", "gemini.md")


def _bloque_instrucciones(texto: str) -> str:
    m = re.search(r"<!-- INSTRUCCIONES -->\n(.*?)\n<!-- /INSTRUCCIONES -->", texto, re.DOTALL)
    assert m, "falta el bloque entre <!-- INSTRUCCIONES --> y <!-- /INSTRUCCIONES -->"
    return m.group(1)


@pytest.mark.parametrize("nombre", PLATAFORMAS)
def test_instrucciones_caben_en_el_limite_de_la_plataforma(nombre: str):
    texto = (RAIZ / "distribucion" / nombre).read_text(encoding="utf-8")
    bloque = _bloque_instrucciones(texto)
    assert 500 < len(bloque) <= LIMITE_INSTRUCCIONES, len(bloque)
    # Remiten al protocolo en vez de copiarlo.
    assert "PROTOCOLO.md" in bloque and "ap.py" in bloque
    assert not PATRON_LLAVE.search(texto)


@pytest.mark.parametrize("nombre", PLATAFORMAS)
def test_archivos_citados_por_gpt_y_gem_existen_en_el_kit(nombre: str):
    texto = (RAIZ / "distribucion" / nombre).read_text(encoding="utf-8")
    citados = archivos_citados(texto)
    assert {"PROTOCOLO.md", "ap.py", "scripts/empaquetar_kit.sh"} <= citados
    for ruta in sorted(citados):
        if ruta in ("kit_analisis_profesor.zip", "scripts/empaquetar_kit.sh"):
            continue
        existe = bool(list(RAIZ.glob(ruta))) if "*" in ruta else (RAIZ / ruta.rstrip("/")).exists()
        assert existe, f"{nombre} cita {ruta} y no existe"
        assert ruta.split("/")[0] in RUTAS_DEL_KIT, f"{ruta} no viaja en el kit"
    # Dice qué cargar como conocimiento.
    assert "Knowledge" in texto and "kit_analisis_profesor.zip" in texto


# --- 5.4: comando /analizar de Claude Code ---------------------------------------------------


def test_comando_analizar_remite_al_protocolo_sin_duplicarlo():
    ruta = RAIZ / ".claude" / "commands" / "analizar.md"
    assert ruta.is_file(), "Falta .claude/commands/analizar.md"
    texto = ruta.read_text(encoding="utf-8")
    assert texto.startswith("---\n") and "description:" in texto.split("\n---\n", 1)[0]
    assert "PROTOCOLO.md" in texto and "$ARGUMENTS" in texto
    # Remite, no copia: es corto y no repite los encabezados ni las reglas del protocolo.
    protocolo = (RAIZ / "PROTOCOLO.md").read_text(encoding="utf-8")
    assert len(texto) < 0.1 * len(protocolo), (len(texto), len(protocolo))
    lineas_protocolo = {ln.strip() for ln in protocolo.splitlines() if len(ln.strip()) > 40}
    copiadas = [ln for ln in texto.splitlines() if ln.strip() in lineas_protocolo]
    assert copiadas == []
    for ruta_citada in archivos_citados(texto):
        if ruta_citada.startswith((".venv", "scripts/")) or "<" in ruta_citada:
            continue
        assert (RAIZ / ruta_citada).exists(), ruta_citada
    assert not PATRON_LLAVE.search(texto)
    assert (RAIZ / "scripts" / "setup.sh").is_file()  # el entorno que menciona
