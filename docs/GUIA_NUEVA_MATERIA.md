# Guía: de un zip a la ficha técnica en 30 minutos

Esta guía es el camino corto para una materia nueva. El manual completo es
[`PROTOCOLO.md`](../PROTOCOLO.md); aquí solo está el orden, los comandos y cuánto tarda cada
parte. Los comandos usan el curso de prueba `mini` como ejemplo: cambia `mini` por el id de tu
materia. Un test del repo (`tests/test_guia.py`) ejecuta cada comando de los bloques `bash` de
esta guía sobre `mini`, así que lo que ves aquí corre.

## Antes de empezar (2 min)

1. Un `.zip` con el material: exámenes pasados (lo más importante), tareas, problemarios,
   láminas o apuntes, de preferencia con la fecha en el nombre del archivo.
2. El kit (`kit_analisis_profesor.zip` de Releases o el repo clonado) y Python con `numpy` y
   `scipy`. Sin ellos funciona más lento en Python puro; sin Python, usa el modo sin código
   (Anexo C del protocolo).
3. Copia el zip a `entrada/` y comprueba el entorno:

```bash
python ap.py diagnostico
```

## Los pasos (el tiempo es una guía, no una promesa)

| Min | Paso | Quién |
|---|---|---|
| 0-3 | 1. Ingesta | script |
| 3-10 | 2. Transcripción de lo que no tiene texto | IA (tú revisas) |
| 10-12 | 3. Ítems y reciclaje | script |
| 12-20 | 4. Perfil, arquetipos y etiquetas | IA + tú |
| 20-23 | 5. Dificultad y modelo | script |
| 23-28 | 6. Banco de ejercicios y simulacros | IA + script |
| 28-30 | 7. Plan y ficha técnica | script |

### 1. Ingesta (script)

```bash
python ap.py ingesta entrada/mini.zip --materia mini
```

Crea `trabajo/mini/` con el zip descomprimido, `01_inventario.csv` (tipo, fecha y parcial
adivinados: corrígelos si hace falta, sobre todo los exámenes) y `pendientes_transcripcion.txt`.

### 2. Transcripción (IA)

Para cada archivo de `pendientes_transcripcion.txt`, y para todo examen aunque tenga texto, la IA
mira el documento y escribe `trabajo/mini/02_texto/<doc>.md` con el formato del protocolo (§2).

<!-- ia: 02_texto -->

Al terminar, el chequeo automático atrapa lo mecánico: LaTeX sin cerrar, puntos que no suman,
numeración con huecos (aviso en tareas) y marcas `[ilegible]`.

```bash
python ap.py chequear-transcripcion mini
```

### 3. Ítems y reciclaje (script)

```bash
python ap.py items mini
python ap.py similitud mini
```

`items` parte los textos en preguntas e incisos y cuenta cuántos hay por documento: compara con
lo que ves. `similitud` dice qué pregunta de examen se parece a qué tarea o examen anterior.
Con material en inglés o con mucho LaTeX agrega `--limpiar-latex`.

### 4. Perfil, arquetipos y etiquetas (IA + tú)

Elige el perfil de tu área (la tabla de abajo) y copia su ejemplo a
`trabajo/mini/materia.toml`. La IA propone los **arquetipos** (tipos de pregunta del profe), las
**unidades** del temario y etiqueta cada ítem en `05_etiquetas.csv`. Para tener una sugerencia de
unidades desde los textos:

```bash
python ap.py sugerir-arquetipos mini
python ap.py plantilla-etiquetas mini
```

`plantilla-etiquetas` crea `05_etiquetas.csv` con una fila por ítem y no sobrescribe filas ya
llenas. Tú revisas arquetipos y restricciones que anunció el profe (`[restricciones]`).

<!-- ia: materia.toml 05_etiquetas.csv -->

### 5. Dificultad y modelo (script)

```bash
python ap.py dificultad mini
python ap.py modelo mini
```

`dificultad` compara examen con tarea (con intervalo y n) y `modelo` da la probabilidad de cada
arquetipo con su intervalo creíble y su rango de sensibilidad. Ningún número sale sin su
incertidumbre; si el resultado dice "no concluyente", dilo así en la guía.

### 6. Banco de ejercicios y simulacros (IA + script)

La IA escribe `08_banco.md` (ejercicios originales por arquetipo, cada uno con un bloque
`verificacion`). Después:

<!-- ia: 08_banco.md -->

```bash
python ap.py verificar mini
python ap.py armar mini --n 5 --sin-pdf
```

`verificar` recalcula cada respuesta numérica y `armar` sortea 5 simulacros balanceados con
semilla (mismo input, misma semilla, mismo resultado). Quita `--sin-pdf` si tienes `pdflatex`.

### 7. Plan y ficha técnica (script)

```bash
python ap.py plan mini --dias 10
python ap.py ficha mini
```

La ficha queda en `trabajo/mini/entregables/FICHA_TECNICA.md`. La IA redacta
`GUIA_PARCIAL.md` con ella y, antes de entregar, se valida:

```text
python ap.py validar-guia mini
```

`validar-guia` comprueba que cada id citado exista y que las cifras coincidan con los JSON.

## Un `materia.toml` por perfil

El campo `perfil` agrega los rasgos de dificultad propios del área (PROTOCOLO, Anexo A). Cada
ejemplo es ficticio y completo: cámbiale los datos.

| Perfil | Para | Ejemplo |
|---|---|---|
| `analisis` | análisis matemático, cálculo avanzado | [`analisis.toml`](ejemplos_materia/analisis.toml) |
| `algebra` | álgebra lineal y abstracta | [`algebra.toml`](ejemplos_materia/algebra.toml) |
| `probabilidad_estadistica` | probabilidad, inferencia | [`probabilidad_estadistica.toml`](ejemplos_materia/probabilidad_estadistica.toml) |
| `optimizacion` | programación lineal y no lineal | [`optimizacion.toml`](ejemplos_materia/optimizacion.toml) |
| `ecuaciones_diferenciales` | EDO, sistemas dinámicos | [`ecuaciones_diferenciales.toml`](ejemplos_materia/ecuaciones_diferenciales.toml) |
| `computacional` | algoritmos, estructuras de datos | [`computacional.toml`](ejemplos_materia/computacional.toml) |
| `fisica` | mecánica, electromagnetismo | [`fisica.toml`](ejemplos_materia/fisica.toml) |
| `ciencias` | química, biología cuantitativa | [`ciencias.toml`](ejemplos_materia/ciencias.toml) |
| `economia` | micro y macroeconomía | [`economia.toml`](ejemplos_materia/economia.toml) |
| `actuaria` | matemáticas actuariales | [`actuaria.toml`](ejemplos_materia/actuaria.toml) |
| `general` | cualquier otra (solo rúbrica base) | [`general.toml`](ejemplos_materia/general.toml) |

Los once se cargan con `config.py` (lo comprueba `tests/test_guia.py`). Si dudas entre dos
perfiles, usa `general`: siempre es válido.

## Si algo falla

- Un comando responde **PENDIENTE**: ese paso se hace a mano con el Anexo C del protocolo y se
  anota en `supuestos.md`.
- `ingesta` clasificó mal un archivo: corrige `tipo`, `fecha` y `parcial` en
  `01_inventario.csv` antes del paso 2.
- Pocos exámenes (menos de 10 preguntas etiquetadas): los resultados salen marcados como
  exploratorios; es normal y la ficha lo dice.
