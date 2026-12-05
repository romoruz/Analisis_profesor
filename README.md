# Análisis de profesor

Subes un **.zip** con el material de cualquier materia cuantitativa o científica (exámenes
pasados, tareas, problemarios, talleres, láminas o apuntes) a un chat de IA, y te devuelve **5
simulacros del próximo parcial, una ficha técnica y una guía de estudio**. La guía dice qué temas
es más probable que salgan, cuánto recicla el profesor, cómo distribuye los puntos y qué tan
difícil examina comparado con la tarea.

No hacen falta API keys. La IA del chat (Claude, ChatGPT, Gemini o Antigravity) sigue
[`PROTOCOLO.md`](PROTOCOLO.md) (v9):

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
| `PROTOCOLO.md` | Manual paso a paso (v9) que sigue la IA |
| `ap.py` + `src/analisis_profesor/` | CLI y motor de cálculo (solo librería estándar, `numpy` y `scipy`, con respaldo en Python puro) |
| `materias/` | Configuraciones listas (`estmat`, `sd2`) y `_plantilla/` para nuevas materias |
| `plantillas/` | Plantillas de `FICHA_TECNICA.md`, `GUIA_PARCIAL.md` y guía completa en LaTeX |
| `scripts/empaquetar_kit.sh` | Empaqueta `dist/kit_analisis_profesor.zip` limpio para chats (sin `legacy/` ni `tests/`) |
| `docs/METODOLOGIA_ESTADISTICA.md` | Fórmulas, supuestos, intervalos creíbles, validación y referencias |
| `docs/ROADMAP.md` | Historial de fases y pendientes |
| `AGENTS.md` | Reglas de desarrollo y verificación para colaboradores |
| `legacy/` | Análisis históricos (PL, SD-II) usados como regresión |
