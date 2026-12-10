# PROTOCOLO: de un .zip de material a simulacros y guía del parcial

> **Si eres una IA (Claude, ChatGPT, Gemini, Antigravity, Claude Code...) y te dieron este
> repositorio, este archivo es tu manual.** Síguelo paso a paso. Tú haces el trabajo de leer,
> transcribir, etiquetar y redactar. Los scripts de `ap.py` hacen las cuentas (similitud,
> estadística, sorteo) para que sean reproducibles y no inventadas.

Versión del protocolo: 10

---

## 0. Antes de empezar

### 0.1 Consigue el kit

- Si tienes el repo clonado o descomprimido, trabaja desde su raíz.
- Si tienes acceso a internet pero no a git, descarga
  `https://github.com/romoruz/Analisis_profesor/archive/refs/heads/main.zip`.
- Si no tienes ninguna de las dos, pídele al usuario que suba ese zip.

### 0.2 Diagnóstico

Ejecuta `python ap.py diagnostico`. El resultado decide el **modo**:

| Modo | Cuándo | Qué cambia |
|---|---|---|
| **Completo** | Puedes ejecutar Python y hay numpy y scipy | Todo el protocolo |
| **Reducido** | Puedes ejecutar Python, pero falta numpy o scipy | `ap.py` usa sus versiones lentas en Python puro; el sorteo tarda más |
| **Sin código** | No puedes ejecutar código | Haz los pasos marcados [script] a mano con las reglas del Anexo C, y dilo en la guía |

### 0.3 Pregunta al usuario solo lo indispensable

Pregunta en un solo mensaje, y solo lo que no puedas deducir del material:

1. Materia y profesor.
2. Qué parcial viene, en qué fecha y qué temas entran (si ya los anunció el profe).
3. Si este semestre hay más o menos parciales que en los exámenes viejos (decide qué exámenes
   viejos sirven de "molde").
