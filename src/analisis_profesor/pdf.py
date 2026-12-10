"""Extracción de texto desde PDF con cadena de respaldos sin dependencias obligatorias."""
from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

MIN_CHARS_POR_PAGINA = 200
# Líneas seguidas de 1-2 símbolos numéricos: así salen las matrices partidas por columnas.
MIN_LINEAS_MATRIZ_PARTIDA = 6
_LINEA_CELDA = re.compile(r"^[-+\u2212]?\d{1,2}$")


def caracteres_utiles(pagina: str) -> int:
    """Caracteres de la página con los espacios en blanco colapsados.

    Los lectores rellenan distinto (`pdftotext -layout` añade columnas de espacios), así que
    se cuenta con `\\s+` → un espacio para que todos den el mismo número con el mismo texto.
    """
    return len(re.sub(r"\s+", " ", pagina).strip())


def _matriz_partida(pagina: str) -> bool:
    seguidas = 0
    for linea in pagina.splitlines():
        if _LINEA_CELDA.match(linea.strip()):
            seguidas += 1
            if seguidas >= MIN_LINEAS_MATRIZ_PARTIDA:
                return True
        elif linea.strip():
            seguidas = 0
    return False


@dataclass(frozen=True)
class DecisionTranscripcion:
    """Veredicto del criterio único de `necesita_transcripcion` para un PDF."""

    necesita: bool
    motivo: str = ""
    paginas_imagen_poco_texto: tuple[int, ...] = ()
    paginas_matriz_partida: tuple[int, ...] = ()
    texto_insuficiente: bool = False


def criterio_transcripcion(
    paginas: list[str], imagenes: tuple[int, ...] | list[int] = ()
) -> DecisionTranscripcion:
    """Único criterio de `necesita_transcripcion` para PDFs, común a todos los lectores.

    Necesita transcripción si: no hay páginas; el promedio de caracteres útiles por página es
    < `MIN_CHARS_POR_PAGINA`; alguna página tiene ≥ 1 imagen y < `MIN_CHARS_POR_PAGINA`
    caracteres (fórmulas o figuras rasterizadas); o alguna página parece una matriz partida
    por columnas. `imagenes[i]` es el número de imágenes de la página i (vacío = desconocido).
    """
    if not paginas:
        return DecisionTranscripcion(True, "sin texto extraíble", texto_insuficiente=True)
    motivos: list[str] = []
    promedio = sum(caracteres_utiles(p) for p in paginas) / len(paginas)
    insuficiente = promedio < MIN_CHARS_POR_PAGINA
    if insuficiente:
        motivos.append(f"menos de {MIN_CHARS_POR_PAGINA} caracteres por página")
    img_poco = tuple(
        i + 1
        for i, p in enumerate(paginas)
        if i < len(imagenes) and imagenes[i] >= 1 and caracteres_utiles(p) < MIN_CHARS_POR_PAGINA
    )
    if img_poco:
        motivos.append(
            f"páginas con imagen y menos de {MIN_CHARS_POR_PAGINA} caracteres "
            f"(fórmulas o figuras rasterizadas): {', '.join(map(str, img_poco))}"
        )
    matriz = tuple(i + 1 for i, p in enumerate(paginas) if _matriz_partida(p))
    if matriz:
        motivos.append(f"posible matriz partida en columnas: páginas {', '.join(map(str, matriz))}")
    return DecisionTranscripcion(
        bool(motivos), "; ".join(motivos), img_poco, matriz, texto_insuficiente=insuficiente
    )


@dataclass(frozen=True)
class TextoPDF:
    """Resultado de extraer texto de un PDF por página."""

    paginas: list[str]
    metodo: str
    imagenes: tuple[int, ...] = ()

    @property
    def texto(self) -> str:
        """Texto completo uniendo páginas no vacías."""
        return "\n\n".join(p.strip() for p in self.paginas if p.strip())

    @property
    def chars_por_pagina(self) -> float:
        """Promedio de caracteres útiles por página."""
        if not self.paginas:
            return 0.0
        return sum(caracteres_utiles(p) for p in self.paginas) / len(self.paginas)

    def decision(self) -> DecisionTranscripcion:
        """Aplica `criterio_transcripcion` a este resultado."""
        return criterio_transcripcion(self.paginas, self.imagenes)


