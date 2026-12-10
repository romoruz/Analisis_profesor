"""CLI de `ap.py`. Un subcomando por paso [script] de PROTOCOLO.md. Solo librería estándar aquí.

Los subcomandos PENDIENTE los implementa el agente de código según docs/ROADMAP.md.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import platform
import shutil
import sys
from collections import Counter
from pathlib import Path

from analisis_profesor import __version__

PENDIENTES: dict[str, tuple[str, str]] = {}

LIBRERIAS = {  # nombre de import: para qué sirve
    "numpy": "obligatoria para el modo completo",
    "scipy": "obligatoria para el modo completo (pruebas, bootstrap)",
    "sklearn": "opcional: TF-IDF rápido (si falta, versión en Python puro)",
    "sympy": "opcional: verificación simbólica y similitud de fórmulas",
    "fitz": "opcional: texto de PDF con PyMuPDF",
    "pypdf": "opcional: texto de PDF (alternativa)",
    "pdfplumber": "opcional: texto de PDF (alternativa)",
}


def diagnostico() -> dict:
    libs = {n: importlib.util.find_spec(n) is not None for n in LIBRERIAS}
    pdf = [n for n in ("fitz", "pypdf", "pdfplumber") if libs[n]]
    herramientas = {h: shutil.which(h) is not None for h in ("pdftotext", "pdflatex")}
    modo = "completo" if libs["numpy"] and libs["scipy"] else "reducido"
    return {
        "version_kit": __version__,
        "python": platform.python_version(),
        "python_ok": sys.version_info >= (3, 10),
        "librerias": libs,
        "herramientas": herramientas,
        "lector_pdf": pdf[0] if pdf else ("pdftotext" if herramientas["pdftotext"] else None),
        "modo": modo,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="ap.py", description="Kit de análisis de profesor")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("version")
    sub.add_parser("diagnostico", help="qué modo del PROTOCOLO se puede usar aquí")
    s_ingesta = sub.add_parser(
        "ingesta", help="zip -> 00_crudo, 01_inventario.csv, 02_texto/, pendientes"
    )
    s_ingesta.add_argument("zip", help="ruta al archivo .zip con el material")
    s_ingesta.add_argument("--materia", "-m", default="", help="id corto para trabajo/<id>/")
    s_items = sub.add_parser("items", help="02_texto/*.md -> 03_items.jsonl")
    s_items.add_argument("materia", help="id de la materia en trabajo/<id>/")
    s_chq = sub.add_parser(
        "chequear-transcripcion",
        help="02_texto/*.md: LaTeX balanceado, puntos, numeración continua y [ilegible]",
    )
    s_chq.add_argument("materia", help="id de la materia en trabajo/<id>/")
    s_sim = sub.add_parser("similitud", help="03_items.jsonl -> 04_similitud.json")
    s_sim.add_argument("materia", help="id de la materia en trabajo/<id>/")
    s_sim.add_argument(
        "--limpiar-latex",
        action="store_true",
        help="quita LaTeX estructural y muletillas de examen en inglés antes de comparar",
    )
    s_sim.add_argument(
        "--fusion",
        action="store_true",
        help="además funde TF-IDF, MinHash y fórmulas con control BH -> 04_similitud_fusion.json",
    )
    s_sim.add_argument("--alfa", type=float, default=0.05, help="FDR de --fusion (defecto 0.05)")
    s_sim.add_argument(
        "--formulas",
        action="store_true",
        help="además compara las fórmulas LaTeX por estructura -> 04_similitud_formulas.json",
    )
    s_arq = sub.add_parser(
        "sugerir-arquetipos",
        help="03_items.jsonl -> 05_arquetipos_sugeridos.json (unidades del temario, TF-IDF + Ward)",
    )
    s_arq.add_argument("materia", help="id de la materia en trabajo/<id>/")
    s_arq.add_argument(
        "--k", type=int, default=None, help="número de unidades (defecto: [unidades] o silueta)"
    )
    s_arq.add_argument("--semilla", type=int, default=2026, help="semilla para desempates")
    s_plant = sub.add_parser(
        "plantilla-etiquetas", help="03_items.jsonl -> 05_etiquetas.csv con una fila por ítem"
    )
    s_plant.add_argument("materia", help="id de la materia en trabajo/<id>/")
    s_plant.add_argument(
        "--sobrescribir", action="store_true", help="regenera todas las filas desde cero"
    )
    s_acu = sub.add_parser("acuerdo", help="consistencia entre pasadas de 05_etiquetas.csv")
    s_acu.add_argument("materia", help="id de la materia en trabajo/<id>/")
    s_acu.add_argument("--contra", default=None, help="CSV externo para comparar contra pasada 1")
    s_acu.add_argument("--semilla", type=int, default=2026, help="semilla bootstrap")
    s_dif = sub.add_parser("dificultad", help="05_etiquetas.csv -> 06_dificultad.json")
    s_dif.add_argument("materia", help="id de la materia en trabajo/<id>/")
    s_dif.add_argument("--semilla", type=int, default=2026, help="semilla bootstrap/permutación")
    s_mod = sub.add_parser("modelo", help="05_etiquetas.csv + materia.toml -> 07_modelo.json")
    s_mod.add_argument("materia", help="id de la materia en trabajo/<id>/")
    s_mod.add_argument("--semilla", type=int, default=None, help="semilla Monte Carlo")
    s_mod.add_argument("--simulaciones", type=int, default=20_000, help="réplicas base (R)")
    s_mod.add_argument("--rejilla", type=int, default=3_000, help="réplicas por punto de malla")
    s_mod.add_argument("--sorteos", type=int, default=5, help="número de simulacros sorteados")
    s_mod.add_argument(
        "--fecha",
        default=None,
        help="fecha de la predicción AAAA-MM-DD para el diario (por defecto hoy)",
    )
    s_ver = sub.add_parser("verificar", help="ejecuta los bloques `verificacion` de 08_banco.md")
    s_ver.add_argument("materia", help="id de la materia en trabajo/<id>/")
    s_ver.add_argument("--timeout", type=float, default=15.0, help="límite por ejercicio (s)")
    s_ver.add_argument("--id", dest="ids", action="append", help="solo verificar IDs indicados")
    s_ver.add_argument(
        "--archivo",
        default=None,
        help="archivo markdown alternativo a 08_banco.md (ej. 10_verificacion_guia.md)",
    )
    s_arm = sub.add_parser("armar", help="arma simulacros y genera entregables")
    s_arm.add_argument("materia", help="id de la materia en trabajo/<id>/")
    s_arm.add_argument("--n", type=int, default=5, help="número de simulacros a generar")
    s_arm.add_argument("--semilla", type=int, default=2026, help="semilla para desempate")
    s_arm.add_argument("--tolerancia", type=float, default=1.0, help="banda ± de dificultad")
    s_arm.add_argument("--sin-pdf", action="store_true", help="no compilar simulacros.tex a PDF")
    s_val = sub.add_parser("validar-guia", help="verifica citas y cifras de GUIA_PARCIAL.md")
    s_val.add_argument("materia", help="id de la materia en trabajo/<id>/")
    s_val.add_argument("--guia", default=None, help="ruta alternativa a GUIA_PARCIAL.md o dir .tex")
    s_val.add_argument(
        "--completa",
        action="store_true",
        help="revisa los .tex de entregables/guia_completa/ (G.9)",
    )
    s_val.add_argument(
        "--tolerancia", type=float, default=0.011, help="tolerancia numérica contra 07_modelo.json"
    )
    s_plan = sub.add_parser("plan", help="07_modelo.json + 06_dificultad.json -> 11_plan.json")
    s_plan.add_argument("materia", help="id de la materia en trabajo/<id>/")
    s_plan.add_argument(
        "--ponderar-desempeno",
        action="store_true",
        help="multiplica puntos esperados por (1 + fracción perdida) si hay calificaciones",
    )
    s_plan.add_argument(
        "--dias", type=int, default=None, help="días del calendario de estudio (mínimo 3)"
    )
    s_plan.add_argument(
        "--fecha-inicio", default="", help="fecha inicial AAAA-MM-DD para etiquetar días del plan"
    )
    s_ficha = sub.add_parser("ficha", help="JSONs -> entregables/FICHA_TECNICA.md")
    s_ficha.add_argument("materia", help="id de la materia en trabajo/<id>/")
    s_vene = sub.add_parser(
        "verificar-enunciados",
        help="recalcula cuantiles, probabilidades e intervalos de SIMULACROS.md y guías (H.3)",
    )
    s_vene.add_argument("materia", help="id de la materia en trabajo/<id>/")
    s_vene.add_argument("--archivo", default=None, help="ruta alternativa al archivo a revisar")
    s_vene.add_argument(
        "--tolerancia", type=float, default=5e-4, help="tolerancia máxima frente a scipy"
    )
    s_eval = sub.add_parser(
        "evaluar",
        help="puntúa una predicción congelada contra el examen real etiquetado (H.4)",
    )
    s_eval.add_argument("materia", help="id de la materia en trabajo/<id>/")
    s_eval.add_argument("examen", help="id de examen en 05_etiquetas.csv o ruta a JSON etiquetado")
    s_eval.add_argument(
        "--prediccion", default=None, help="ruta alternativa al JSON de predicción congelada"
    )
    s_back = sub.add_parser(
        "backtesting",
        help="predice exámenes históricos sin fuga y compara contra líneas base (H.5 / U.8)",
    )
    s_back.add_argument("materia", help="id de la materia bajo trabajo/ (o --raiz)")
    s_back.add_argument("--raiz", default="trabajo", help="carpeta raíz (defecto: trabajo)")
    s_back.add_argument("--semilla", type=int, default=None, help="semilla base reproducible")
    s_back.add_argument("--simulaciones", type=int, default=10_000, help="réplicas base (R)")
    s_back.add_argument("--rejilla", type=int, default=2_000, help="réplicas por malla")
    s_back.add_argument("--remuestras", type=int, default=10_000, help="réplicas bootstrap BCa")
    s_back.add_argument(
        "--restricciones-siempre",
        action="store_true",
        help="aplica [restricciones] incluso a exámenes de parcial distinto al configurado",
    )
    s_con = sub.add_parser(
        "consenso",
        help="compara 2+ corridas por unidad y acuerdo de reciclaje -> 12_consenso.json",
    )
    s_con.add_argument(
        "trabajos",
        nargs="+",
        help="carpetas (o IDs bajo trabajo/) de las corridas a comparar (mínimo 2)",
    )
    s_con.add_argument(
        "--salida",
        default=None,
        help="ruta de salida alternativa (por defecto <trabajo1>/12_consenso.json)",
    )
    s_con.add_argument("--semilla", type=int, default=2026, help="semilla para IC bootstrap de α")
    s_con.add_argument("--remuestras", type=int, default=2000, help="réplicas bootstrap para α")
    for nombre, (_fase, ayuda) in PENDIENTES.items():
        s = sub.add_parser(nombre, help=ayuda)
        s.add_argument("args", nargs="*")
    a = p.parse_args(argv)

    if a.cmd == "version":
        print(__version__)
        return 0
    if a.cmd == "diagnostico":
        d = diagnostico()
        print(json.dumps(d, indent=2, ensure_ascii=False))
        print(f"\nModo del PROTOCOLO: {d['modo'].upper()}")
        if not d["lector_pdf"]:
            print("Sin lector de PDF: transcribe los PDFs mirándolos (paso 2).")
        return 0
    if a.cmd == "ingesta":
        ruta_zip = Path(a.zip)
        if not ruta_zip.is_file():
            print(f"Error: no existe el archivo {ruta_zip}", file=sys.stderr)
            return 1
        materia = a.materia or ruta_zip.stem
        from analisis_profesor.ingesta import ingestar

        docs = ingestar(ruta_zip, materia)
        n_pend = sum(1 for d in docs if d.necesita_transcripcion)
        print(f"Ingesta completa en trabajo/{materia}/: {len(docs)} archivos, {n_pend} pendientes.")
        return 0
    if a.cmd == "items":
        texto_dir = Path("trabajo") / a.materia / "02_texto"
        if not texto_dir.is_dir():
            print(f"Error: no existe {texto_dir}", file=sys.stderr)
            return 1
        from analisis_profesor.segmentacion import segmentar_carpeta

        items = segmentar_carpeta(a.materia)
        etiquetables = [it for it in items if not it.padre_id]
        hijos = [it for it in items if it.padre_id]
        conteo_etiq = Counter(it.documento_id for it in etiquetables)
        conteo_hijos = Counter(it.documento_id for it in hijos)
        for doc_id, n in conteo_etiq.items():
            extra = f" (+{conteo_hijos[doc_id]} incisos)" if conteo_hijos[doc_id] else ""
            print(f"  {doc_id}: {n} ítems{extra}")
        print(
            f"Total: {len(etiquetables)} ítems etiquetables en trabajo/{a.materia}/03_items.jsonl"
        )
        return 0
    if a.cmd == "chequear-transcripcion":
        from analisis_profesor.transcripcion import chequear_transcripcion

        try:
            res = chequear_transcripcion(a.materia)
        except (FileNotFoundError, ValueError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        for h in res["hallazgos"]:
            marca = "ERROR" if h["severidad"] == "error" else "aviso"
            print(f"  [{marca}] {h['documento']} ({h['codigo']}) {h['ubicacion']}: {h['detalle']}")
        print(
            f"Chequeo de {res['documentos']} documentos en trabajo/{a.materia}/02_texto/: "
            f"{res['errores']} errores, {res['avisos']} avisos."
        )
        return 1 if res["errores"] else 0
    if a.cmd == "similitud":
        ruta_items = Path("trabajo") / a.materia / "03_items.jsonl"
        if not ruta_items.is_file():
            print(f"Error: no existe {ruta_items}", file=sys.stderr)
            return 1
        from analisis_profesor.similitud import calcular_similitud

        res = calcular_similitud(a.materia, limpiar_latex=a.limpiar_latex)
        lb = res["linea_base"]
        print(
            f"Línea base material (n_pares={lb['n_pares']}): "
            f"media={lb['media']:.3f}, p95={lb['p95']:.3f}"
        )
        for qid, entrada in res["preguntas_examen"].items():
            cand, sim = entrada["mas_parecidos"][0] if entrada["mas_parecidos"] else ("-", 0.0)
            print(f"  {qid} -> {cand} ({sim:.3f}) [{entrada['clasificacion']}]")
        if a.formulas:
            from analisis_profesor.formulas import calcular_similitud_formulas

            rf = calcular_similitud_formulas(a.materia)
            lbf = rf["linea_base_material"]
            print(
                f"Similitud de fórmulas [{rf['metodo']}] (n_pares material={lbf['n_pares']}, "
                f"p95={lbf['p95']:.3f}) en trabajo/{a.materia}/04_similitud_formulas.json"
            )
            if "aviso" in rf:
                print(f"  Aviso: {rf['aviso']}")
            for qid, ent in rf["preguntas_examen"].items():
                if ent["mas_parecidos"]:
                    m = ent["mas_parecidos"][0]
                    print(f"  {qid} -> {m['id']} ({m['similitud']:.3f}) [{m['metodo']}]")
        if a.fusion:
            from analisis_profesor.fusion_similitud import calcular_fusion

            rz = calcular_fusion(a.materia, alfa=a.alfa)
            print(
                f"Fusión TF-IDF + MinHash + fórmulas ({rz['n_hipotesis']} comparaciones, "
                f"FDR={rz['alfa_fdr']}, nula={rz['n_nula']}): "
                f"{rz['n_significativos']} significativas en "
                f"trabajo/{a.materia}/04_similitud_fusion.json"
            )
            for qid, ent in rz["preguntas_examen"].items():
                for m in ent["significativos"]:
                    print(f"  {qid} ~ {m['id']} (q_BH={m['q_bh']:.4f})")
        return 0
    if a.cmd == "sugerir-arquetipos":
        ruta_items = Path("trabajo") / a.materia / "03_items.jsonl"
        if not ruta_items.is_file():
            print(f"Error: no existe {ruta_items}", file=sys.stderr)
            return 1
        from analisis_profesor.arquetipos import sugerir_arquetipos

        res = sugerir_arquetipos(a.materia, k=a.k, semilla=a.semilla)
        sil = res["silueta"]
        origen = res.get("k_origen", "silueta")
        print(
            f"Unidades sugeridas: {res['k']} (origen={origen}) sobre {res['n_items']} ítems "
            f"(silueta media={sil['media']:.3f}, rango={sil['rango']}) "
            f"en trabajo/{a.materia}/05_arquetipos_sugeridos.json"
        )
        for g in res["grupos"]:
            terms = ", ".join(g["terminos"][:5])
            print(
                f"  {g['grupo_id']} (n={g['n']}, ex={g['n_examen']}, ta={g['n_tarea']}): "
                f"{terms}"
            )
        return 0
    if a.cmd == "plantilla-etiquetas":
        ruta_items = Path("trabajo") / a.materia / "03_items.jsonl"
        if not ruta_items.is_file():
            print(f"Error: no existe {ruta_items}", file=sys.stderr)
            return 1
        from analisis_profesor.config import leer_config_materia
        from analisis_profesor.etiquetas import generar_plantilla_etiquetas, leer_etiquetas

        ruta_csv = generar_plantilla_etiquetas(a.materia, sobrescribir=a.sobrescribir)
        rasgos = leer_config_materia(Path("trabajo") / a.materia)["rasgos"]
        n_filas = len(leer_etiquetas(ruta_csv, rasgos=rasgos))
        print(f"Plantilla escrita en {ruta_csv} ({n_filas} ítems).")
        return 0
    if a.cmd == "acuerdo":
        ruta_etiq = Path("trabajo") / a.materia / "05_etiquetas.csv"
        if not ruta_etiq.is_file():
            print(f"Error: no existe {ruta_etiq}", file=sys.stderr)
            return 1
        ruta_contra = Path(a.contra) if a.contra else None
        if ruta_contra is not None and not ruta_contra.is_file():
            print(f"Error: no existe {ruta_contra}", file=sys.stderr)
            return 1
        from analisis_profesor.acuerdo import calcular_acuerdo

        res = calcular_acuerdo(a.materia, ruta_contra=ruta_contra, semilla=a.semilla)
        if res["n_items"] < 2:
            print(
                f"Error: solo hay {res['n_items']} ítems emparejados; agrega filas con "
                "`pasada=2` en 05_etiquetas.csv o usa `--contra <archivo.csv>`.",
                file=sys.stderr,
            )
            return 1
        print(
            f"Acuerdo calculado en trabajo/{a.materia}/05_acuerdo.json "
            f"(n={res['n_items']}, exploratorio={res['exploratorio']}, "
            f"inestables={res['rasgos_inestables']}):"
        )
        for campo, info in res["por_campo"].items():
            print(
                f"  {campo}: alpha={info['alfa']:.3f} IC={info['ic_bootstrap']} "
                f"[{info['clasificacion']}]"
            )
        for aviso in res.get("avisos", []):
            print(f"  Aviso: {aviso}")
        return 0
    if a.cmd == "dificultad":
        ruta_etiq = Path("trabajo") / a.materia / "05_etiquetas.csv"
        if not ruta_etiq.is_file():
            print(f"Error: no existe {ruta_etiq}", file=sys.stderr)
            return 1
        from analisis_profesor.dificultad import calcular_dificultad

        res = calcular_dificultad(a.materia, semilla=a.semilla)
        inf = res["alcance_objetivo"]["delta_pares_inferencia"]
        ic = inf["ic_bca"]
        print(
            f"Dificultad calculada en trabajo/{a.materia}/06_dificultad.json "
            f"(pares en alcance n={inf['n']}, omitidos={inf['n_omitidos']}, "
            f"delta={inf['media']}, IC BCa={ic}, p_perm={inf['p_permutacion']}, "
            f"conclusión={inf['conclusion']})."
        )
        for aviso in res.get("avisos", []):
            print(f"  Aviso: {aviso}")
        return 0
    if a.cmd == "modelo":
        ruta_etiq = Path("trabajo") / a.materia / "05_etiquetas.csv"
        if not ruta_etiq.is_file():
            print(f"Error: no existe {ruta_etiq}", file=sys.stderr)
            return 1
        from analisis_profesor.modelo import calcular_modelo

        res = calcular_modelo(
            a.materia,
            semilla=a.semilla,
            n_simulaciones=a.simulaciones,
            n_rejilla=a.rejilla,
            n_sorteos=a.sorteos,
            fecha_prediccion=a.fecha,
        )
        print(
            f"Modelo calculado en trabajo/{a.materia}/07_modelo.json "
            f"(R={res['n_simulaciones']}, molde={res['n_examenes_molde']}, "
            f"p_dem={res['probabilidad_demostracion']:.3f}, "
            f"tasa_acept={res['tasa_aceptacion']:.1%}):"
        )
        for aviso in res.get("parametros_derivados", {}).get("avisos_rotacion", []):
            print(f"  Aviso rotación: {aviso}")
        for aviso in res.get("avisos_modelo", []):
            print(f"  Aviso: {aviso}")
        for aviso in res.get("chequeo_predictivo", {}).get("avisos", []):
            print(f"  Aviso (chequeo predictivo): {aviso}")
        for p_item in sorted(res["predicciones"], key=lambda d: -d["p_media"]):
            print(
                f"  {p_item['arquetipo']}: base={p_item['p_media']:.3f} "
                f"IC 5-95=[{p_item['p_q05']:.3f}, {p_item['p_q95']:.3f}] "
                f"sens=[{p_item['p_min_sensibilidad']:.3f}, {p_item['p_max_sensibilidad']:.3f}]"
            )
        for g_nom, g_info in res.get("p_grupos", {}).items():
            ic_txt = (
                f" IC 5-95=[{g_info['p_q05']:.3f}, {g_info['p_q95']:.3f}]"
                if "p_q05" in g_info
                else ""
            )
            sens_txt = (
                f" sens=[{g_info['p_min']:.3f}, {g_info['p_max']:.3f}]"
                if "p_min" in g_info
                else ""
            )
            print(f"  Grupo {g_nom}: base={g_info['p_base']:.3f}{ic_txt}{sens_txt}")
        return 0
    if a.cmd == "verificar":
        from analisis_profesor.banco import resolver_ruta_verificacion, verificar_banco

        base = Path("trabajo") / a.materia
        ruta_archivo, ruta_salida_json, _ = resolver_ruta_verificacion(base, a.archivo)
        if not ruta_archivo.is_file():
            print(f"Error: no existe {ruta_archivo}", file=sys.stderr)
            return 1

        res = verificar_banco(
            a.materia,
            timeout_s=a.timeout,
            ids=a.ids,
            ruta_banco=ruta_archivo if a.archivo else None,
            ruta_salida=ruta_salida_json,
        )
        for item in res["resultados"]:
            marca = {"ok": "OK", "manual": "MN", "fallo": "XX", "timeout": "TO"}[item["estado"]]
            arq_txt = f" ({item['arquetipo']})" if item["arquetipo"] else ""
            print(f"  [{marca}] {item['id']}{arq_txt} -> {item['estado']}")
        print(
            f"Verificación completada en {ruta_salida_json}: "
            f"{res['verificados']}/{res['total']} verificados "
            f"({res['automaticos_ok']} automáticos OK, {res['manuales']} manuales, "
            f"{res['automaticos_fallidos']} fallidos)."
        )
        faltantes_niv = res.get("niveles_faltantes_por_arquetipo") or {}
        if faltantes_niv:
            resumen_niv = "; ".join(
                f"{arq}: {', '.join(nivs)}" for arq, nivs in faltantes_niv.items()
            )
            print(f"Aviso: niveles faltantes en 08_banco.md -> {resumen_niv}")
        return 0 if res["todos_ok"] else 1
    if a.cmd == "armar":
        ruta_banco = Path("trabajo") / a.materia / "08_banco.md"
        if not ruta_banco.is_file():
            print(f"Error: no existe {ruta_banco}", file=sys.stderr)
            return 1
        from analisis_profesor.armado import armar_simulacros

        res = armar_simulacros(
            a.materia,
            n_simulacros=a.n,
            semilla=a.semilla,
            tolerancia=a.tolerancia,
            compilar_pdf=not a.sin_pdf,
        )
        print(
            f"Simulacros armados en trabajo/{a.materia}/simulacros.json "
            f"(meta={res['meta_dificultad_total']:.2f}, n={len(res['examenes'])}):"
        )
        for ex in res["examenes"]:
            ids_str = " ".join(f"{q['arq']}:{q['id']}" for q in ex["preguntas"])
            print(
                f"  Simulacro {ex['numero']} ({ex['minutos']} min, "
                f"dificultad={ex['dificultad_total']:.2f}): {ids_str}"
            )
        print(
            f"Huecos relajados: {res['n_huecos_relajados']}/{res['n_huecos_totales']} "
            f"(nivel={res['n_huecos_nivel_relajado']})"
        )
        for aviso in res.get("avisos_relajacion", []):
            print(f"  Aviso: {aviso}")
        ent = res["entregables"]
        print(
            f"Entregables: SIMULACROS.md, SOLUCIONES.md, simulacros.tex"
            f"{', simulacros.pdf' if ent.get('pdf_generado') else ''}"
        )
        motivo = str(ent.get("motivo", ""))
        if not a.sin_pdf and not ent.get("pdf_generado") and motivo:
            print(f"Aviso: no se generó el PDF ({motivo}). Usa SIMULACROS.md o el .tex.")
        return 0
    if a.cmd == "validar-guia":
        base = Path("trabajo") / a.materia
        ruta_items = base / "03_items.jsonl"
        ruta_modelo = base / "07_modelo.json"
        if a.completa:
            dir_completa = Path(a.guia) if a.guia else (base / "entregables" / "guia_completa")
            for req in (ruta_items, ruta_modelo):
                if not req.is_file():
                    print(f"Error: no existe {req}", file=sys.stderr)
                    return 1
            if not dir_completa.is_dir():
                print(f"Error: no existe {dir_completa}", file=sys.stderr)
                return 1
            from analisis_profesor.validacion_guia import validar_guia_completa

            res = validar_guia_completa(
                a.materia, dir_completa=dir_completa, tolerancia=a.tolerancia
            )
            estado = "VÁLIDA" if res["valida"] else "INVÁLIDA"
            print(
                f"Validación de guía completa ({a.materia}): {estado} -> "
                f"{base / '09_validacion_guia_completa.json'}"
            )
            print(
                f"  enelexamen: {res['n_enelexamen']}; ejemplos: {res['n_ejemplos']}; "
                f"\\verificado: {res['n_verificado']}/{res['bloques_ok']} OK"
            )
            for aviso in res["avisos"]:
                print(f"  Aviso: {aviso}")
            for err in res["errores"]:
                print(f"  Error: {err}")
            return 0 if res["valida"] else 1

        guia_path = Path(a.guia) if a.guia else (base / "entregables" / "GUIA_PARCIAL.md")
        for req in (ruta_items, ruta_modelo, guia_path):
            if not req.is_file():
                print(f"Error: no existe {req}", file=sys.stderr)
                return 1
        from analisis_profesor.validacion_guia import validar_guia

        res = validar_guia(a.materia, ruta_guia=guia_path, tolerancia=a.tolerancia)
        estado = "VÁLIDA" if res["valida"] else "INVÁLIDA"
        n_k = len(res["arquetipos_en_tabla"]) + len(res["arquetipos_faltantes"])
        desf = res.get("salidas_desfasadas", [])
        desf_txt = f"; salidas desfasadas: {len(desf)}" if desf else ""
        print(f"Validación de guía ({a.materia}): {estado} -> {base / '09_validacion_guia.json'}")
        print(
            f"  IDs citados: {res['n_ids_citados']} "
            f"(inexistentes: {len(res['ids_inexistentes'])}); "
            f"temas validados: {res['temas_validados']}/{n_k}{desf_txt}"
        )
        for aviso in res["avisos"]:
            print(f"  Aviso: {aviso}")
        for err in res["errores"]:
            print(f"  Error: {err}")
        return 0 if res["valida"] else 1
    if a.cmd == "plan":
        ruta_mod = Path("trabajo") / a.materia / "07_modelo.json"
        if not ruta_mod.is_file():
            print(f"Error: no existe {ruta_mod}", file=sys.stderr)
            return 1
        from analisis_profesor.plan import calcular_plan

        try:
            res = calcular_plan(
                a.materia,
                ponderar_desempeno=a.ponderar_desempeno,
                dias=a.dias,
                fecha_inicio=a.fecha_inicio,
            )
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        cal = res.get("calendario") or {}
        print(
            f"Plan de estudio guardado en trabajo/{a.materia}/11_plan.json "
            f"(R={res['n_simulaciones']}, horas={res['horas_totales']:.1f}, "
            f"puntos_esp={res['total_puntos_esperados']:.1f}, "
            f"dias={cal.get('dias', 0)}):"
        )
        for f_row in res["filas"]:
            print(
                f"  {f_row['orden']}. {f_row['arquetipo']}: {f_row['horas']:.1f}h "
                f"(acum={f_row['horas_acumuladas']:.1f}h), "
                f"{f_row['pct_puntos_acumulado']:.1f}% pts, "
                f"P(>=50%)={f_row['p_al_menos_50_pct']:.1%}"
            )
        if cal:
            d_tot = cal["dias"]
            print(
                f"  Calendario: {d_tot} días, mín. apariciones={cal['min_apariciones_tema']}, "
                f"separación mín.={cal['min_separacion_real']} días, "
                f"práctica sin solución={cal['dias_con_practica_sin_solucion']}/{d_tot} días, "
                f"intercalado días={cal.get('dias_intercalados', [])}"
            )
        return 0
    if a.cmd == "ficha":
        base = Path("trabajo") / a.materia
        for req in (base / "07_modelo.json", base / "06_dificultad.json"):
            if not req.is_file():
                print(f"Error: no existe {req}", file=sys.stderr)
                return 1
        from analisis_profesor.ficha import generar_ficha_tecnica

        destino = generar_ficha_tecnica(a.materia)
        print(f"Ficha técnica escrita en {destino}.")
        return 0
    if a.cmd == "verificar-enunciados":
        from analisis_profesor.enunciados import verificar_enunciados

        archivos_opt = [Path(a.archivo)] if a.archivo else None
        try:
            res = verificar_enunciados(a.materia, archivos=archivos_opt, tol=a.tolerancia)
        except (FileNotFoundError, ImportError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        estado = "OK" if res["valido"] else "CON ERRORES"
        print(
            f"Verificación de enunciados ({a.materia}): {estado} -> "
            f"trabajo/{a.materia}/13_verificacion_enunciados.json "
            f"({res['n_ok']}/{res['n_verificados']} OK, "
            f"sin_verificar={res['n_sin_verificar']})"
        )
        for sv in res.get("sin_verificar", []):
            print(
                f"  Aviso sin verificar ({sv['archivo']}:{sv['linea']}): `{sv['fragmento']}`"
            )
        for err in res["errores"]:
            print(f"  Error: {err}")
        return 0 if res["valido"] else 1
    if a.cmd == "evaluar":
        from analisis_profesor.evaluar import evaluar_prediccion

        try:
            res = evaluar_prediccion(
                a.materia,
                a.examen,
                ruta_prediccion=Path(a.prediccion) if a.prediccion else None,
            )
        except (FileNotFoundError, ValueError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        mm = res["metricas_modelo"]
        bu = res["baselines"]["uniforme"]
        bf = res["baselines"]["solo_frecuencia"]
        af = res["afirmaciones"]
        print(
            f"Evaluación ({a.materia}, {res['examen']}, exploratorio n={res['n_preguntas_examen']} "
            f"pregs, {mm['n_arquetipos']} arqs): "
            f"Brier_arq={mm['brier_arquetipos']:.4f} "
            f"(unif={bu['brier_arquetipos']:.4f}, frec={bf['brier_arquetipos']:.4f}), "
            f"Brier_unid={mm['brier_unidades']:.4f}, MAE_unid={mm['mae_preguntas_unidad']:.3f}, "
            f"afirmaciones={af['cumplidas']}/{af['total']} "
            f"(indet={af['indeterminadas']})"
        )
        return 0
    if a.cmd == "backtesting":
        from analisis_profesor.backtesting import backtesting_materia

        try:
            res = backtesting_materia(
                a.materia,
                raiz_trabajo=Path(a.raiz),
                semilla=a.semilla,
                n_simulaciones=a.simulaciones,
                n_rejilla=a.rejilla,
                n_remuestras=a.remuestras,
                respetar_restricciones_fuera_objetivo=a.restricciones_siempre,
            )
        except (FileNotFoundError, ValueError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        rm = res["resumen"]
        etq = "exploratorio " if res["exploratorio"] else ""
        print(
            f"Backtesting ({a.materia}, {etq}n={res['n_examenes_evaluados']} exámenes evaluados, "
            f"{res['n_arquetipos']} arqs, recorte log={res['recorte_log_score']}):"
        )
        for nom in ("modelo", "uniforme", "frecuencia_laplace", "ultimo_examen"):
            br = rm[nom]["brier_arquetipos"]
            ls = rm[nom]["log_score"]
            extra = (
                f", MAE_u={rm[nom]['mae_preguntas_unidad']['media']:.4f} "
                f"IC={rm[nom]['mae_preguntas_unidad']['ic_bootstrap']}"
                if "mae_preguntas_unidad" in rm[nom]
                else ""
            )
            print(
                f"  {nom:18s}: Brier={br['media']:.4f} IC={br['ic_bootstrap']}, "
                f"Log={ls['media']:.4f} IC={ls['ic_bootstrap']}{extra}"
            )
        return 0
    if a.cmd == "consenso":
        from analisis_profesor.consenso import calcular_consenso

        ruta_out = Path(a.salida) if a.salida else None
        try:
            res = calcular_consenso(
                a.trabajos,
                ruta_salida=ruta_out,
                semilla=a.semilla,
                n_remuestras=a.remuestras,
            )
        except (FileNotFoundError, ValueError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        dest_txt = str(ruta_out) if ruta_out else str(Path(res["rutas"][0]) / "12_consenso.json")
        ac = res["acuerdo_reciclaje"]
        a_f = ac["fuente"]
        a_n = ac["nivel"]
        print(
            f"Consenso entre {res['n_corridas']} corridas guardado en {dest_txt} "
            f"(ids_examen_comunes={res['n_ids_examen_comunes']}, "
            f"pares_reciclaje={res['n_pares_reciclaje_comunes']}):"
        )
        for nom_u, iu in res["esperadas_por_unidad"].items():
            print(
                f"  {nom_u}: media={iu['promedio']:.3f}, dif={iu['diferencia']:.3f}, "
                f"rango={iu['rango']}"
            )
        print(
            f"  α Krippendorff fuente={a_f['alfa']} (ic={a_f['ic']}, n={a_f['n_unidades']}); "
            f"nivel={a_n['alfa']} (ic={a_n['ic']}, n={a_n['n_unidades']})"
        )
        for av in res["avisos"]:
            print(f"  Aviso: {av}")
        return 0
    fase, _ = PENDIENTES[a.cmd]
    print(f"PENDIENTE: `{a.cmd}` se implementa en la {fase} (docs/ROADMAP.md). "
          "Mientras tanto, haz este paso a mano según el Anexo C de PROTOCOLO.md.")
    return 2


if __name__ == "__main__":
    sys.exit(main())
