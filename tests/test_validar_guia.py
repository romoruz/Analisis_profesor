import json
import shutil
from pathlib import Path

import pytest

from analisis_profesor.cli import main
from analisis_profesor.modelo import calcular_modelo
from analisis_profesor.segmentacion import segmentar_carpeta


def _preparar_mini_con_modelo(mini_dir: Path, tmp_path: Path):
    raiz_trabajo = tmp_path / "trabajo"
    carpeta = raiz_trabajo / "mini"
    shutil.copytree(mini_dir, carpeta)
    items = segmentar_carpeta("mini", raiz_trabajo=raiz_trabajo)
    modelo = calcular_modelo(
        "mini",
        raiz_trabajo=raiz_trabajo,
        semilla=2026,
        n_simulaciones=500,
        n_rejilla=100,
        n_sorteos=5,
    )
    return raiz_trabajo, carpeta, items, modelo


def _formatear_guia(
    modelo: dict,
    evidencias: list[str],
    *,
    porcentajes: bool = False,
    cabecera_ic: str = "Intervalo 90 %",
    excluir_k: str | None = None,
    alterar_k: str | None = None,
    ev_sin_id_k: str | None = None,
    cuerpo_extra: str = "",
) -> str:
    orden_k = sorted(modelo["K"], key=lambda k: modelo["p_min"][k], reverse=True)
    filas: list[str] = []
    for idx, k in enumerate(orden_k):
        if k == excluir_k:
            continue
        p = modelo["p_base"][k]
        q05, q95 = modelo["p_q05"][k], modelo["p_q95"][k]
        mn, mx = modelo["p_min"][k], modelo["p_max"][k]
        if k == alterar_k:
            p = 0.01 if p > 0.2 else 0.99
            q05 = 0.01 if q05 > 0.2 else 0.50
            q95 = 0.99 if q95 < 0.8 else 0.10
            mn = 0.01 if mn > 0.2 else 0.60
            mx = 0.99 if mx < 0.8 else 0.65

        if porcentajes:
            p_txt = f"{round(p * 100)} %"
            ic_txt = f"{round(q05 * 100)}–{round(q95 * 100)} %"
            sens_txt = f"[{round(mn * 100)} %, {round(mx * 100)} %]"
        else:
            p_txt = f"{p:.2f}"
            ic_txt = f"[{q05:.2f}, {q95:.2f}]"
            sens_txt = f"[{mn:.2f}, {mx:.2f}]"

        ev = "clase" if k == ev_sin_id_k else evidencias[idx % len(evidencias)]
        nombre = modelo["nombres"][k]
        filas.append(f"| {k} | {nombre} | {p_txt} | {ic_txt} | {sens_txt} | {ev} |")

    ej1 = evidencias[0]
    ej2 = evidencias[min(1, len(evidencias) - 1)]
    return "\n".join(
        [
            "# Guía del P1: Mini curso (Prof. Mini)",
            "",
            "## 0. Ficha de ejecución",
            "- Protocolo v6, modo reducido",
            "- Referencia: https://ejemplo.org:8080/doc generado a las 12:30 (IC:90%).",
            "",
            "## 1. Qué entra y qué supuse",
            "Entran los temas del temario.",
            "",
            "## 2. Cómo examina este profesor",
            f"### Reciclaje\nSimilitud fuerte entre {ej1} y {ej2}.",
            "",
            "## 3. Temas por probabilidad",
            f"| Tipo | Descripción | p | {cabecera_ic} | Mín-máx sensibilidad | Evidencia (ids) |",
            "|---|---|---|---|---|---|",
            *filas,
            "",
            "## 4. Lista de estudio literal",
            f"- Revisar `{ej1}` y `{ej2}`.{cuerpo_extra}",
            "",
            "## 5. Plan de estudio hasta el 2026-05-01",
            "Repasar primero el material literal.",
            "",
            "## 6. Limitaciones",
            "Muestra pequeña.",
            "",
        ]
    )


