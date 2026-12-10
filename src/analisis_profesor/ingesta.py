"""Paso 1 del protocolo: ingesta de .zip, inventario y extracción inicial de texto."""
from __future__ import annotations

import csv
import hashlib
import re
import unicodedata
import zipfile
from collections.abc import Iterable
from dataclasses import asdict, fields
from datetime import date
from pathlib import Path, PurePosixPath

from analisis_profesor.esquemas import Documento
from analisis_profesor.ofimatica import EXTENSIONES_OFIMATICA, extraer_ofimatica
from analisis_profesor.pdf import extraer_pdf

EXTENSIONES_IMAGEN = frozenset(
    {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp", ".gif", ".heic"}
)
EXTENSIONES_TEXTO = frozenset({".txt", ".md"})
EXTENSIONES_MATERIAL = EXTENSIONES_IMAGEN | EXTENSIONES_TEXTO | EXTENSIONES_OFIMATICA | {".pdf"}
NOMBRES_IGNORADOS = frozenset({".DS_Store", "Thumbs.db", "desktop.ini", ".gitkeep"})

MESES_ES = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "setiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}

MESES_EN = {
    "january": 1, "jan": 1,
    "february": 2, "feb": 2,
    "march": 3, "mar": 3,
    "april": 4, "apr": 4,
    "may": 5,
    "june": 6, "jun": 6,
    "july": 7, "jul": 7,
    "august": 8, "aug": 8,
    "september": 9, "sept": 9, "sep": 9,
    "october": 10, "oct": 10,
    "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}

_MES_EN = "|".join(sorted(MESES_EN, key=len, reverse=True))
_ORDINAL = r"(?:st|nd|rd|th)?"

_REGLAS_TIPO_NOMBRE: tuple[tuple[str, str, str | None], ...] = (
    (
        "pauta",
        r"(?:^|[^a-z0-9])(pauta(?:s)?|solucion(?:es|ario)?|resuelto(?:s)?"
        r"|solution(?:s)?|answer[\s_-]?keys?|sol|soln|solns|answers?)(?:[_-]?\d+)?(?:[^a-z0-9]|$)"
        r"|(?<=\d)(?:sol|soln|solns)(?:[^a-z0-9]|$)",
        None,
    ),
    (
        "temario",
        r"(?:^|[^a-z0-9])(temario|syllabus|programa|calendario)(?:[_-]?\d+)?(?:[^a-z0-9]|$)",
        None,
    ),
    (
        "notas",
        r"(?:^|[^a-z0-9])(?:equation|formula|cheat|reference)[\s_-]?sheets?(?:[^a-z0-9]|$)"
        r"|^(?:(?:e|exam|final|quiz|midterm)[\s_-]*\d*[\s_-]*)?(?:equations?|formulas?)$",
        None,
    ),
    (
        "examen",
        r"(?:^|[^a-z0-9])(examen(?:es)?|parcial(?:es)?|prueba(?:s)?|ordinario"
        r"|extraordinario|final(?:s)?|quiz(?:zes)?|midterm(?:s)?|exam(?:s)?)"
        r"(?:[_-]?\d+)?(?:[^a-z0-9]|$)",
        r"^p0*[1-9](?:[^a-z0-9]|$)",
    ),
    (
        "tarea",
        r"(?:^|[^a-z0-9])(tarea(?:s)?|problemario|practica(?:s)?|hoja|serie|ejercicios"
        r"|taller(?:es)?|bloque(?:s)?|homework(?:s)?|assignment(?:s)?"
        r"|problem[\s_-]?set(?:s)?|pset(?:s)?|worksheet(?:s)?)(?:[_-]?\d+)?(?:[^a-z0-9]|$)"
        r"|(?:^|[^a-z0-9])(?:hw|ps)[\s_-]*0*[1-9]\d*(?:[^a-z0-9]|$)",
        r"^t0*[1-9]\d*(?:[^a-z0-9]|$)",
    ),
    (
        "clase",
        r"(?:^|[^a-z0-9])(clase(?:s)?|lamina(?:s)?|presentacion(?:es)?|diapositiva(?:s)?"
        r"|slides?|lecture(?:s)?|recitation(?:s)?)(?:[_-]?\d+)?(?:[^a-z0-9]|$)",
        r"^c0*[1-9]\d*(?:[^a-z0-9]|$)",
    ),
    (
        "notas",
        r"(?:^|[^a-z0-9])(nota(?:s)?|apunte(?:s)?|resumen|formulario|notes?)"
        r"(?:[_-]?\d+)?(?:[^a-z0-9]|$)",
        None,
    ),
    (
        "examen",
        r"(?:^|[^a-z0-9])test[\s_-]*0*[1-9]\d*(?:[^a-z0-9]|$)"
        r"|^(?:(?:practice|sample|mock|unit|chapter)[\s_-]+)?tests?(?:[\s_-]*\d+)?$",
        None,
    ),
)

_REGLAS_TIPO_TEXTO: tuple[tuple[str, str], ...] = (
    (
        "pauta",
        r"(?:^|[^a-z0-9])(pauta\s+de|solucionario|answer\s+keys?|solution\s+key"
        r"|solutions\s+(?:to|for)"
        r"|(?:midterm|exam|final|homework|problem\s+set|pset|quiz)\s+(?:\d+\s+)?solutions?)"
        r"(?:[^a-z0-9]|$)",
    ),
    ("temario", r"(?:^|[^a-z0-9])(temario|bibliografia|syllabus)(?:[^a-z0-9]|$)"),
    (
        "notas",
        r"(?:^|[^a-z0-9])((?:equation|formula|cheat|reference)\s+sheets?"
        r"|hoja\s+de\s+(?:formulas|ecuaciones))(?:[^a-z0-9]|$)",
    ),
    (
        "examen",
        r"(?:^|[^a-z0-9])(examen\s+(?:parcial|final)|(?:primer|segundo|tercer)\s+parcial"
        r"|pregunta\s+1|midterm\s+(?:exam|\d+)|final\s+exam|question\s+1)(?:[^a-z0-9]|$)",
    ),
    (
        "tarea",
        r"(?:^|[^a-z0-9])(tarea\s+\d+|problemario|taller\s+\d+|bloque\s+\d+"
        r"|homework\s+\d+|assignment\s+\d+|problem\s+set\s+\d+|pset\s*\d+"
        r"|worksheet\s+\d+)(?:[^a-z0-9]|$)",
    ),
    (
        "clase",
        r"(?:^|[^a-z0-9])(clase\s+\d+|diapositiva|lecture\s+\d+|recitation\s+\d+)(?:[^a-z0-9]|$)",
    ),
    (
        "notas",
        r"(?:^|[^a-z0-9])(apuntes|notas\s+de\s+clase|lecture\s+notes|course\s+notes)(?:[^a-z0-9]|$)",
    ),
)


def _sin_acentos(texto: str) -> str:
    norm = unicodedata.normalize("NFKD", texto)
    return "".join(ch for ch in norm if not unicodedata.combining(ch)).lower()


def _sha256(ruta: Path) -> str:
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        while bloque := f.read(65536):
            h.update(bloque)
    return h.hexdigest()


def _descomprimir_seguro(ruta_zip: Path, destino: Path) -> list[Path]:
    """Descomprime `ruta_zip` en `destino` validando zip-slip y filtrando archivos basura."""
    destino_abs = destino.resolve()
    rutas: list[Path] = []
    with zipfile.ZipFile(ruta_zip) as zf:
        for info in zf.infolist():
            objetivo = (destino_abs / info.filename).resolve()
            if not objetivo.is_relative_to(destino_abs):
                raise ValueError(f"Entrada peligrosa en zip: {info.filename!r}")
            if info.is_dir():
                continue
            partes = PurePosixPath(info.filename).parts
            if not partes or "__MACOSX" in partes:
                continue
            nombre = partes[-1]
            if nombre in NOMBRES_IGNORADOS or nombre.startswith("._"):
                continue
            rel = Path(*partes)
            salida = destino_abs / rel
            salida.parent.mkdir(parents=True, exist_ok=True)
            salida.write_bytes(zf.read(info))
            rutas.append(rel)
    return sorted(rutas, key=lambda p: p.as_posix())


def _carpeta_inmediata(rel: Path, raiz_envoltura: str | None) -> str:
    if len(rel.parts) < 2:
        return ""
    if len(rel.parts) == 2 and rel.parts[0] == raiz_envoltura:
        return ""
    return rel.parent.name


def _tipo_en_etiqueta(etiqueta: str, permitir_corto: bool) -> str:
    norm = _sin_acentos(etiqueta)
    for tipo, patron, patron_corto in _REGLAS_TIPO_NOMBRE:
        if re.search(patron, norm):
            return tipo
        if permitir_corto and patron_corto and re.search(patron_corto, norm):
            return tipo
    return ""


def adivinar_tipo(nombre: str, carpeta: str = "", texto: str = "") -> str:
    """Clasifica por prioridad: 1) nombre de archivo, 2) carpeta inmediata, 3) texto."""
    tipo = _tipo_en_etiqueta(Path(nombre).stem, permitir_corto=True)
    if tipo:
        return tipo
    if carpeta:
        tipo = _tipo_en_etiqueta(carpeta, permitir_corto=False)
        if tipo:
            return tipo
    if texto:
        muestra = _sin_acentos(texto[:1500])
        for tipo, patron in _REGLAS_TIPO_TEXTO:
            if re.search(patron, muestra):
                return tipo
    return "otro"


def _fecha_en_texto(texto: str) -> str:
    m = re.search(r"(20\d{2})[-_](\d{2})[-_](\d{2})", texto)
    if m:
        anio, mes, dia = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1 <= mes <= 12 and 1 <= dia <= 31:
            return f"{anio:04d}-{mes:02d}-{dia:02d}"
    m = re.search(r"(?:^|[^\d])(\d{1,2})[-/](\d{1,2})[-/](20\d{2})(?:[^\d]|$)", texto)
    if m:
        dia, mes, anio = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1 <= mes <= 12 and 1 <= dia <= 31:
            return f"{anio:04d}-{mes:02d}-{dia:02d}"
    meses = "|".join(MESES_ES)
    m = re.search(rf"(\d{{1,2}})\s+de\s+({meses})\s+de(?:l)?\s+(20\d{{2}})", _sin_acentos(texto))
    if m:
        dia, mes, anio = int(m.group(1)), MESES_ES[m.group(2)], int(m.group(3))
        if 1 <= dia <= 31:
            return f"{anio:04d}-{mes:02d}-{dia:02d}"
    return _fecha_en_ingles(texto)


def _fecha_en_ingles(texto: str) -> str:
    """`March 1, 2010`, `Monday, December 15, 2008`, `Dec. 15, 2008`, `15 December 2008`."""
    norm = texto.lower()
    candidatos = (
        rf"\b({_MES_EN})\.?\s+(\d{{1,2}}){_ORDINAL},?\s+(20\d{{2}})(?!\d)",
        rf"(?<!\d)(\d{{1,2}}){_ORDINAL}\s+(?:of\s+)?({_MES_EN})\.?,?\s+(20\d{{2}})(?!\d)",
    )
    for idx, patron in enumerate(candidatos):
        for m in re.finditer(patron, norm):
            mes_txt, dia_txt = (m.group(1), m.group(2)) if idx == 0 else (m.group(2), m.group(1))
            dia, anio = int(dia_txt), int(m.group(3))
            try:
                return date(anio, MESES_EN[mes_txt], dia).isoformat()
            except ValueError:
                continue
    return ""


def adivinar_fecha(nombre: str, carpeta: str = "", texto: str = "") -> str:
    """Extrae una fecha AAAA-MM-DD por prioridad: nombre, carpeta inmediata, texto."""
    return (
        _fecha_en_texto(Path(nombre).stem)
        or _fecha_en_texto(carpeta)
        or _fecha_en_texto(texto[:1500])
    )


def _parcial_en_texto(texto: str, permitir_p_suelta: bool = True) -> str:
    norm = _sin_acentos(texto)
    patrones = [
        r"(?:parcial|prueba|midterm|quiz|exam|examen)\s*[_-]?\s*0*([1-9])(?:[^a-z0-9]|sol|$)",
    ]
    if permitir_p_suelta:
        patrones.insert(0, r"(?:^|[^a-z0-9])p0*([1-9])(?:[^a-z0-9]|$)")
    for patron in patrones:
        m = re.search(patron, norm)
        if m:
            return f"P{m.group(1)}"
    ordinales = (
        (r"(?:primer|1er)\s+parcial", "P1"),
        (r"(?:segundo|2do)\s+parcial", "P2"),
        (r"(?:tercer|3er)\s+parcial", "P3"),
    )
    for patron, etiqueta in ordinales:
        if re.search(patron, norm):
            return etiqueta
    if re.search(r"(?:^|[^a-z0-9])(final|ordinario|extraordinario)(?:[^a-z0-9]|$)", norm):
        return "final"
    return ""


def adivinar_parcial(
    nombre: str, carpeta: str = "", texto: str = "", tipo: str = ""
) -> str:
    """Deduce el parcial (P1, P2, final) por prioridad: nombre, carpeta inmediata, texto.

    Con `tipo` distinto de examen/pauta, un `P<n>` suelto en el texto no cuenta (suele ser un
    símbolo del contenido, no un parcial); el nombre y la carpeta sí.
    """
    p_suelta_texto = tipo in ("", "examen", "pauta")
    return (
        _parcial_en_texto(Path(nombre).stem)
        or _parcial_en_texto(carpeta)
        or _parcial_en_texto(texto[:1500], permitir_p_suelta=p_suelta_texto)
    )


def _id_unico(stem: str, usados: set[str]) -> str:
    limpio = re.sub(r"\s+", "_", stem.strip())
    limpio = re.sub(r"[^A-Za-z0-9._-]", "_", limpio).strip("_-") or "doc"
    candidato = limpio
    sufijo = 2
    while candidato in usados:
        candidato = f"{limpio}_{sufijo}"
        sufijo += 1
    usados.add(candidato)
    return candidato


def escribir_inventario(ruta: Path, documentos: Iterable[Documento]) -> int:
    """Escribe `01_inventario.csv` con las columnas del contrato `Documento`."""
    columnas = [f.name for f in fields(Documento)]
    n = 0
    with open(ruta, "w", encoding="utf-8", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=columnas)
        escritor.writeheader()
        for doc in documentos:
            escritor.writerow(asdict(doc))
            n += 1
    return n


def leer_inventario(ruta: Path) -> list[Documento]:
    """Lee `01_inventario.csv` devolviendo objetos `Documento`."""
    docs: list[Documento] = []
    with open(ruta, encoding="utf-8", newline="") as f:
        for fila in csv.DictReader(f):
            nec = str(fila.get("necesita_transcripcion", "")).strip().lower() in (
                "true",
                "1",
                "si",
                "sí",
            )
            docs.append(
                Documento(
                    id=fila["id"],
                    archivo=fila["archivo"],
                    tipo=fila.get("tipo", "otro"),
                    fecha=fila.get("fecha", ""),
                    parcial=fila.get("parcial", ""),
                    metodo_texto=fila.get("metodo_texto", ""),
                    necesita_transcripcion=nec,
                    sha256=fila.get("sha256", ""),
                    notas=fila.get("notas", ""),
                )
            )
    return docs


def ingestar(
    ruta_zip: Path, materia: str, raiz_trabajo: Path | None = None
) -> list[Documento]:
    """Ejecuta el paso 1 sobre `ruta_zip` creando la carpeta `trabajo/<materia>/`."""
    base = (raiz_trabajo or Path("trabajo")) / materia
    crudo_dir = base / "00_crudo"
    texto_dir = base / "02_texto"
    crudo_dir.mkdir(parents=True, exist_ok=True)
    texto_dir.mkdir(parents=True, exist_ok=True)

    relativos = _descomprimir_seguro(ruta_zip, crudo_dir)
    primeros = {p.parts[0] for p in relativos if len(p.parts) >= 2}
    hay_subniveles = any(len(p.parts) >= 3 for p in relativos)
    sin_sueltos_raiz = all(len(p.parts) >= 2 for p in relativos)
    raiz_envoltura = (
        next(iter(primeros))
        if (len(primeros) == 1 and hay_subniveles and sin_sueltos_raiz)
        else None
    )

    docs: list[Documento] = []
    usados_id: set[str] = set()
    vistos_hash: dict[str, str] = {}
    motivos_pendiente: dict[str, str] = {}

    for rel in relativos:
        abs_ruta = crudo_dir / rel
        rel_posix = rel.as_posix()
        doc_id = _id_unico(rel.stem, usados_id)
        digest = _sha256(abs_ruta)
        nota_dup = f"duplicado de {vistos_hash[digest]}" if digest in vistos_hash else ""
        vistos_hash.setdefault(digest, doc_id)

        ext = rel.suffix.lower()
        if ext not in EXTENSIONES_MATERIAL:
            partes_nota = ["formato no soportado"]
            if nota_dup:
                partes_nota.append(nota_dup)
            docs.append(
                Documento(
                    id=doc_id,
                    archivo=rel_posix,
                    tipo="otro",
                    necesita_transcripcion=False,
                    sha256=digest,
                    notas="; ".join(partes_nota),
                )
            )
            continue

        es_pdf = ext == ".pdf"
        es_texto = ext in EXTENSIONES_TEXTO
        es_ofimatica = ext in EXTENSIONES_OFIMATICA
        es_imagen = ext in EXTENSIONES_IMAGEN
        nota_error = ""
        motivo_pdf = ""
        pdf_sospechoso = False

        if es_pdf:
            res_pdf = extraer_pdf(abs_ruta)
            metodo = res_pdf.metodo
            texto = res_pdf.texto
            decision = res_pdf.decision()
            poco_texto = decision.texto_insuficiente
            motivo_pdf = decision.motivo if decision.necesita else ""
            pdf_sospechoso = decision.necesita and not poco_texto
        elif es_texto:
            texto = abs_ruta.read_text(encoding="utf-8", errors="replace")
            metodo = "texto"
            poco_texto = False
        elif es_ofimatica:
            res_ofi = extraer_ofimatica(abs_ruta)
            metodo = res_ofi.metodo
            texto = res_ofi.texto
            if res_ofi.error:
                poco_texto = True
                nota_error = f"no se pudo leer {ext}: {res_ofi.error}"
            elif not texto.strip():
                poco_texto = True
                nota_error = f"sin texto extraíble en {ext}"
            else:
                poco_texto = False
        else:
            texto = ""
            metodo = ""
            poco_texto = True

        carpeta = _carpeta_inmediata(rel, raiz_envoltura)
        tipo = adivinar_tipo(rel.name, carpeta, texto)
        fecha = adivinar_fecha(rel.name, carpeta, texto)
        parcial = adivinar_parcial(rel.name, carpeta, texto, tipo)
        necesita = (
            es_imagen
            or ((es_pdf or es_ofimatica) and poco_texto)
            or pdf_sospechoso
            or (tipo == "examen")
        )

        if (((es_pdf or es_ofimatica) and not poco_texto) or es_texto) and texto.strip():
            etiqueta_parcial = parcial or doc_id
            etiqueta_fecha = fecha or "0000-00-00"
            cabecera = f"# {materia} - {etiqueta_parcial} - {etiqueta_fecha}\ntipo: {tipo}\n\n"
            (texto_dir / f"{doc_id}.md").write_text(
                cabecera + texto.strip() + "\n", encoding="utf-8"
            )

        if pdf_sospechoso:
            motivos_pendiente[rel_posix] = motivo_pdf
        partes_notas = (nota_error, motivo_pdf if pdf_sospechoso else "", nota_dup)
        notas_doc = "; ".join(p for p in partes_notas if p)
        docs.append(
            Documento(
                id=doc_id,
                archivo=rel_posix,
                tipo=tipo,
                fecha=fecha,
                parcial=parcial,
                metodo_texto=metodo,
                necesita_transcripcion=necesita,
                sha256=digest,
                notas=notas_doc,
            )
        )

    escribir_inventario(base / "01_inventario.csv", docs)
    pendientes = [
        f"{d.archivo}  # {motivos_pendiente[d.archivo]}"
        if d.archivo in motivos_pendiente
        else d.archivo
        for d in docs
        if d.necesita_transcripcion
    ]
    contenido_pend = ("\n".join(pendientes) + "\n") if pendientes else ""
    (base / "pendientes_transcripcion.txt").write_text(contenido_pend, encoding="utf-8")
    return docs