4. Opcional: sus calificaciones por pregunta en los exámenes ya presentados.
5. Qué anunció el profe sobre el examen: temas obligatorios, partes fijas (p. ej. "siempre hay
   teoría") y puntos. Esto entra como restricción en `materia.toml [restricciones]` (§5.1), no
   como ajuste manual del sorteo.

Si el usuario dice "hazlo todo", no preguntes nada: usa supuestos razonables y anótalos en
`supuestos.md`.

---

## 1. Ingesta [script]

```
python ap.py ingesta <ruta/al/material.zip> --materia <id_corto>
```

Esto crea `trabajo/<id>/` con:

- `00_crudo/`: el zip descomprimido.
- `01_inventario.csv`: una fila por archivo con `tipo` adivinado (examen, tarea, clase, notas,
  temario, pauta, otro), fecha y parcial.
- `02_texto/<doc>.md`: el texto extraído de cada PDF con capa de texto.
- `pendientes_transcripcion.txt`: fotos, escaneos y PDFs sin texto, o con fórmulas rotas.

**Tú:** revisa `01_inventario.csv` y corrige `tipo`, `fecha` y `parcial` donde el adivinado sea
malo. Los exámenes son lo más importante: asegúrate de que estén todos y bien fechados.

## 2. Transcripción (tú)

Para cada archivo de `pendientes_transcripcion.txt`, y para todo examen aunque tenga texto
(pdftotext desarma fórmulas), **mira el documento** y escribe `02_texto/<doc>.md` con este
formato exacto:

```markdown
# <Materia> - <Parcial> - <AAAA-MM-DD>
tipo: examen
duracion_min: 90
calificacion_alumno: 2, 1, 0.5, 0     <- solo si se conoce, en orden de pregunta

## Pregunta 1 (2.5 puntos)
Enunciado con fórmulas en LaTeX: $\dot x = y - x(x^2+y^2)$.

### a)
Inciso a.

## Pregunta 2 (2.5 puntos, optativa)
...
```

- Preguntas optativas o extra: si una pregunta de examen es optativa y no cuenta para la calificación total del examen, agrega `optativa` en el encabezado (`## Pregunta 5 (20 puntos, optativa)` o `## Pregunta 5 (optativa)`).
- Incisos: usa siempre letras minúsculas (`### a)`, `### b)`), aunque el profesor numere con
  `(i)`, `(ii)` o `1)`, `2)`.
- Tareas: igual, pero con `## Ejercicio N`; usa `### a)`, `### b)` solo cuando los incisos
  sean ejercicios independientes (otros datos u otro objeto). Por ejemplo, si un ejercicio pide
  lo mismo para varios sistemas o ecuaciones distintos, cada uno va en su propio `### a)`.
- **Nombre de cada examen (id del documento):** `P1_<año>`, `P2_<año>`, `P3_<año>` o
  `Final_<año>` (p. ej. `Final_2023`), aunque el archivo original se llame distinto. Así los ids
  coinciden entre chats y con `materias/<id>/materia.toml`.
- **Parte I de teoría** (definiciones, opción múltiple, verdadero/falso): va como **una sola**
  `## Pregunta 1` con sus reactivos como `### a)`, `### b)`... No la partas en preguntas
  separadas: el profe la califica como bloque y los ids deben coincidir entre corridas.
- **Problemarios y bloques de ejercicios** (listas de problemas del curso) son `tipo: tarea`,
  aunque no se entreguen. Nunca los reclasifiques como no examinables: son la principal fuente
  del reciclaje.
- Láminas y notas: no se segmentan por pregunta. Basta un resumen de temas y los resultados
  importantes (teoremas, definiciones, ejemplos resueltos) con `## Tema` por sección.
- Transcribe fielmente: no corrijas ni completes lo que no se lee; marca `[ilegible]`.

Al terminar de transcribir, corre el chequeo automático (no sustituye releer, pero atrapa lo
mecánico):

```
python ap.py chequear-transcripcion <id>
```

Revisa cada `02_texto/*.md`: LaTeX balanceado (`$`, llaves, `\left`/`\right`, `\begin`/`\end`),
que los puntos de las preguntas sumen el total esperado (`puntos_total:` en la cabecera o
`[formato]` de `materia.toml`), numeración continua de preguntas, ejercicios e incisos, y cuenta
las marcas `[ilegible]`. Los errores hacen que el comando falle; corrígelos en el `.md` y vuelve
a correrlo. Los `[ilegible]` salen como aviso: confirma que cada hueco sea real.

## 3. Segmentación [script]

```
python ap.py items <id>
```

Lee `02_texto/*.md` y escribe `03_items.jsonl` (una pregunta, ejercicio o inciso por línea).
En exámenes el ítem etiquetable es la pregunta (`Q3`) y sus incisos son ítems hijos con
`padre_id`. En tareas, si los incisos son ejercicios independientes (otros datos u otro
objeto, marcados con `### a)`), cada inciso es el ítem etiquetable (`T1:2a`); si no, lo es el
ejercicio.
También imprime un conteo por documento. **Tú:** compara el conteo con lo que viste; si no
coincide, arregla los encabezados del `.md` y vuelve a correr.

## 4. Reciclaje [script + tú]

```
python ap.py similitud <id>
```

Escribe `04_similitud.json` con:

- la línea base (p95 entre ejercicios distintos);
- para cada pregunta de examen, sus 3 candidatos más parecidos entre tareas, clase y exámenes
  previos;
- una clasificación sugerida (casi copia, adaptación o nueva).

Si el material está en inglés o tiene mucho LaTeX (`\begin{pmatrix}`, `\frac`, "True or
false (10 pts)"), corre `python ap.py similitud <id> --limpiar-latex`: antes de comparar quita los
comandos estructurales de LaTeX y las muletillas de examen, que si no inflan la similitud de
ítems sin relación. Sin la bandera el cálculo es el de siempre. `sugerir-arquetipos` siempre
aplica esa limpieza.

**Tú:** la similitud de texto falla con fórmulas. Para cada pregunta de examen decide, leyendo,
de dónde sale. Anótalo en `fuente` y `nivel` del paso 5. Busca sobre todo:

- **examen ← examen anterior**: la señal más fuerte de reciclaje;
- **tarea nueva ← tarea vieja**;
- **preguntas "nuevas"**: salen de la clase o de ningún lado.
- **Convención para tareas:** se asume que las tareas se repiten entre semestres, por lo que un
  examen viejo puede citar un ejercicio de una tarea actual como su `fuente`.

## 5. Arquetipos y etiquetas (tú)

### 5.1 Arquetipos, grupos, restricciones y perfil

- **Si el kit trae `materias/<id>/materia.toml` para esta materia, o el usuario sube uno, úsalo
  tal cual:** no inventes arquetipos nuevos. Así las probabilidades se pueden comparar entre
  corridas y chats. Solo agrega un arquetipo si aparece material que ninguno cubre, y anótalo en
  `supuestos.md`.
- Si no existe, corre `python ap.py sugerir-arquetipos <id>` para generar **unidades sugeridas**
  en `05_arquetipos_sugeridos.json` (grupos del temario por similitud TF-IDF y términos
  característicos; `K` = número de `[unidades]` si existen, o el `K` de mejor silueta).
  Dentro de cada unidad sugerida, define los arquetipos finos de 6 a 14 **tipos de pregunta**
  usando el temario y documenta en `supuestos.md` qué unidades o grupos fusionaste o separaste.
  Un arquetipo es "lo que se practica" (p. ej. "Método del potencial: U, equilibrios, estabilidad,
  retrato fase"), no un tema amplio. Escríbelos en `trabajo/<id>/materia.toml` (plantilla en
  `materias/_plantilla/materia.toml`) con sus `[unidades]` y minutos estimados.
- **Perfil de la materia** (`perfil` en `materia.toml`): elige el que corresponda del Anexo A
  (`analisis`, `algebra`, `probabilidad_estadistica`, `optimizacion`, `ecuaciones_diferenciales`,
  `computacional`). Fija la rúbrica de dificultad por defecto y los verificadores sugeridos.
- **Unidades** (`[unidades]`, obligatorio): asigna cada arquetipo a una unidad del temario
  (p. ej. `contraste = ["H", "I", "J", "K"]`). La p de un arquetipo depende de qué tan fino
  partiste el temario. En cambio, las **preguntas esperadas por unidad** sí son comparables entre
  corridas y chats, y la ficha las reporta.
- **Grupos** (`[grupos]`): bloques del temario para los que importa la probabilidad de "al menos
  una" (p. ej. `contraste = ["H", "I", "J", "K"]`).
- **Restricciones** (`[restricciones]`): lo que el profe anunció o lo que se cumplió en todos
  los moldes. Por ejemplo:
  - `obligatorios = ["T"]`: parte de teoría siempre presente;
  - `al_menos_uno_de = [["H", "I", "J", "K"]]`;
  - `puntos = { T = 20 }`.

  El modelo y el armado las respetan. **No alteres sorteos a mano**: si una restricción no se
  puede expresar, dilo en `supuestos.md`.

### 5.2 Etiquetas

```
python ap.py plantilla-etiquetas <id>
```

Esto crea `05_etiquetas.csv` con una fila por ítem. Llena para **cada pregunta de examen y cada
ejercicio de tarea del alcance**:

| Columna | Valor |
|---|---|
| `arquetipo` | Letra, o `-` si no es del alcance |
| `fuente` | id del ítem del que sale (solo en exámenes) |
| `nivel` | `casi copia` \| `adaptación` \| `nueva` |
| rasgos de la rúbrica | Enteros según el Anexo A y `materia.toml` |
| `bloom` | recordar, comprender, aplicar, analizar, evaluar o crear (Anexo B) |
| `dok` | 1-4 (Anexo B) |
| `minutos` | Estimado para un alumno preparado |
| `puntos` | Puntos que obtuvo el alumno, si los dio |

**Consistencia:** etiqueta los rasgos de los exámenes **dos veces**, la segunda sin mirar la
primera, y corre `python ap.py acuerdo <id>`. Revisa a conciencia los rasgos con desacuerdo y
deja una sola versión. Si un rasgo sale con α bajo pero con un acuerdo exacto alto (≥ 80 %) y una
categoría dominante, el script lo avisa (`avisos` de `05_acuerdo.json`): α penaliza la baja
varianza, así que revisa los desacuerdos puntuales en vez de descartar el rasgo.

**Punto de control:** muestra al usuario la tabla de arquetipos y las fuentes de cada pregunta
de examen (no todos los rasgos). Si dijo "hazlo todo", sigue.

**Nivel de reciclaje (`nivel`), regla para no sesgar:** usa `nueva` solo si después de revisar
`04_similitud.json` y de leer las tareas y exámenes previos no encuentras ningún ejercicio con la
misma técnica sobre un objeto parecido. Ante la duda entre `adaptación` y `nueva`, elige
`adaptación` y cita la `fuente` más cercana. Marcar `nueva` "por prudencia" subestima el
reciclaje, que es la señal más útil para el alumno.

## 6. Dificultad y modelo [script]

```
python ap.py dificultad <id>
python ap.py modelo <id>
```

- `06_dificultad.json`:
  - score de 0 a 10 por ítem;
  - examen contra tarea, global y por pares, con IC bootstrap y prueba de permutación;
  - robustez de pesos;
  - correlación con las calificaciones, si las hay.
- `07_modelo.json`:
  - probabilidad de que salga cada arquetipo, con intervalo creíble y rango de sensibilidad;
  - probabilidad de que haya demostración;
  - combinaciones más probables;
  - backtesting, si hay 2 o más exámenes del mismo parcial.
  - `chequeo_predictivo`: percentil de q, minutos y mezcla de reciclaje de cada examen del molde
    dentro de lo simulado (con n) y avisos si cae fuera de 5-95;
  - `robustez_etiquetado`: si hay una segunda pasada de etiquetas (`pasada = 2`), cuánto cambian
    las probabilidades por arquetipo y por unidad al correr el modelo con ella.

Los pesos del material, el molde, la rotación y el formato salen **automáticamente** de
`05_etiquetas.csv` y `materia.toml`. No los inventes a mano.

**Recencia (opcional).** `[modelo] semivida_semestres = <x>` hace que cada examen del molde pese
`0.5 ** (antigüedad / x)` (antigüedad en semestres desde `objetivo.fecha`). Sin esa clave todos
pesan igual. No la actives "porque sí": compara con `python ap.py backtesting <id>` con y sin ella
(ver `docs/pruebas_chat/recencia_2026-12-10.md`) y reporta ambos resultados.

**Exámenes con más preguntas que arquetipos (`q > |K|`).** Por defecto un arquetipo aparece como
máximo una vez por examen simulado (`[modelo] max_por_arquetipo = 1`), así que un tamaño `q`
mayor que el número de arquetipos nunca se acepta (`07_modelo.json` lo avisa en `avisos_modelo`).
Si el examen real repite tipos de pregunta (finales largos), define arquetipos más finos o sube
`max_por_arquetipo` en `materia.toml`; con valor > 1, `p_base` de un arquetipo es el **número
esperado de preguntas** de ese tipo por examen (puede superar 1), no una probabilidad. Con valor > 1, `07_modelo.json` trae además `p_al_menos_uno` (fracción de exámenes
simulados donde el arquetipo aparece al menos una vez), que es la que usan `evaluar` y `backtesting`
para Brier y log score; el error en preguntas por unidad sigue usando `p_base`.

## 7. Banco de ejercicios (tú) + verificación [script]

Para cada arquetipo con probabilidad ≥ 0.2, escribe **al menos 3 ejercicios nuevos** en
`08_banco.md` con este formato:

```markdown
## B-A-1
arquetipo: A
nivel: adaptación
familia: A-potencial
basado_en: T4:12
rasgos: entregables=4, parametro=0, tecnica=1, demostracion=0, algebra=1, casos=1
enunciado: |
  Usando el método del potencial ... $\ddot x = \sin x \cos x$ ...
solucion: |
  U(x) = ...
verificacion: |
  # Python (sympy/numpy) que hace assert de la solución.
```

- `nivel:` indica la distancia al material original (`casi copia`, `adaptación` o `nueva`);
  es obligatorio para que `armar` pueda llenar cada hueco al nivel pedido por el sorteo.
  Para todo arquetipo con probabilidad ≥ 0.2, cubre **los tres niveles** (al menos un
  ejercicio de cada uno), y añade ejercicios adicionales en los niveles más frecuentes de los
  arquetipos con mayor probabilidad.
- `familia:` identifica variantes estructuralmente análogas para penalizar que aparezcan en
  simulacros distintos (opcional; por defecto toma el valor de `basado_en` o el id).
- En ejercicios puramente demostrativos, escribe `verificacion: manual` en una línea.
- Varía números y funciones, pero conserva lo que se practica y la redacción del profe.
- Las variantes deben quedar a ±1 punto de dificultad del objetivo que reporta `07_modelo.json`
  para su arquetipo. Calcula sus rasgos con la misma rúbrica; no "declares" la dificultad.
- Números limpios, pero no triviales.
- **Todo valor numérico que des en un enunciado** (cuantiles, probabilidades, valores de una
  función de distribución, límites de un intervalo exacto) se calcula con código, no de memoria.
  Antes de armar, corre `python ap.py verificar-enunciados <id>`.

Luego corre `python ap.py verificar <id>`. Ejecuta cada bloque `verificacion` en un
subproceso con límite de tiempo y marca el ejercicio como verificado o no (`08_verificacion.json`).
Corrige los que fallen. Las demostraciones se revisan leyéndolas y quedan marcadas con
`verificacion: manual`.

## 8. Armado de simulacros [script]

```
python ap.py armar <id> --n 5 --semilla 2026
```

Elige 5 exámenes que juntos reproducen las probabilidades del modelo (sorteo balanceado),
respetan el formato (número de preguntas, puntos, minutos) y quedan en la dificultad total de los
exámenes "molde". Escribe:

- `entregables/SIMULACROS.md`: solo enunciados, con encabezado de examen;
- `entregables/SOLUCIONES.md`: aparte;
- `entregables/simulacros.tex`, y el `.pdf` si hay `pdflatex`.

## 9. Ficha técnica y guía del parcial

Hay **dos productos**. La ficha técnica sale siempre. La guía completa del temario solo sale si el
usuario la pide (§11).

### 9.1 Ficha técnica [script + tú]

```
python ap.py ficha <id>
```

Escribe `entregables/FICHA_TECNICA.md` **solo con cifras de los JSON**: tú no copias números a
mano. Contiene:

1. **Formato esperado del examen:** partes, número de preguntas, puntos, minutos y lo obligatorio
   (lo anunciado por el profe va en `materia.toml [restricciones]`, §5.1).
2. **Tabla de temas:** probabilidad de que salga (con intervalo y rango de sensibilidad), puntos
   esperados, nivel típico (casi copia, adaptación o nueva), dificultad media y evidencia (ids).
3. **Grupos:** probabilidad de que salga *al menos una* pregunta de cada grupo definido en
   `materia.toml` (p. ej. "contraste de hipótesis" = H, I, J, K).
4. **Exámenes más probables:** las combinaciones de temas más frecuentes en la simulación.
5. **Plan de cobertura (Pareto):** temas ordenados por puntos esperados por hora de estudio, con
   el porcentaje acumulado de puntos cubiertos y las horas acumuladas. Ejemplo de lectura: "con
   A, C y E cubres en promedio el 58 % de los puntos".
6. **Ejercicios prioritarios por tema:** primero los que ya fueron fuente de una pregunta de
   examen, luego sus casi copias y adaptaciones, y al final el resto de la tarea.
7. **Tu desempeño** (solo si hay calificaciones): temas donde perdiste más puntos.

Después escribe `entregables/GUIA_PARCIAL.md` (plantilla `plantillas/GUIA_PARCIAL.md`) con la
interpretación. Toda cifra que cites sale de la ficha o de los JSON, con el mismo nivel de
intervalo, y cada tema cita ids de `03_items.jsonl`. Secciones:

0. **Ficha de ejecución:** versión del protocolo y modo; pasos [script] ejecutados y hechos a
   mano; archivos usados e ignorados; ajustes manuales (si alteraste un sorteo, di cuál y por
   qué).
1. **Qué entra y qué supuse.**
2. **Cómo examina este profe:** reciclaje (pares más fuertes), examen contra tarea (con su
   intervalo y conclusión), formato.
3. **Cómo estudiar con la ficha:** qué temas primero y por qué, según el plan de cobertura.
4. **Lista de estudio literal.**
5. **Plan de estudio** por días hasta la fecha del examen (o en días relativos), con técnicas de
   eficacia comprobada (Dunlosky et al., 2013):
   - **práctica de recuperación:** resolver sin ver la solución (ejercicios y simulacros), no
     releer;
   - **práctica espaciada:** cada tema vuelve al menos 2 veces, con días de separación;
   - **práctica intercalada:** mezclar tipos de problema en una misma sesión una vez dominados
     por separado. La evidencia es más débil, úsala como complemento.
6. **Limitaciones.**

Corre `python ap.py validar-guia <id>` al final. Si falla, corrige antes de entregar.

Antes de entregar, valida citas, cifras de la tabla y vigencia de las salidas con:

```
python ap.py validar-guia <id>
```

## 10. Entrega

Dale al usuario:

- `FICHA_TECNICA.md` y `GUIA_PARCIAL.md`;
- `SIMULACROS.md` (o el PDF) y `SOLUCIONES.md`;
- un zip de `trabajo/<id>/` (sin `00_crudo/`), para auditar el análisis o retomarlo en otro chat.

Dile que abra las soluciones solo después de hacer cada simulacro. Al final ofrécele la **guía
completa del temario** (§11) si no la pidió.

## 11. Guía completa del temario (solo si el usuario la pide)

Es un documento de estudio de principio a fin, tipo libro: teoría desde cero, ejemplos resueltos
del nivel del examen, estrategia y examen simulado. Se escribe en LaTeX con
`plantillas/guia_completa/guia.tex` (cajas de color ya definidas) y se compila a PDF. Lee
`plantillas/guia_completa/ESTRUCTURA.md` antes de empezar.

### 11.0 Consenso entre chats (opcional, recomendado)

Si el usuario ya corrió el protocolo en otra IA y sube ese zip de `trabajo/`, corre
`python ap.py consenso trabajo/<id> <otro_trabajo>`. La guía reporta las preguntas esperadas por
unidad de cada corrida, su promedio y su diferencia como "incertidumbre de etiquetado". Donde
las corridas discrepen, dilo.

### 11.1 Estructura obligatoria

0. **Antes de empezar:**
   - cómo usar la guía;
   - **la ficha técnica completa (§9.1) como primer capítulo**;
   - cómo es el examen;
   - mapa del curso (cómo se conectan los temas);
   - caja de herramientas matemáticas previas.
1. **Un capítulo por bloque del temario**, en el orden del curso. En cada sección, en este orden:
   - Intuición;
   - Definición precisa;
   - Resultados, **con todas sus hipótesis**;
   - Procedimiento paso a paso;
   - Ejemplos resueltos, primero los que salieron en examen, con su id;
   - Caja "En el examen": probabilidad del tema en la ficha, cómo aparece y ids de evidencia;
   - Errores comunes;
   - Conexión con otros temas.

   Al final del capítulo, ejercicios propuestos con solución.
2. **Estrategia para el examen:**
   - protocolo para cualquier problema;
   - diccionario "frase del enunciado → herramienta";
   - mapa de decisión;
   - checklist de lo que más se olvida;
   - errores que más puntos cuestan;
   - atajos;
   - teoría tipo verdadero/falso y completar, si el profe pone Parte I;
   - plan de los últimos días.
3. **Examen final simulado**, con el formato de la ficha, y sus soluciones aparte.
4. **Formulario y tablas** (las que el profe permite o da en el examen).

### 11.2 Rigor (no negociable)

- **Solo el temario del material.** Todo tema sale del temario, las láminas, las notas, las
  tareas o los exámenes del zip. Puedes completar la teoría estándar de un tema que sí está en
  el material (definiciones y teoremas de libro), pero no agregues temas nuevos.
- **Fuente en cada ejemplo:** "(Parcial 1 2025, P2)" o "(Tarea, Bloque_2:19)"; si es tuyo,
  "(propio)".
- **Verificación con código:** cada ejemplo resuelto y cada ejercicio propuesto con resultado
  calculable lleva un bloque de verificación en `10_verificacion_guia.md`, con el mismo formato
  que `08_banco.md`. Corre `python ap.py verificar <id> --archivo 10_verificacion_guia.md`. Lo
  que no se pueda verificar (demostraciones) se marca `manual` y lo relees.

  Usa los ayudantes de `analisis_profesor.verificadores`: integrar a 1, momentos, EMV numérico,
  Monte Carlo para probabilidades y cuantiles, programas lineales, EDO numéricas.
- **El examen simulado también se verifica:** cada resultado numérico de sus soluciones lleva su
  bloque en `10_verificacion_guia.md`, igual que los ejemplos. (Un error de signo en una potencia,
  1 − Φ(k − 1) contra Φ(1 − (k − 1)), pasó sin verificar en la ronda 3.)
- **Hipótesis completas:** en las cajas de Resultado escribe todas las hipótesis. Una afirmación
  con una hipótesis faltante es exactamente lo que el profe pregunta en verdadero/falso.
- **Notación del curso:** usa la notación y la parametrización del material (p. ej. tasa o media
  en la exponencial) y decláralas en la portada.
- **Compilación:** el PDF compila sin errores. Si no hay `pdflatex`, entrega el `.tex` y dilo.

### 11.3 Cómo trabajar si es largo

Escribe y verifica un capítulo a la vez y guárdalo en `entregables/guia_completa/cap_NN.tex`.
Si el contexto o el tiempo no alcanzan, entrega los capítulos terminados y di en la ficha de
ejecución cuáles faltan; el usuario puede pedir "continúa la guía" en otro chat subiendo el zip
de `trabajo/`.

---

## Reglas

- **Solo el zip.** Usa únicamente los archivos que te dio el usuario en esta conversación. No uses
  tu memoria del usuario, otras conversaciones, proyectos suyos ni lo que "suele" venir en un
  curso con ese nombre. Todo tema, pregunta o afirmación sobre el profe en la guía debe citar al
  menos un id de `03_items.jsonl` como evidencia; si no lo puedes citar, no lo escribas.
- **No leas análisis previos.** Si el zip trae resultados de análisis anteriores (carpetas
  `salidas/`, guías, simulacros, `.json` de resultados, documentos tipo `MEJORAS_Y_USO`),
  márcalos `tipo=otro` en el inventario, no los abras y anótalo en `supuestos.md`.
- **No simules el protocolo.** Si no pudiste correr un paso [script], dilo en tu primer mensaje y
  en la ficha de ejecución; nunca presentes cifras como si vinieran de los scripts.
- **No inventes fechas.** Si no sabes la fecha del examen, el plan va en días relativos
  ("Día 1, Día 2..."). No fijes una fecha supuesta.
- **No exageres.** Una coincidencia aproximada no "reproduce exactamente" nada; usa el lenguaje
  de la conclusión que dan los JSON ("no concluyente", "distinguible de cero").
- **No inventes material:** ni preguntas de examen, ni fechas, ni calificaciones. Si algo no está
  en el zip, es un supuesto y va en `supuestos.md`.
- **Las cifras las dan los scripts.** En modo sin código, di explícitamente que son
  aproximaciones manuales (Anexo C).
- **Privacidad:** las calificaciones del alumno no salen de `trabajo/`.
- **Pocos datos = intervalos anchos.** Dilo; no conviertas una probabilidad de 0.45 en "va a
  salir".
- **Si el usuario sube un examen nuevo después** (por ejemplo, el parcial real), agrégalo, corre
  los pasos 3 a 6 de nuevo y compara contra `07_modelo.json` anterior (diario de predicciones).
  Antes de re-correr el modelo, **guarda una copia** de la predicción en `predicciones/<id>/`:
  `07_modelo.json` lleva `fecha_prediccion` y `version_protocolo`, y
  `python ap.py evaluar <id> <examen>` rechaza una predicción fechada después del examen.

---

## Anexo A: rúbrica de rasgos de dificultad y perfiles por área

Cada rasgo va de su base (no suma) a su máximo:

Score = 10 · Σ peso·(x − base) / Σ peso·(máx − base).

`materia.toml [rasgos]` puede redefinir la rúbrica completa.

**Rúbrica base** (todas las áreas):

| Rasgo | Peso | Base-máx | Ancla |
|---|---|---|---|
| `entregables` | 0.6 | 1-5 | Número de cosas distintas que pide (calcular, clasificar, dibujar, justificar...) |
| `parametro` | 1.2 | 0-2 | 0 sin parámetro; 1 un valor crítico; 2 varios regímenes |
| `dimension` | 0.5 | 1-4 | 1 escalar; 2 plano o 2 variables; 3 R³; 4 Rⁿ o abstracto |
| `tecnica` | 1.2 | 0-3 | 0 receta directa; 1 truco o cambio de variable; 2 construcción; 3 argumento global |
| `demostracion` | 1.0 | 0-2 | 1 aplicar un teorema a un caso; 2 demostración abstracta |
| `algebra` | 0.6 | 0-2 | Carga de cuentas: 0 poca; 2 mucha o fea |
| `computo` | 0.5 | 0-2 | 1 programar algo corto; 2 simulación o programa completo |
| `casos` | 0.4 | 1-4 | Casos o regímenes a analizar |

**Rasgos extra por perfil** (se suman a la base; peso 0.8 y rango 0-2 salvo que se indique):

| Perfil | Rasgos extra | Verificadores sugeridos |
|---|---|---|
| `analisis` | `epsilon_delta`, `contraejemplo` | sympy (límites, series), comprobación numérica |
| `algebra` | `abstraccion` (0-3), `construccion` | sympy (matrices, polinomios) |
| `probabilidad_estadistica` | `soporte` (soporte o región no trivial), `distribucion` (identificar o derivar la distribución), `asintotico` | integrar a 1, momentos, EMV numérico, Monte Carlo, `scipy.stats` |
| `optimizacion` | `modelado` (plantear el modelo), `sensibilidad` | `scipy.optimize.linprog` y `minimize`, verificación de KKT |
| `ecuaciones_diferenciales` | `no_hiperbolico` (0-1), `global` (0-1) | sympy (`dsolve`), integración numérica |
| `computacional` | `algoritmo`, `complejidad` | ejecutar el código con casos de prueba |
| `fisica` | `modelado_fisico`, `analisis_dimensional` | análisis dimensional, límites asintóticos, integración numérica / EDO (`verificadores`) |
| `ciencias` | `modelado_experimental`, `interpretacion_datos` | conservación/estequiometría, balances, ajuste y chequeo numérico |
| `economia` | `optimizacion_restringida`, `estatica_comparativa`, `equilibrio`, `interpretacion_economica` | optimización restringida (Lagrange/KKT), verificación de equilibrio (`verificadores`) |
| `actuaria` | `matematicas_financieras`, `tablas_vida`, `modelos_perdida`, `reservas` | valor presente, anualidades, tasas equivalentes, tablas de vida (`verificadores`) |
| `general` | *(ninguno; solo rúbrica base)* | cálculo simbólico/numérico o verificación acorde al curso |

**Anclas 0-2 para `economia` y `actuaria`:**

- `economia`:
  - `optimizacion_restringida`: 0 sin restricción o directa; 1 Lagrange con restricción de igualdad y solución interior; 2 KKT con desigualdades, soluciones de esquina o varias restricciones.
  - `estatica_comparativa`: 0 sin cambio de parámetros; 1 signo de derivada o elasticidad respecto a un parámetro; 2 descomposición completa (p. ej. Slutsky, teorema de la envolvente o matriz de impactos).
  - `equilibrio`: 0 no aplica o agente aislado; 1 equilibrio parcial o estratégico básico (oferta-demanda, Cournot/Bertrand simple); 2 equilibrio general, secuencial, con incertidumbre o múltiples equilibrios.
  - `interpretacion_economica`: 0 solo cálculo formal; 1 interpretar un resultado o multiplicador ($\lambda$, elasticidad); 2 discusión de bienestar, eficiencia, fallas de mercado o política económica.
- `actuaria`:
  - `matematicas_financieras`: 0 sin flujo financiero o tasa simple; 1 valor presente, tasas equivalentes o anualidad estándar ($a_{\overline{n}|}$, $\ddot{a}_{\overline{n}|}$); 2 flujos variables, diferidos, amortización o bonos con varias tasas.
  - `tablas_vida`: 0 no usa tabla de vida; 1 probabilidades de supervivencia/mortalidad ($_{t}p_x$, $_{t}q_x$) o esperanza $e_x$; 2 funciones conmutativas, seguros/anualidades contingentes ($A_x$, $\ddot{a}_x$) o varias vidas.
  - `modelos_perdida`: 0 sin variable aleatoria de severidad/frecuencia; 1 distribución de severidad o frecuencia individual (deducible o límite simple); 2 modelo colectivo compuesto ($S = \sum_{i=1}^N X_i$), reaseguro o riesgo de ruina.
  - `reservas`: 0 no calcula prima neta ni reserva; 1 prima neta única o nivelada por principio de equivalencia; 2 reserva matemática ($_{t}V_x$) prospectiva/retrospectiva, recursión de Thiele o modificación de gastos.

## Anexo B: Bloom revisado y Webb DOK (resumen operativo)

- **Bloom:**
  - *recordar*: definir o enunciar;
  - *comprender*: explicar o interpretar;
  - *aplicar*: ejecutar un procedimiento conocido;
  - *analizar*: descomponer, comparar casos, encontrar la estructura;
  - *evaluar*: justificar, decidir, demostrar que algo vale;
  - *crear*: construir un objeto o argumento nuevo (contraejemplo, función de Lyapunov,
    demostración original).
- **DOK:**
  1. recordar o reproducir un procedimiento de un paso;
  2. procedimiento de varios pasos con decisiones;
  3. razonamiento estratégico, justificar o planear, con más de una vía;
  4. razonamiento extendido entre conceptos (raro en un parcial).

El verbo no decide el nivel: decide lo que hay que pensar.

## Anexo C: modo sin código

- **Similitud:** decide leyendo; no reportes números de similitud.
- **Probabilidad por arquetipo:** regla de Laplace sobre conteos ponderados,
  `p_k ≈ (molde_k + 0.5·material_k + 1) / (total + K)`, escalada al número de preguntas, y di
  que es una aproximación.
- **Simulacros:** arma 5 a mano de modo que cada arquetipo aparezca un número de veces cercano a
  5·p_k.
- **Dificultad:** reporta el score por rúbrica, pero sin intervalos.
