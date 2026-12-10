import json
import shutil
from pathlib import Path

import pytest

from analisis_profesor.armado import armar_simulacros
from analisis_profesor.banco import EjercicioBanco, escribir_banco, verificar_banco
from analisis_profesor.config import _parsear_toml_basico, leer_config_materia
from analisis_profesor.dificultad import calcular_dificultad
from analisis_profesor.esquemas import Etiqueta
from analisis_profesor.etiquetas import escribir_etiquetas, leer_etiquetas
from analisis_profesor.modelo import (
    _crear_rng,
    calcular_modelo,
    construir_cfg_desde_etiquetas,
    corre,
    simula,
    sortea,
)

RAIZ = Path(__file__).resolve().parents[1]


def _preparar_estmat_sintetico(tmp_path: Path) -> tuple[Path, Path]:
    raiz = tmp_path / "trabajo"
    carpeta = raiz / "estmat"
    carpeta.mkdir(parents=True)
    shutil.copy2(RAIZ / "materias" / "estmat" / "materia.toml", carpeta / "materia.toml")

    cfg = leer_config_materia(carpeta)
    rasgos_cfg = cfg["rasgos"]
    rasgos_base = {r: base for r, (_w, base, _mx) in rasgos_cfg.items()}

    arqs = list(cfg["arquetipos"])  # T, A..K
    etiquetas: list[Etiqueta] = []
    # Material en bloques/tareas con pesos suficientes en todos los arquetipos
    for k in arqs:
        for i in range(1, 3):
            etiquetas.append(Etiqueta(item_id=f"B1:{k}{i}", arquetipo=k, rasgos=dict(rasgos_base)))

    # Moldes con T y varios arquetipos (A..G y H..K)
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

    ejercicios: list[EjercicioBanco] = []
    for k in arqs:
        for idx, niv in enumerate(("casi copia", "adaptación", "nueva"), 1):
            for rep in (1, 2):
                ejercicios.append(
                    EjercicioBanco(
                        id=f"E-{k}-{idx}-{rep}",
                        arquetipo=k,
                        nivel=niv,
                        familia=f"fam-{k}-{idx}-{rep}",
                        rasgos=dict(rasgos_base),
                        enunciado=f"Enunciado sintético {k} {niv} {rep}.",
                        solucion=f"Solución sintética {k} {niv} {rep}.",
                        verificacion="assert 1 + 1 == 2",
                    )
                )
    escribir_banco(ejercicios, carpeta / "08_banco.md")
    return raiz, carpeta


def test_leer_config_estmat_restricciones_y_respaldo_puro(mini_dir: Path):
    ruta_estmat = RAIZ / "materias" / "estmat" / "materia.toml"
    cfg = leer_config_materia(ruta_estmat)
    assert cfg["restricciones"] == {
        "obligatorios": ["T"],
        "al_menos_uno_de": [["H", "I", "J", "K"]],
        "a_lo_mas": {"contraste": 2},
        "puntos": {"T": 20.0},
    }
    parsed_puro = _parsear_toml_basico(ruta_estmat.read_text(encoding="utf-8"))
    assert parsed_puro["restricciones"] == {
        "obligatorios": ["T"],
        "al_menos_uno_de": [["H", "I", "J", "K"]],
        "a_lo_mas": {"contraste": 2},
        "puntos": {"T": 20},
    }

    cfg_mini = leer_config_materia(mini_dir)
    assert cfg_mini["restricciones"] == {
        "obligatorios": [],
        "al_menos_uno_de": [],
        "a_lo_mas": {},
        "puntos": {},
    }


