# Análisis de profesor

Subes un **.zip** con el material de cualquier materia cuantitativa o científica (exámenes
pasados, tareas, problemarios, talleres, láminas o apuntes) a un chat de IA, y te devuelve **5
simulacros del próximo parcial, una ficha técnica y una guía de estudio**. La guía dice qué temas
es más probable que salgan, cuánto recicla el profesor, cómo distribuye los puntos y qué tan
difícil examina comparado con la tarea.

No hacen falta API keys. La IA del chat (Claude, ChatGPT, Gemini o Antigravity) sigue
[`PROTOCOLO.md`](PROTOCOLO.md) (v10):

- **la IA** lee, transcribe, clasifica el estilo de cada pregunta y redacta;
- **los scripts de `ap.py`** hacen las cuentas (similitud TF-IDF, dificultad, modelo bayesiano,
  sorteos balanceados, plan de estudio y verificación numérica), para que las probabilidades,
  intervalos y simulacros sean reproducibles y verificados.

## Cómo usarlo

### En un chat con ejecución de código (Claude, ChatGPT, Gemini)

1. Descarga el kit listo para chat:
   - Opción recomendada: el archivo `kit_analisis_profesor.zip` desde
     [Releases](https://github.com/romoruz/Analisis_profesor/releases) (o genéralo con
     `bash scripts/empaquetar_kit.sh`).
   - Alternativa directa:
     [main.zip](https://github.com/romoruz/Analisis_profesor/archive/refs/heads/main.zip).
2. Abre un chat nuevo y sube **dos archivos**: el zip del kit y el `.zip` con el material de tu
   materia.
3. Pega este mensaje:

> Descomprime el kit (`kit_analisis_profesor.zip` o `Analisis_profesor-main.zip`) y sigue su
> `PROTOCOLO.md` paso a paso con mi material (`<mi_material>.zip`). Materia: ___. Viene el parcial
> ___ el ___, temas: ___. Usa solo estos archivos (no tu memoria ni otras conversaciones). Si no
> puedes ejecutar código, dímelo al inicio. Al final dame `FICHA_TECNICA.md`, `GUIA_PARCIAL.md`,
> `SIMULACROS.md`, `SOLUCIONES.md` y el zip de `trabajo/`.

Opciones útiles en el mismo mensaje:
- **Guía completa tipo libro en PDF** (teoría, ejemplos resueltos verificados, estrategia, examen
  simulado y formulario; PROTOCOLO §11): agrega *"y también la guía completa del temario en PDF"*.
- **Materia ya configurada** (`materias/<id>/materia.toml`, p. ej. `estmat` o `sd2`): dilo
  explícitamente (*"usa `materias/estmat/materia.toml`"*).

Si el chat puede navegar pero no ejecuta archivos de código, dale el enlace directo a
[`PROTOCOLO.md`](https://raw.githubusercontent.com/romoruz/Analisis_profesor/main/PROTOCOLO.md):
trabajará en «modo sin código» (Anexo C).

### En tu computadora (Antigravity o Claude Code)

```bash
git clone https://github.com/romoruz/Analisis_profesor.git && cd Analisis_profesor
bash scripts/setup.sh
```

Copia tu `.zip` a `entrada/` y en el chat del agente escribe `/analizar entrada/<material>.zip` (o
ejecuta paso a paso `python ap.py ...`).

## Funciona para cualquier materia de ciencias, matemáticas o ingeniería

Si tu materia no está en `materias/`, la IA parte de
[`materias/_plantilla/materia.toml`](materias/_plantilla/materia.toml) y elige el perfil del
Anexo A que mejor describe el curso (o deja `perfil = "general"`):

- **Matemáticas:** `analisis`, `algebra`, `ecuaciones_diferenciales`, `optimizacion`, `general`
- **Probabilidad, Estadística y Datos:** `probabilidad_estadistica`
- **Física e Ingeniería:** `fisica`, `ecuaciones_diferenciales`, `general`
- **Química, Biología y Ciencias Experimentales:** `ciencias`, `general`
- **Computación y Algoritmos:** `computacional`

Cada perfil ajusta los rasgos de dificultad (p. ej. demostraciones $\varepsilon$-$\delta$, modelado
físico, análisis dimensional, soporte probabilístico o complejidad algorítmica) y sugiere
verificadores reproducibles (`verificadores.py` + verificación numérica de enunciados).

## Estructura del proyecto

| Ruta | Qué contiene |
|---|---|
| `PROTOCOLO.md` | Manual paso a paso (v10) que sigue la IA |
| `ap.py` + `src/analisis_profesor/` | CLI y motor de cálculo (solo librería estándar, `numpy` y `scipy`, con respaldo en Python puro) |
| `materias/` | Configuraciones listas (`estmat`, `sd2`) y `_plantilla/` para nuevas materias |
| `plantillas/` | Plantillas de `FICHA_TECNICA.md`, `GUIA_PARCIAL.md` y guía completa en LaTeX |
| `scripts/empaquetar_kit.sh` | Empaqueta `dist/kit_analisis_profesor.zip` limpio para chats (sin `legacy/` ni `tests/`) |
| `docs/GUIA_NUEVA_MATERIA.md` | De un zip a la ficha técnica en 30 minutos, con un `materia.toml` de ejemplo por perfil (`docs/ejemplos_materia/`) |
| `distribucion/` | Claude Skill, instrucciones para Custom GPT y Gem; viaja dentro del kit |
| `docs/METODOLOGIA_ESTADISTICA.md` | Fórmulas, supuestos, intervalos creíbles, validación y referencias |
| `docs/ROADMAP.md` | Historial de fases y pendientes |
| `AGENTS.md` | Reglas de desarrollo y verificación para colaboradores |
| `legacy/` | Análisis históricos (PL, SD-II) usados como regresión |

## Pendiente de verificar con datos reales

Estos criterios dependen de material que no está en el repositorio (los exámenes de SD-II y la
corrida de estmat de la ronda 3), así que no se han podido confirmar. Los tests que los cubren
están marcados `real` y se saltan solos si faltan los datos:

```bash
AP_SD2_ZIP=<ruta/a/estudio_parciales.zip> AP_ESTMAT_RONDA3=<ruta/a/trabajo/estmat> pytest -m real
```

| Tarea | Qué falta confirmar | Dónde |
|---|---|---|
| 3.2 similitud de fórmulas | Que con el corpus real de SD-II `P2_2026-10-19:Q1` salga parecido a `T4:3a` (`ap.py similitud <id> --formulas`) | corrida con SD-II |
| U.10.4 limpieza LaTeX | Que `sugerir-arquetipos` sobre estmat (ronda 3) no baje las cifras de U.3 y que SD-II siga ±0.01 en similitud (el valor por defecto de `similitud` no cambió; la limpieza es opcional con `--limpiar-latex`) | `tests/test_arquetipos.py` (estmat) y `tests/test_similitud.py` (SD-II) |

## Validación histórica (backtesting sin fuga, H.5 / U.8)

`ap.py backtesting <materia>` ordena los exámenes reales por fecha y predice cada examen desde el
tercero usando únicamente exámenes previos como molde (conservando tareas completas bajo el supuesto
de repetición entre semestres). Todos los promedios son **exploratorios ($n < 10$)** y se reportan
tal como salieron, sin ajustar el modelo para ganar (detalle completo en
[`docs/pruebas_chat/backtesting_2026-12-07.md`](docs/pruebas_chat/backtesting_2026-12-07.md)):

| Materia | $n$ evaluados | Modelo (Brier / Log / MAE_u) | Uniforme ($N/K$) | Frec. Laplace | Último examen | Dónde NO gana el modelo |
|---|---|---|---|---|---|---|
| `estmat` (ronda 3) | 5 | 0.2179 / 0.6231 / 0.9191 | 0.2408 / 0.6748 / 0.9833 | 0.2377 / 0.8379 / **0.8637** | 0.5000 / 3.4544 / 1.3000 | Pierde frente a `frecuencia_laplace` en `MAE_u` promedio (`0.9191` vs `0.8637`) y en las 3 métricas en `P1_2025`. |
| `SD-II` (`legacy`) | 2 | 0.1922 / 0.5740 / 0.4860 | 0.2100 / 0.6122 / 0.5000 | 0.1941 / **0.5706** / **0.4773** | 0.3500 / 2.4184 / 0.5000 | Pierde frente a `frecuencia_laplace` en LogScore (`0.5740` vs `0.5706`) y `MAE_u` (`0.4860` vs `0.4773`), y frente a `uniforme` en `P2_2026-10-19` (`3/4` preguntas fuera de `A..J`). |
