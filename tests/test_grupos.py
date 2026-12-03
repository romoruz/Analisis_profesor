import importlib.util
import json
import shutil
from pathlib import Path

import pytest

from analisis_profesor.cli import main
from analisis_profesor.config import _parsear_toml_basico, leer_config_materia
from analisis_profesor.esquemas import Etiqueta
from analisis_profesor.etiquetas import escribir_etiquetas
from analisis_profesor.modelo import calcular_modelo, corre

RAIZ = Path(__file__).resolve().parents[1]


def _preparar_estmat_para_grupos(tmp_path: Path) -> Path:
    raiz = tmp_path / "trabajo"
    carpeta = raiz / "estmat"
    carpeta.mkdir(parents=True)
    shutil.copy2(RAIZ / "materias" / "estmat" / "materia.toml", carpeta / "materia.toml")

    cfg = leer_config_materia(carpeta)
    rasgos_cfg = cfg["rasgos"]
    rasgos_base = {r: base for r, (_w, base, _mx) in rasgos_cfg.items()}
    arqs = list(cfg["arquetipos"])

    etiquetas: list[Etiqueta] = []
    for k in arqs:
        for i in (1, 2):
            etiquetas.append(Etiqueta(item_id=f"B1:{k}{i}", arquetipo=k, rasgos=dict(rasgos_base)))

    moldes_arqs = {
        "P1_2022": ["T", "A", "B", "C", "D"],
        "P1_2023": ["T", "A", "C", "E", "H"],
        "P1_2025": ["T", "B", "D", "F", "I"],
        "P1_2026": ["T", "C", "E", "G", "J"],
        "P2_2025": ["T", "F", "G", "H", "K"],
        "P2_2026": ["T", "E", "F", "I", "K", "A"],
    }
    niveles = ("casi copia", "adaptación", "nueva")
    idx_niv = 0
    for doc_id, lista_k in moldes_arqs.items():
        for q_idx, k in enumerate(lista_k, 1):
            etiquetas.append(
                Etiqueta(
                    item_id=f"{doc_id}:Q{q_idx}",
                    arquetipo=k,
                    fuente=f"B1:{k}1",
                    nivel=niveles[idx_niv % 3],
                    rasgos=dict(rasgos_base),
                )
            )
            idx_niv += 1
    escribir_etiquetas(carpeta / "05_etiquetas.csv", etiquetas, rasgos_cfg)
    return raiz


def test_leer_config_grupos_estmat_y_mini(mini_dir: Path):
    ruta_estmat = RAIZ / "materias" / "estmat" / "materia.toml"
    cfg = leer_config_materia(ruta_estmat)
    esperado = {
        "estimacion_puntual": ["B", "C", "D", "E"],
        "intervalos": ["F", "G"],
        "contraste": ["H", "I", "J", "K"],
    }
    assert cfg["grupos"] == esperado
    puro = _parsear_toml_basico(ruta_estmat.read_text(encoding="utf-8"))
    assert puro["grupos"] == esperado
    assert leer_config_materia(mini_dir)["grupos"] == {}


def test_estmat_p_grupos_contraste_es_uno(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
):
    raiz = _preparar_estmat_para_grupos(tmp_path)
    for usar_np in (True, False):
        mod = calcular_modelo(
            "estmat",
            raiz_trabajo=raiz,
            semilla=2026,
            n_simulaciones=600,
            n_rejilla=60,
            n_sorteos=5,
            usar_numpy=usar_np,
        )
        pg = mod["p_grupos"]
        assert set(pg) == {"estimacion_puntual", "intervalos", "contraste"}
        con = pg["contraste"]
        assert con["arquetipos"] == ["H", "I", "J", "K"]
        assert con["p_base"] == 1.0
        assert con["p_q05"] == 1.0
        assert con["p_q95"] == 1.0
        assert con["p_min"] == 1.0
        assert con["p_max"] == 1.0
        assert con["n_simulaciones"] == 600
        assert con["combinaciones_rejilla"] == 27

        for clave in ("estimacion_puntual", "intervalos"):
            g = pg[clave]
            assert 0.0 <= g["p_q05"] <= g["p_q95"] <= 1.0
            assert 0.0 <= g["p_min"] <= g["p_max"] <= 1.0
            assert 0.0 <= g["p_base"] <= 1.0

    monkeypatch.chdir(tmp_path)
    rc = main(["modelo", "estmat", "--simulaciones", "300", "--rejilla", "30", "--sorteos", "3"])
    assert rc == 0
    salida = capsys.readouterr().out
    assert "Grupo contraste: base=1.000" in salida


def test_sd2_grupo_demostraciones_en_09_y_regresion_exacta():
    ruta_sd2 = RAIZ / "legacy" / "estudio_parciales" / "cursos" / "sistemas_dinamicos_ii"
    spec = importlib.util.spec_from_file_location("cfg_p3", ruta_sd2 / "src" / "config_parcial3.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    ref = json.loads((ruta_sd2 / "salidas" / "modelo_parcial3.json").read_text(encoding="utf-8"))
    cfg_con_grupo = {**mod.CFG, "grupos": {"demostraciones": ["G", "H"]}}
    out = corre(
        cfg_con_grupo,
        R=20000,
        R_rejilla=3000,
        semilla=2026,
        malla=mod.MALLA,
        incluir_intervalos=True,
    )

    assert out["p_base"] == ref["p_base"]
    assert out["p_min"] == ref["p_min"]
    assert out["p_max"] == ref["p_max"]

    dem = out["p_grupos"]["demostraciones"]
    assert dem["arquetipos"] == ["G", "H"]
    assert 0.85 <= dem["p_base"] <= 0.95
    assert 0.0 <= dem["p_q05"] <= dem["p_q95"] <= 1.0
    assert 0.0 <= dem["p_min"] <= dem["p_max"] <= 1.0
    assert dem["n_simulaciones"] == 20000
    assert dem["combinaciones_rejilla"] == 27