def test_estmat_restricciones_simulacion_sorteo_y_armado(tmp_path: Path):
    raiz, carpeta = _preparar_estmat_sintetico(tmp_path)
    calcular_dificultad("estmat", raiz_trabajo=raiz, semilla=2026)

    contraste = {"H", "I", "J", "K"}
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
        assert mod["p_base"]["T"] == 1.0
        assert mod["p_q05"]["T"] == 1.0
        assert mod["p_q95"]["T"] == 1.0
        assert mod["p_min"]["T"] == 1.0
        assert mod["p_max"]["T"] == 1.0
        assert len(mod["sorteos"]) == 5
        for sorteo in mod["sorteos"]:
            arqs_s = [q["arquetipo"] for q in sorteo["preguntas"]]
            assert "T" in arqs_s
            n_contraste = sum(1 for a in arqs_s if a in contraste)
            assert 1 <= n_contraste <= 2

    cfg_mat = leer_config_materia(carpeta)
    ets = leer_etiquetas(carpeta / "05_etiquetas.csv", rasgos=cfg_mat["rasgos"])
    cfg_sim, _ = construir_cfg_desde_etiquetas(cfg_mat, ets)
    for usar_np in (True, False):
        _, examenes_sim = simula(cfg_sim, 200, _crear_rng(2026, usar_numpy=usar_np), guardar=True)
        assert len(examenes_sim) == 200
        assert all(
            "T" in ex and (1 <= sum(1 for a in ex if a in contraste) <= 2)
            for ex in examenes_sim
        )

    verificar_banco("estmat", raiz_trabajo=raiz, timeout_s=10.0)
    sim = armar_simulacros(
        "estmat",
        raiz_trabajo=raiz,
        n_simulacros=5,
        semilla=2026,
        compilar_pdf=False,
    )
    assert len(sim["examenes"]) == 5
    for ex in sim["examenes"]:
        arqs_e = [q["arq"] for q in ex["preguntas"]]
        assert "T" in arqs_e
        assert 1 <= sum(1 for a in arqs_e if a in contraste) <= 2
        pts_t = [q["puntos"] for q in ex["preguntas"] if q["arq"] == "T"]
        assert pts_t == [20.0]
        assert round(sum(q["puntos"] for q in ex["preguntas"]), 2) == 100.0
        assert ex["puntos_total"] == 100.0