def _con_fitz(ruta: Path) -> list[str] | None:
    try:
        import pymupdf as fitz  # PyMuPDF >= 1.24 evita FutureWarning de `import fitz`
    except ImportError:
        try:
            import fitz
        except ImportError:
            return None
    try:
        with fitz.open(ruta) as doc:
            return [pagina.get_text() or "" for pagina in doc]
    except Exception:
        return None


def _con_pypdf(ruta: Path) -> list[str] | None:
    try:
        from pypdf import PdfReader
    except ImportError:
        return None
    try:
        lector = PdfReader(str(ruta))
        return [pagina.extract_text() or "" for pagina in lector.pages]
    except Exception:
        return None


def _con_pdfplumber(ruta: Path) -> list[str] | None:
    try:
        import pdfplumber
    except ImportError:
        return None
    try:
        with pdfplumber.open(ruta) as pdf:
            return [pagina.extract_text() or "" for pagina in pdf.pages]
    except Exception:
        return None


def _con_pdftotext(ruta: Path) -> list[str] | None:
    exe = shutil.which("pdftotext")
    if not exe:
        return None
    r = subprocess.run(
        [exe, "-layout", str(ruta), "-"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if r.returncode != 0:
        return None
    paginas = r.stdout.split("\f")
    if paginas and not paginas[-1].strip():
        paginas = paginas[:-1]
    return paginas


def _imagenes_fitz(ruta: Path) -> tuple[int, ...] | None:
    try:
        import pymupdf as fitz
    except ImportError:
        try:
            import fitz
        except ImportError:
            return None
    try:
        with fitz.open(ruta) as doc:
            return tuple(len(pagina.get_images(full=True)) for pagina in doc)
    except Exception:
        return None


def _imagenes_pdfimages(ruta: Path, n_paginas: int) -> tuple[int, ...] | None:
    exe = shutil.which("pdfimages")
    if not exe:
        return None
    r = subprocess.run(
        [exe, "-list", str(ruta)], capture_output=True, text=True, errors="replace", check=False
    )
    if r.returncode != 0:
        return None
    cuenta = [0] * n_paginas
    for linea in r.stdout.splitlines()[2:]:
        campos = linea.split()
        if campos and campos[0].isdigit() and 1 <= int(campos[0]) <= n_paginas:
            cuenta[int(campos[0]) - 1] += 1
    return tuple(cuenta)


def _imagenes_pypdf(ruta: Path) -> tuple[int, ...] | None:
    try:
        from pypdf import PdfReader
    except ImportError:
        return None
    try:
        return tuple(len(pagina.images) for pagina in PdfReader(str(ruta)).pages)
    except Exception:
        return None


def contar_imagenes(ruta: Path, n_paginas: int) -> tuple[int, ...]:
    """Imágenes por página, independiente del lector de texto (vacío si no se puede saber)."""
    for fn in (_imagenes_fitz, lambda r: _imagenes_pdfimages(r, n_paginas), _imagenes_pypdf):
        conteo = fn(ruta)
        if conteo is not None and len(conteo) == n_paginas:
            return conteo
    return ()


def extraer_pdf(ruta: Path) -> TextoPDF:
    """Extrae texto por página probando fitz -> pypdf -> pdfplumber -> pdftotext -> nada."""
    respaldos = (
        ("pymupdf", _con_fitz),
        ("pypdf", _con_pypdf),
        ("pdfplumber", _con_pdfplumber),
        ("pdftotext", _con_pdftotext),
    )
    for metodo, extractor in respaldos:
        paginas = extractor(ruta)
        if paginas is not None:
            return TextoPDF(
                paginas=paginas, metodo=metodo, imagenes=contar_imagenes(ruta, len(paginas))
            )
    return TextoPDF(paginas=[], metodo="")
