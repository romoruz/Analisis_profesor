"""Tests de la Fase 5 (distribución): release, skill, instrucciones de GPT/Gem y comandos."""
from __future__ import annotations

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