def test_validar_guia_valida_decimales_y_porcentajes(
    mini_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
):
    from analisis_profesor.validacion_guia import validar_guia

    raiz_trabajo, carpeta, items, modelo = _preparar_mini_con_modelo(mini_dir, tmp_path)
    evidencias = [it.id for it in items if not it.padre_id]
    assert evidencias

    entregables = carpeta / "entregables"
    entregables.mkdir(parents=True, exist_ok=True)
    ruta_guia = entregables / "GUIA_PARCIAL.md"
    ruta_guia.write_text(_formatear_guia(modelo, evidencias), encoding="utf-8")

    res = validar_guia("mini", raiz_trabajo=raiz_trabajo)
    assert res["valida"] is True
    assert res["ids_inexistentes"] == []
    assert res["discrepancias_modelo"] == []
    assert res["arquetipos_faltantes"] == []
    assert res["filas_sin_evidencia"] == []
    assert res["temas_validados"] == len(modelo["K"])

    ruta_json = carpeta / "09_validacion_guia.json"
    assert ruta_json.is_file()
    assert json.loads(ruta_json.read_text(encoding="utf-8")) == res

    monkeypatch.chdir(tmp_path)
    assert main(["validar-guia", "mini"]) == 0
    salida = capsys.readouterr().out
    assert "VÁLIDA" in salida

    ruta_pct = tmp_path / "guia_porcentajes.md"
    ruta_pct.write_text(_formatear_guia(modelo, evidencias, porcentajes=True), encoding="utf-8")
    res_pct = validar_guia("mini", raiz_trabajo=raiz_trabajo, ruta_guia=ruta_pct)
    assert res_pct["valida"] is True
    assert main(["validar-guia", "mini", "--guia", str(ruta_pct)]) == 0