def test_sd2_sin_restricciones_reproduce_legacy_exacto():
    import importlib.util

    ruta_sd2 = RAIZ / "legacy" / "estudio_parciales" / "cursos" / "sistemas_dinamicos_ii"
    spec = importlib.util.spec_from_file_location("cfg_p3", ruta_sd2 / "src" / "config_parcial3.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    ref = json.loads((ruta_sd2 / "salidas" / "modelo_parcial3.json").read_text(encoding="utf-8"))
    out = corre(mod.CFG, R=20000, R_rejilla=3000, semilla=2026, malla=mod.MALLA)
    assert out["p_base"] == ref["p_base"]
    assert out["p_min"] == ref["p_min"]
    assert out["p_max"] == ref["p_max"]


def test_restricciones_imposibles_lanzan_error():
    cfg_base = {
        "arquetipos": {"A": ("A", 20), "B": ("B", 20), "C": ("C", 20)},
        "material": {"A": 2.0, "B": 2.0, "C": 2.0},
        "molde": {"A": 1, "B": 1},
        "pi_molde": (1.0, 1.0),
        "N": {2: 1.0},
        "ventana": (20.0, 80.0),
    }

    with pytest.raises(ValueError, match="obligatorios"):
        simula(
            {**cfg_base, "restricciones": {"obligatorios": ["A", "B", "C"]}},
            10,
            _crear_rng(2026),
        )

    with pytest.raises(ValueError, match="al_menos_uno_de"):
        sortea(
            {**cfg_base, "restricciones": {"al_menos_uno_de": [["Z"]]}},
            1,
            2026,
        )

    with pytest.raises(ValueError, match="a_lo_mas"):
        simula(
            {**cfg_base, "grupos": {"g": ["A", "B"]}, "restricciones": {"a_lo_mas": {"otro": 1}}},
            10,
            _crear_rng(2026),
        )

    with pytest.raises(ValueError, match="a_lo_mas"):
        simula(
            {**cfg_base, "grupos": {"g": ["A", "B"]}, "restricciones": {"a_lo_mas": {"g": -1}}},
            10,
            _crear_rng(2026),
        )

    with pytest.raises(ValueError, match="a_lo_mas"):
        simula(
            {
                **cfg_base,
                "grupos": {"g": ["A", "B"]},
                "restricciones": {"obligatorios": ["A", "B"], "a_lo_mas": {"g": 1}},
            },
            10,
            _crear_rng(2026),
        )


def test_a_lo_mas_filtra_examenes_que_sin_tope_excederian_el_grupo():
    cfg_con_grupos = {
        "arquetipos": {
            "A": ("A", 20),
            "B": ("B", 20),
            "H": ("H", 20),
            "I": ("I", 20),
            "J": ("J", 20),
            "K": ("K", 20),
        },
        "material": {"A": 1.0, "B": 1.0, "H": 6.0, "I": 6.0, "J": 6.0, "K": 6.0},
        "molde": {"H": 1, "I": 1, "J": 1, "K": 1},
        "pi_molde": (1.0, 1.0),
        "N": {4: 1.0},
        "ventana": (60.0, 100.0),
        "grupos": {"contraste": ["H", "I", "J", "K"]},
        "restricciones": {"al_menos_uno_de": [["H", "I", "J", "K"]]},
    }
    contraste = {"H", "I", "J", "K"}
    _, sin_tope = simula(cfg_con_grupos, 200, _crear_rng(2026), guardar=True)
    assert any(sum(1 for a in ex if a in contraste) > 2 for ex in sin_tope)

    cfg_con_tope = {
        **cfg_con_grupos,
        "restricciones": {"al_menos_uno_de": [["H", "I", "J", "K"]], "a_lo_mas": {"contraste": 2}},
    }
    for usar_np in (True, False):
        _, con_tope = simula(cfg_con_tope, 200, _crear_rng(2026, usar_numpy=usar_np), guardar=True)
        assert len(con_tope) == 200
        assert all(1 <= sum(1 for a in ex if a in contraste) <= 2 for ex in con_tope)


def test_u10_9_a_lo_mas_acepta_nombre_de_unidad_sin_duplicar_en_grupos():
    """U.10.9: `a_lo_mas` puede usar un nombre de `[unidades]` sin declararlo en `[grupos]`."""
    cfg = {
        "arquetipos": {
            "A": ("A", 20),
            "B": ("B", 20),
            "H": ("H", 20),
            "I": ("I", 20),
            "J": ("J", 20),
            "K": ("K", 20),
        },
        "material": {"A": 1.0, "B": 1.0, "H": 6.0, "I": 6.0, "J": 6.0, "K": 6.0},
        "molde": {"H": 1, "I": 1, "J": 1, "K": 1},
        "pi_molde": (1.0, 1.0),
        "N": {4: 1.0},
        "ventana": (60.0, 100.0),
        "unidades": {"contraste": ["H", "I", "J", "K"]},
        "restricciones": {"a_lo_mas": {"contraste": 2}},
    }
    contraste = {"H", "I", "J", "K"}
    for usar_np in (True, False):
        _, exs = simula(cfg, 200, _crear_rng(2026, usar_numpy=usar_np), guardar=True)
        assert len(exs) == 200
        assert all(sum(1 for a in ex if a in contraste) <= 2 for ex in exs)

    # Un nombre que no está ni en [grupos] ni en [unidades] sigue fallando.
    malo = {**cfg, "restricciones": {"a_lo_mas": {"otro": 1}}}
    with pytest.raises(ValueError, match="a_lo_mas"):
        simula(malo, 10, _crear_rng(1), guardar=True)

    # Si el mismo nombre está en ambos, gana [grupos].
    ambos = {
        **cfg,
        "grupos": {"contraste": ["H", "I"]},
        "restricciones": {"a_lo_mas": {"contraste": 1}},
    }
    _, exs = simula(ambos, 200, _crear_rng(2026), guardar=True)
    assert all(sum(1 for a in ex if a in {"H", "I"}) <= 1 for ex in exs)
    assert any(sum(1 for a in ex if a in {"J", "K"}) == 2 for ex in exs)
