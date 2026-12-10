"""Verificación de procedencia (hashes sha256) entre entradas y salidas JSON."""
from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

# Debe coincidir con "Versión del protocolo" de `PROTOCOLO.md` (lo comprueba `test_materias`).
VERSION_PROTOCOLO = 10

SALIDAS_CON_PROCEDENCIA: tuple[str, ...] = (
    "04_similitud.json",
    "06_dificultad.json",
    "07_modelo.json",
    "simulacros.json",
)


def sha256_archivo(ruta: Path) -> str:
    """Calcula el resumen SHA-256 hexadecimal de un archivo leyendo por bloques."""
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(65536), b""):
            h.update(bloque)
    return h.hexdigest()


_CONFIGS = ("materia.toml", "materia.json")


def _valor_por_ruta(cfg: Mapping[str, Any], ruta: str) -> Any:
    """Lee `a.b.c` de un dict anidado; `None` si algún tramo no existe."""
    actual: Any = cfg
    for tramo in ruta.split("."):
        if not isinstance(actual, Mapping) or tramo not in actual:
            return None
        actual = actual[tramo]
    return actual


def sha256_claves_config(base_dir: Path, claves: Sequence[str]) -> str:
    """SHA-256 de las `claves` (rutas con puntos) de la configuración normalizada de la materia.

    Cambiar otras secciones de `materia.toml` (p. ej. añadir `[grupos]`) no altera este hash
    (U.10.9). Lanza la excepción de `leer_config_materia` si la configuración no se puede leer.
    """
    from analisis_profesor.config import leer_config_materia

    cfg = leer_config_materia(base_dir)
    subconjunto = {c: _valor_por_ruta(cfg, c) for c in sorted(claves)}
    texto = json.dumps(subconjunto, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def construir_procedencia(
    base_dir: Path,
    entradas: Sequence[str],
    *,
    claves_config: Sequence[str] | None = None,
) -> dict[str, dict]:
    """Registra los hashes SHA-256 actuales de las entradas existentes en `base_dir`.

    Con `claves_config`, `materia.toml` / `materia.json` se registran por el hash de esas
    claves (y la lista queda en `claves_config`) en vez del hash del archivo entero: la
    salida solo se considera desfasada si cambian las claves que realmente usó.
    """
    hashes: dict[str, str] = {}
    por_claves: dict[str, list[str]] = {}
    for nombre in entradas:
        ruta = base_dir / nombre
        if not ruta.is_file():
            continue
        if claves_config and nombre in _CONFIGS:
            try:
                hashes[nombre] = sha256_claves_config(base_dir, claves_config)
                por_claves[nombre] = sorted(claves_config)
                continue
            except Exception:  # noqa: BLE001 - config ilegible: se cae al hash del archivo
                pass
        hashes[nombre] = sha256_archivo(ruta)
    resultado: dict[str, dict] = {"entradas_sha256": hashes}
    if por_claves:
        resultado["claves_config"] = {n: list(c) for n, c in por_claves.items()}
    return resultado


def verificar_procedencia_trabajo(
    base_dir: Path,
) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    """Comprueba si alguna salida JSON quedó desfasada respecto a sus entradas registradas."""
    desfasadas: list[dict[str, Any]] = []
    avisos: list[str] = []
    errores: list[str] = []

    for nombre_salida in SALIDAS_CON_PROCEDENCIA:
        ruta_salida = base_dir / nombre_salida
        if not ruta_salida.is_file():
            continue
        try:
            datos = json.loads(ruta_salida.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            errores.append(f"No se pudo leer {nombre_salida} al verificar procedencia: {exc}.")
            continue

        proc = datos.get("procedencia") if isinstance(datos, dict) else None
        hashes = proc.get("entradas_sha256") if isinstance(proc, dict) else None
        if not isinstance(hashes, dict) or not hashes:
            avisos.append(f"{nombre_salida} no incluye registro de procedencia.")
            continue

        claves_reg = proc.get("claves_config") if isinstance(proc, dict) else None
        claves_reg = claves_reg if isinstance(claves_reg, dict) else {}

        for nombre_ent, sha_reg in hashes.items():
            ruta_ent = base_dir / nombre_ent
            if not ruta_ent.is_file():
                desfasadas.append(
                    {
                        "salida": nombre_salida,
                        "entrada": nombre_ent,
                        "motivo": "faltante",
                        "sha256_registrado": sha_reg,
                        "sha256_actual": None,
                    }
                )
                errores.append(
                    f"Salida desfasada {nombre_salida}: falta la entrada {nombre_ent}."
                )
                continue
            claves_ent = claves_reg.get(nombre_ent)
            if isinstance(claves_ent, list) and claves_ent:
                try:
                    sha_act = sha256_claves_config(base_dir, [str(c) for c in claves_ent])
                except Exception:  # noqa: BLE001 - config ilegible = entrada modificada
                    sha_act = sha256_archivo(ruta_ent)
            else:
                sha_act = sha256_archivo(ruta_ent)
            if sha_act != sha_reg:
                desfasadas.append(
                    {
                        "salida": nombre_salida,
                        "entrada": nombre_ent,
                        "motivo": "modificada",
                        "sha256_registrado": sha_reg,
                        "sha256_actual": sha_act,
                    }
                )
                errores.append(
                    f"Salida desfasada {nombre_salida}: la entrada {nombre_ent} cambió "
                    "después de generarla."
                )

    return desfasadas, avisos, errores


__all__ = [
    "VERSION_PROTOCOLO",
    "SALIDAS_CON_PROCEDENCIA",
    "construir_procedencia",
    "sha256_archivo",
    "sha256_claves_config",
    "verificar_procedencia_trabajo",
]