def test_validar_guia_detecta_errores_y_cli_devuelve_1(
    mini_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from analisis_profesor.validacion_guia import validar_guia

    raiz_trabajo, carpeta, items, modelo = _preparar_mini_con_modelo(mini_dir, tmp_path)
    evidencias = [it.id for it in items if not it.padre_id]
    k0 = modelo["K"][0]
    k_ultimo = modelo["K"][-1]

    # (a) IDs inventados sin falsos positivos en URL ni hora
    guia_ids = tmp_path / "guia_ids.md"
    guia_ids.write_text(
        _formatear_guia(
            modelo,
            ["P1_2024-01-01:Q4", *evidencias[1:]],
            cuerpo_extra=" También ver T9:99.",
        ),
        encoding="utf-8",
    )
    res_ids = validar_guia("mini", raiz_trabajo=raiz_trabajo, ruta_guia=guia_ids)
    assert res_ids["valida"] is False
    assert res_ids["ids_inexistentes"] == ["P1_2024-01-01:Q4", "T9:99"]

    # (b) Cifras alteradas respecto a 07_modelo.json
    guia_cifras = tmp_path / "guia_cifras.md"
    guia_cifras.write_text(_formatear_guia(modelo, evidencias, alterar_k=k0), encoding="utf-8")
    res_cifras = validar_guia("mini", raiz_trabajo=raiz_trabajo, ruta_guia=guia_cifras)
    assert res_cifras["valida"] is False
    campos_malos = {d["campo"] for d in res_cifras["discrepancias_modelo"]}
    assert {"p", "intervalo_90", "sensibilidad"}.issubset(campos_malos)

    # (c) Cabecera de intervalo incorrecta (95 % cuando el modelo es 5-95 %)
    guia_cab = tmp_path / "guia_cab.md"
    guia_cab.write_text(
        _formatear_guia(modelo, evidencias, cabecera_ic="Intervalo 95 %"), encoding="utf-8"
    )
    res_cab = validar_guia("mini", raiz_trabajo=raiz_trabajo, ruta_guia=guia_cab)
    assert res_cab["valida"] is False
    assert any("95" in err and "90" in err for err in res_cab["errores"])

    # (d) Fila sin id existente en Evidencia
    guia_sin_ev = tmp_path / "guia_sin_ev.md"
    guia_sin_ev.write_text(
        _formatear_guia(modelo, evidencias, ev_sin_id_k=k0), encoding="utf-8"
    )
    res_sin_ev = validar_guia("mini", raiz_trabajo=raiz_trabajo, ruta_guia=guia_sin_ev)
    assert res_sin_ev["valida"] is False
    assert res_sin_ev["filas_sin_evidencia"] == [k0]

    # (e) Arquetipo faltante en la tabla
    guia_falta = tmp_path / "guia_falta.md"
    guia_falta.write_text(_formatear_guia(modelo, evidencias, excluir_k=k_ultimo), encoding="utf-8")
    res_falta = validar_guia("mini", raiz_trabajo=raiz_trabajo, ruta_guia=guia_falta)
    assert res_falta["valida"] is False
    assert res_falta["arquetipos_faltantes"] == [k_ultimo]

    # (f) CLI devuelve 1 ante guía inválida o inexistente
    monkeypatch.chdir(tmp_path)
    assert main(["validar-guia", "mini", "--guia", str(guia_cifras)]) == 1
    assert main(["validar-guia", "mini", "--guia", str(tmp_path / "no_existe.md")]) == 1


def test_procedencia_y_desfase_detectado_por_validar_guia(
    mini_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
):
    from analisis_profesor.armado import armar_simulacros
    from analisis_profesor.banco import verificar_banco
    from analisis_profesor.dificultad import calcular_dificultad
    from analisis_profesor.similitud import calcular_similitud
    from analisis_profesor.validacion_guia import validar_guia

    raiz_trabajo, carpeta, items, modelo = _preparar_mini_con_modelo(mini_dir, tmp_path)
    calcular_similitud("mini", raiz_trabajo=raiz_trabajo)
    calcular_dificultad("mini", raiz_trabajo=raiz_trabajo, semilla=2026)
    modelo = calcular_modelo(
        "mini",
        raiz_trabajo=raiz_trabajo,
        semilla=2026,
        n_simulaciones=500,
        n_rejilla=100,
        n_sorteos=5,
    )
    verificar_banco("mini", raiz_trabajo=raiz_trabajo, timeout_s=10.0)
    armar_simulacros(
        "mini", raiz_trabajo=raiz_trabajo, semilla=2026, n_simulacros=5, compilar_pdf=False
    )

    evidencias = [it.id for it in items if not it.padre_id]
    entregables = carpeta / "entregables"
    entregables.mkdir(parents=True, exist_ok=True)
    ruta_guia = entregables / "GUIA_PARCIAL.md"
    ruta_guia.write_text(_formatear_guia(modelo, evidencias), encoding="utf-8")

    esperadas = {
        "04_similitud.json": {"03_items.jsonl"},
        "06_dificultad.json": {"materia.toml", "03_items.jsonl", "05_etiquetas.csv"},
        "07_modelo.json": {
            "materia.toml",
            "03_items.jsonl",
            "04_similitud.json",
            "05_etiquetas.csv",
        },
        "simulacros.json": {
            "materia.toml",
            "06_dificultad.json",
            "07_modelo.json",
            "08_banco.md",
            "08_verificacion.json",
        },
    }
    for nombre_json, reqs in esperadas.items():
        data = json.loads((carpeta / nombre_json).read_text(encoding="utf-8"))
        proc = data.get("procedencia", {})
        hashes = proc.get("entradas_sha256", {})
        assert reqs.issubset(set(hashes))
        assert all(isinstance(h, str) and len(h) == 64 for h in hashes.values())

    res_ok = validar_guia("mini", raiz_trabajo=raiz_trabajo)
    assert res_ok["valida"] is True
    assert res_ok["salidas_desfasadas"] == []

    # Criterio Acepta: editar 05_etiquetas.csv después de dificultad y re-correr modelo + armado
    ruta_et = carpeta / "05_etiquetas.csv"
    txt_et = ruta_et.read_text(encoding="utf-8")
    assert "T1:1,A,,,2,0,1" in txt_et
    ruta_et.write_text(txt_et.replace("T1:1,A,,,2,0,1", "T1:1,A,,,3,0,1", 1), encoding="utf-8")

    modelo2 = calcular_modelo(
        "mini",
        raiz_trabajo=raiz_trabajo,
        semilla=2026,
        n_simulaciones=500,
        n_rejilla=100,
        n_sorteos=5,
    )
    armar_simulacros(
        "mini", raiz_trabajo=raiz_trabajo, semilla=2026, n_simulacros=5, compilar_pdf=False
    )
    ruta_guia.write_text(_formatear_guia(modelo2, evidencias), encoding="utf-8")

    res_desf = validar_guia("mini", raiz_trabajo=raiz_trabajo)
    assert res_desf["valida"] is False
    pares_desf = {(d["salida"], d["entrada"], d["motivo"]) for d in res_desf["salidas_desfasadas"]}
    assert pares_desf == {("06_dificultad.json", "05_etiquetas.csv", "modificada")}
    assert any(
        "06_dificultad.json" in err and "05_etiquetas.csv" in err for err in res_desf["errores"]
    )

    monkeypatch.chdir(tmp_path)
    assert main(["validar-guia", "mini"]) == 1
    salida = capsys.readouterr().out
    assert "desfasadas: 1" in salida

    # Modificar 03_items.jsonl tras similitud y 08_banco.md tras armado
    ruta_items = carpeta / "03_items.jsonl"
    ruta_items.write_text(ruta_items.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    ruta_banco = carpeta / "08_banco.md"
    ruta_banco.write_text(ruta_banco.read_text(encoding="utf-8") + "\n", encoding="utf-8")

    res_multi = validar_guia("mini", raiz_trabajo=raiz_trabajo)
    assert res_multi["valida"] is False
    salidas_vistas = {(d["salida"], d["entrada"]) for d in res_multi["salidas_desfasadas"]}
    assert ("04_similitud.json", "03_items.jsonl") in salidas_vistas
    assert ("simulacros.json", "08_banco.md") in salidas_vistas


def _preparar_guia_completa_base(
    mini_dir: Path, tmp_path: Path
) -> tuple[Path, Path, dict, Path, Path]:
    from analisis_profesor.banco import EjercicioBanco, escribir_banco, verificar_banco

    raiz_trabajo, carpeta, _items, modelo = _preparar_mini_con_modelo(mini_dir, tmp_path)
    ruta_10_md = carpeta / "10_verificacion_guia.md"
    escribir_banco(
        [
            EjercicioBanco(id="EJ-1", arquetipo="A", verificacion="assert 1 + 1 == 2"),
            EjercicioBanco(id="EJ-2", arquetipo="B", verificacion="assert 2 * 3 == 6"),
            EjercicioBanco(id="EJ-MAN", arquetipo="F", verificacion="manual"),
        ],
        ruta_10_md,
    )
    verificar_banco("mini", raiz_trabajo=raiz_trabajo, ruta_banco=ruta_10_md, timeout_s=10.0)

    dir_completa = carpeta / "entregables" / "guia_completa"
    dir_completa.mkdir(parents=True, exist_ok=True)
    plantilla_tex = (
        Path(__file__).resolve().parents[1] / "plantillas" / "guia_completa" / "guia.tex"
    )
    txt_guia = plantilla_tex.read_text(encoding="utf-8").replace(
        "% \\input{cap_01}", "\\input{cap_01}", 1
    )
    (dir_completa / "guia.tex").write_text(txt_guia, encoding="utf-8")

    p_a = modelo["p_base"]["A"]
    cap_01 = dir_completa / "cap_01.tex"
    cap_01.write_text(
        "\n".join(
            [
                "\\chapter{Grados y árboles}",
                f"\\begin{{enelexamen}}{{{p_a:.3f}}}{{P1\\_2025-04-10:Q1, T1:1}}",
                "Aparece con frecuencia.",
                "\\end{enelexamen}",
                "\\begin{ejemplo}{Parcial 1 2025 (P1_2025-04-10:Q1)}",
                "Enunciado.\\solucion Solución.\\verificado",
                "\\end{ejemplo}",
                "\\begin{ejemplo}{propio}",
                "Propio.\\solucion Solución.\\verificado",
                "\\end{ejemplo}",
                "\\begin{ejemplo}{Demostración (T1:3)}",
                "Prueba sin marca automática.",
                "\\end{ejemplo}",
                "",
            ]
        ),
        encoding="utf-8",
    )
    return raiz_trabajo, carpeta, modelo, dir_completa, cap_01


def test_validar_guia_completa_valida_tex_y_verificado(
    mini_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
):
    from analisis_profesor.validacion_guia import validar_guia_completa

    raiz_trabajo, carpeta, _modelo, _dir_c, _cap = _preparar_guia_completa_base(mini_dir, tmp_path)

    res = validar_guia_completa("mini", raiz_trabajo=raiz_trabajo)
    assert res["valida"] is True
    assert res["errores"] == []
    assert res["n_enelexamen"] == 1
    assert res["n_ejemplos"] == 3
    assert res["n_verificado"] == 2
    assert res["bloques_ok"] == 2
    assert res["ids_inexistentes"] == []
    assert (carpeta / "09_validacion_guia_completa.json").is_file()

    monkeypatch.chdir(tmp_path)
    assert main(["validar-guia", "mini", "--completa"]) == 0
    salida = capsys.readouterr().out
    assert "VÁLIDA" in salida
    assert "2/2" in salida


def test_validar_guia_completa_detecta_p_erronea_ids_inexistentes_y_exceso_verificado(
    mini_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from analisis_profesor.validacion_guia import validar_guia_completa

    raiz_trabajo, _carpeta, modelo, dir_c, cap_01 = _preparar_guia_completa_base(
        mini_dir, tmp_path
    )
    p_a = modelo["p_base"]["A"]
    p_mala = 0.05 if p_a > 0.3 else 0.95

    # 1. p de enelexamen fuera de tolerancia
    cap_01.write_text(
        f"\\begin{{enelexamen}}{{{p_mala:.3f}}}{{P1_2025-04-10:Q1}}\\end{{enelexamen}}\n",
        encoding="utf-8",
    )
    res_p = validar_guia_completa("mini", raiz_trabajo=raiz_trabajo)
    assert res_p["valida"] is False
    assert res_p["discrepancias_enelexamen"]

    # 2. id inexistente en enelexamen
    cap_01.write_text(
        f"\\begin{{enelexamen}}{{{p_a:.3f}}}{{P1_2099-01-01:Q9}}\\end{{enelexamen}}\n",
        encoding="utf-8",
    )
    res_id_enel = validar_guia_completa("mini", raiz_trabajo=raiz_trabajo)
    assert res_id_enel["valida"] is False
    assert "P1_2099-01-01:Q9" in res_id_enel["ids_inexistentes"]

    # 3. ejemplo de examen con id inexistente y otro de examen sin id
    cap_01.write_text(
        "\\begin{ejemplo}{Parcial 1 2025 (P1_2099-01-01:Q9)}\\end{ejemplo}\n"
        "\\begin{ejemplo}{Examen final sin codigo}\\end{ejemplo}\n",
        encoding="utf-8",
    )
    res_ej = validar_guia_completa("mini", raiz_trabajo=raiz_trabajo)
    assert res_ej["valida"] is False
    assert len(res_ej["ejemplos_invalidos"]) == 2

    # 4. más \verificado que bloques OK (2 automáticos OK + 1 manual -> límite es 2, 3 falla)
    cap_01.write_text(
        "\\begin{ejemplo}{propio}Uno.\\verificado\\end{ejemplo}\n"
        "\\begin{ejemplo}{propio}Dos.\\verificado\\end{ejemplo}\n"
        "\\begin{ejemplo}{propio}Tres.\\verificado\\end{ejemplo}\n",
        encoding="utf-8",
    )
    res_ver = validar_guia_completa("mini", raiz_trabajo=raiz_trabajo)
    assert res_ver["valida"] is False
    assert res_ver["n_verificado"] == 3
    assert res_ver["bloques_ok"] == 2

    monkeypatch.chdir(tmp_path)
    assert main(["validar-guia", "mini", "--completa"]) == 1

    shutil.rmtree(dir_c)
    assert main(["validar-guia", "mini", "--completa"]) == 1


def test_r3_3_cobertura_verificacion_simulado_y_ejemplos(mini_dir: Path, tmp_path: Path):
    """Criterio U.7 / R3.3: reporta resultados numéricos sin \\verificado en simulado y ejemplos."""
    from analisis_profesor.validacion_guia import validar_guia_completa

    raiz_trabajo, _carpeta, _modelo, dir_c, cap_01 = _preparar_guia_completa_base(
        mini_dir, tmp_path
    )
    cap_01.write_text(
        "\\begin{ejemplo}{propio}\n"
        "Calcule la media.\n"
        "\\solucion $\\bar x = 3.2500$. \\verificado\n"
        "\\end{ejemplo}\n"
        "\\begin{ejemplo}{Tarea (T1:1)}\n"
        "Calcule el valor crítico.\n"
        "\\solucion $t_{12, 0.95} = 1.7823$, margen $= 0.4512$.\n"
        "\\end{ejemplo}\n"
        "\\begin{ejemplo}{propio}\n"
        "Demuestre que $X$ es suficiente.\n"
        "\\solucion Por factorización $L = g(T,\\theta)h(x)$.\n"
        "\\end{ejemplo}\n",
        encoding="utf-8",
    )
    (dir_c / "cap_simulado.tex").write_text(
        "\\chapter{Examen final simulado}\n"
        "\\section{Soluciones del examen simulado}\\label{sec:solsim}\n"
        "\\textbf{P1.} (a) $I_n = n$. (b) Sin cálculo numérico.\n\n"
        "\\textbf{P4.} (a) $s_p^2 = 1.6125$. \\verificado "
        "(b) $s_1^2/s_2^2 = 2.40$; IC $= (0.729, 8.82)$.\n\n"
        "\\textbf{P5.} (a) $f_1/f_0 = e^{x-1/2}$. "
        "(b) $k = 1.6449$; potencia $= 1 - \\Phi(k-1) = \\Phi(0.3551) = 0.6388$.\n",
        encoding="utf-8",
    )

    res = validar_guia_completa("mini", raiz_trabajo=raiz_trabajo)
    sin_ver = res["sin_verificar"]
    refs = {(x["origen"], x["referencia"]) for x in sin_ver}
    assert ("ejemplo", "Tarea (T1:1)") in refs
    assert ("cap_simulado", "P4(b)") in refs
    assert ("cap_simulado", "P5(b)") in refs
    # Los verificados y los puramente simbólicos NO aparecen en sin_verificar
    assert ("cap_simulado", "P4(a)") not in refs
    assert ("cap_simulado", "P1(a)") not in refs
    assert ("ejemplo", "propio") not in refs
    assert res["n_sin_verificar"] == len(sin_ver)
    assert res["n_resultados_sin_verificar"] >= 5


def test_r3_3_fixture_claude_ronda3_en_ci_y_casos_borde(mini_dir: Path, tmp_path: Path):
    """Criterio Acepta R3.3 / U.7 en CI (fixture Claude r3) + casos borde de formatos LaTeX."""
    from analisis_profesor.validacion_guia import validar_guia_completa

    raiz_trabajo, _carpeta, _modelo, dir_c, cap_01 = _preparar_guia_completa_base(
        mini_dir, tmp_path
    )
    fixture_claude = (
        Path(__file__).resolve().parent
        / "fixtures"
        / "guia_completa"
        / "cap_simulado_claude_r3.tex"
    )
    (dir_c / "cap_simulado.tex").write_text(
        fixture_claude.read_text(encoding="utf-8"), encoding="utf-8"
    )
    cap_01.write_text("", encoding="utf-8")

    res = validar_guia_completa("mini", raiz_trabajo=raiz_trabajo)
    refs_sim = {x["referencia"] for x in res["sin_verificar"] if x["origen"] == "cap_simulado"}
    assert {"P4(a)", "P4(b)", "P5(b)"} <= refs_sim

    # Casos borde: formato Gemini (Problema N + enumerate), \verificado final por pregunta,
    # intervalos con \left[...\right], fracciones/enteros y \textbf{Solución.}
    (dir_c / "cap_simulado.tex").write_text(
        "\\section{Soluciones detalladas}\n"
        "\\begin{enumerate}\n"
        "\\item \\textbf{Problema 1:}\n"
        "\\begin{enumerate}\n"
        "  \\item IC $= \\left[0.2441, 1.5399\\right]$.\n"
        "  \\item $\\det(A) = -6$, $p = \\frac{3}{8}$.\n"
        "\\end{enumerate}\n"
        "\\item \\textbf{Problema 2:}\n"
        "\\begin{enumerate}\n"
        "  \\item $\\bar x = 3.25$.\n"
        "  \\item Conclusión cualitativa. \\verificado\n"
        "\\end{enumerate}\n"
        "\\end{enumerate}\n",
        encoding="utf-8",
    )
    cap_01.write_text(
        "\\begin{ejemplo}{propio}\n"
        "Con $\\bar x = 5.2$, demuestre que es insesgado.\n"
        "\\textbf{Solución.} $E[\\bar X] = \\mu$.\n"
        "\\end{ejemplo}\n",
        encoding="utf-8",
    )
    res2 = validar_guia_completa("mini", raiz_trabajo=raiz_trabajo)
    refs2 = {(x["origen"], x["referencia"]) for x in res2["sin_verificar"]}
    assert ("cap_simulado", "P1(a)") in refs2
    assert ("cap_simulado", "P1(b)") in refs2
    assert ("cap_simulado", "P2(a)") not in refs2  # cubierto por \verificado al final de P2
    assert ("ejemplo", "propio") not in refs2  # datos solo en enunciado, solución simbólica

    # Resultado al final de $...$ seguido de prosa + sublista itemize dentro de enumerate
    (dir_c / "cap_simulado.tex").write_text(
        "\\section{Soluciones}\n"
        "\\begin{enumerate}\n"
        "\\item \\textbf{Problema 1:}\n"
        "\\begin{enumerate}\n"
        "  \\item Supuestos:\n"
        "  \\begin{itemize}\\item Independencia.\\item Normalidad.\\end{itemize}\n"
        "  \\item Se obtiene $z = 1.96$ y se rechaza $H_0$.\n"
        "\\end{enumerate}\n"
        "\\end{enumerate}\n",
        encoding="utf-8",
    )
    res3 = validar_guia_completa("mini", raiz_trabajo=raiz_trabajo)
    refs3 = {(x["origen"], x["referencia"]) for x in res3["sin_verificar"]}
    assert refs3 == {("cap_simulado", "P1(b)")}


@pytest.mark.real
def test_r3_3_guia_claude_ronda3_detecta_p5b_sin_verificar(tmp_path: Path):
    """Criterio Acepta R3.3 / U.7: en la guía real de Claude ronda 3, P5(b) sale sin verificar."""
    import os

    from analisis_profesor.validacion_guia import validar_guia_completa

    ruta_env = os.environ.get("AP_ESTMAT_CLAUDE_R3")
    origen = (
        Path(ruta_env)
        if ruta_env
        else Path.home() / "Descargas" / "trabajo_estmat" / "estmat"
    )
    if not (origen / "entregables" / "guia_completa" / "cap_simulado.tex").is_file():
        pytest.skip(f"No existe la guía real de Claude ronda 3 en {origen}")

    raiz = tmp_path / "trabajo"
    shutil.copytree(origen, raiz / "estmat")
    res = validar_guia_completa("estmat", raiz_trabajo=raiz)
    refs_sim = {
        x["referencia"] for x in res["sin_verificar"] if x["origen"] == "cap_simulado"
    }
    assert "P5(b)" in refs_sim
    p5b = next(
        x for x in res["sin_verificar"]
        if x["origen"] == "cap_simulado" and x["referencia"] == "P5(b)"
    )
    assert p5b["n_resultados_numericos"] >= 2
