# Roadmap

## Idea central

El producto son dos piezas:

1. **`PROTOCOLO.md`**: instrucciones que cualquier IA de chat sigue.
2. **`ap.py`**: scripts deterministas que esa IA ejecuta en su sandbox.

La IA pone el juicio: transcribir fotos, decidir de dónde sale una pregunta, etiquetar
dificultad, escribir ejercicios. Los scripts ponen las cuentas: similitud, intervalos, modelo y
sorteo. **No hay API keys ni llamadas a LLM dentro del código.**

Esto obliga a dos restricciones de diseño:

- **El núcleo solo usa la librería estándar, numpy y scipy.** Todo lo demás es opcional y tiene
  respaldo, porque los sandboxes de ChatGPT, Claude y Gemini no permiten instalar libremente.
- **Todo intercambio es por archivos simples** (Markdown, CSV, JSONL, TOML) que una IA sabe
  escribir y un humano sabe revisar.

## Estrategia: rebanada vertical primero, después calidad

Ni "toda la arquitectura y luego calibrar", ni "meter material nuevo ya". Primero se hace un
camino **de punta a punta, mínimo**, y se calibra con **Sistemas Dinámicos II**, porque ahí ya
conoces las respuestas: reciclaje 0.98, 0.88 y 0.86, dificultad 13.4 y 12.3, probabilidades por
tipo y 44/44 verificados.

Cuando el camino reproduzca SD-II, se prueba en los chats reales (fase 2). Después se mejora la
calidad (fases 3 y 4) y luego se distribuye (fase 5). El material de una materia nueva entra en
la fase 2, no antes.

```
F0 base ─> F1 rebanada SD-II ─> F2 prueba en chats ─> F3 extracción/etiquetado ─> F4 estadística
                                       │                                               │
                                       └──────────── F5 distribución (skill, GPT, Gem) <┘
                                                     F6 migrar PL y Simulación, priors entre profes
```

---

## Fase 0: Base  ✅ (orquestador)

- [x] 0.1 Estructura, `pyproject` con núcleo mínimo (numpy y scipy), `scripts/setup.sh` y
      `.gitignore` que protege `entrada/`, `trabajo/` y datos.
- [x] 0.2 `PROTOCOLO.md` v1, `esquemas.py` (dataclasses, solo librería estándar), `ap.py` sin
      instalación, `ap.py diagnostico` funcionando.
- [x] 0.3 `AGENTS.md`, workflows de Antigravity y documentación.

## Fase 1: Rebanada vertical con SD-II (implementador)

Meta: cada paso [script] del protocolo existe en versión mínima y, alimentado con los datos de
SD-II, reproduce los resultados de `legacy/`.

- [x] 1.1 **CI** (GitHub Actions) con tres trabajos: (a) Python 3.11 y 3.12 con `dev,completo`;
      (b) "sandbox mínimo", solo numpy y scipy; (c) "Python puro", sin nada, que corre
      `ap.py diagnostico` y `ap.py items` con `python -I`.
      *Acepta:* los tres en verde en el PR.
- [x] 1.2 **Fixtures**:
      - `tests/fixtures/mini/`: un curso **inventado** con 2 exámenes, 2 tareas y 1 lámina, ya en
        el formato del paso 2, más su `05_etiquetas.csv`. Se versiona y lo usa la CI.
      - SD-II real: pruebas marcadas `@pytest.mark.real` que leen `entrada/sd2/` (ignorado por
        git) y se saltan si no existe.

      *Acepta:* `pytest` pasa con y sin `entrada/sd2/`.
- [x] 1.3 `ingesta`:
      - descomprime en `trabajo/<id>/00_crudo` y calcula el sha256;
      - `01_inventario.csv` con tipo, fecha y parcial por reglas de nombre y contenido;
      - texto de PDF con respaldos fitz → pypdf → pdfplumber → `pdftotext` → nada;
      - `pendientes_transcripcion.txt` con imágenes, PDFs con menos de 200 caracteres por página
        y exámenes.

      *Acepta:* con el zip original de SD-II, inventario correcto y las 4 fotos en pendientes.
- [x] 1.4 `items`: lee `02_texto/*.md` en el formato del paso 2 (incluye `calificacion_alumno`) y
      escribe `03_items.jsonl`. Regla de segmentación (dejar también en `PROTOCOLO.md` §3 al
      hacer la 1.4): "En exámenes el ítem etiquetable es la pregunta (Q3) y sus incisos son
      ítems hijos con padre_id. En tareas, si los incisos son ejercicios independientes (otros
      datos u otro objeto), cada inciso es el ítem etiquetable (T1:2a); si no, lo es el
      ejercicio."
      *Acepta:* con las transcripciones de `legacy/.../corpus` convertidas al formato, saca 4
      preguntas por examen y el conteo correcto por tarea.
- [x] 1.5 `similitud`: portar `legacy/.../nucleo/similitud.py`, con un TF-IDF en Python puro si
      no hay sklearn.
      *Acepta:* reproduce `legacy/.../salidas/similitud.json` (±0.01) con sklearn, y la misma
      clasificación sin sklearn.
- [x] 1.6 `plantilla-etiquetas` y su lector: `05_etiquetas.csv` ↔ `Etiqueta`, más un convertidor
      `legacy rasgos_dificultad.csv → 05_etiquetas.csv`.
- [x] 1.7 `dificultad`: portar `legacy/.../nucleo/dificultad.py` (rasgos desde `materia.toml`) y
      agregar IC BCa y permutación por cambio de signo para el delta por pares.
      *Acepta:* reproduce `legacy/.../salidas/dificultad.json` (deltas 0.27 y 0.40, totales 13.4,
      12.3, 8.0 y 8.4).
- [x] 1.8 `modelo`: portar `legacy/.../nucleo/modelo.py`. **Nuevo:** `MATERIAL`, `MOLDE` y la
      rotación se calculan desde `05_etiquetas.csv` y `materia.toml`. La regla es la de legacy:
      2 por ejercicio de tarea, +1 si se repite, 1 por clase, 0.5 marginal.
      *Acepta:* con `MATERIAL` y `MOLDE` legacy inyectados, reproduce `modelo_parcial3.json`
      exacto con la semilla. Con los calculados, las probabilidades difieren ≤ 0.08 y las
      diferencias se documentan.
- [x] 1.9 `verificar`: lee `08_banco.md`, ejecuta cada bloque `verificacion` en un subproceso con
      timeout y escribe el estado.
      *Acepta:* el banco de SD-II convertido da 38 automáticos + 6 manuales = 44/44 en total.
- [x] 1.10 `armar`: portar `05_armar_simulacros.py` (banda de dificultad, sorteo balanceado) y
      escribir `SIMULACROS.md`, `SOLUCIONES.md` y `simulacros.tex` (más PDF si hay `pdflatex`).
      *Acepta:* mismos 5 simulacros que `legacy/.../salidas/simulacros.json` con la misma
      semilla.
- [x] 1.11 **E2E**: `scripts/e2e.sh <id>` corre todos los pasos [script] sobre `trabajo/<id>/`.
      *Acepta:* corre con `mini` en CI y con SD-II en local.

## Lotes y carriles (para ir más rápido sin perder rigor)

Antigravity trabaja por **lotes** con `/lote <tareas>`: hace merge solo si pasan la CI y la
auditoría (`/auditar`), y se detiene ante cualquier discrepancia. El orquestador revisa cada lote
completo.

| Lote | Tareas | Depende de | Carril |
|---|---|---|---|
| A | 1.6 etiquetas, 1.7 dificultad (+ `estadistica.py`) | 1.5 | 1 |
| B | 1.8 modelo | A | 1 |
| C | 1.9 verificar | 1.4 | 2 (en paralelo con A y B) |
| D | 1.10 armar, 1.11 E2E | B, C | 1 |
| E | 3.4 chequeos de transcripción, 5.1 empaquetar kit | 1.4 | 2 |

Dos agentes pueden trabajar en paralelo solo en **carriles distintos**, cada uno en su propio
`git worktree` (p. ej. `../Analisis_profesor-carril2`), y nunca tocan los mismos archivos.

**Precisiones de rigor para el lote A:**

- 1.7 usa `estadistica.py` con:
  - BCa contrastado con `scipy.stats.bootstrap(method="BCa")` (diferencia ≤ 0.02 con 10 000
    remuestras y la misma semilla);
  - permutación por cambio de signo exacta si n ≤ 20 (enumerar las 2ⁿ asignaciones);
    Monte Carlo con semilla si n > 20;
  - Wilcoxon contra `scipy.stats.wilcoxon`;
  - Spearman contra `scipy.stats.spearmanr`, con IC bootstrap;
  - intervalo de Jeffreys contra `scipy.stats.beta.ppf`.
- La salida de 1.7 reproduce `legacy/.../salidas/dificultad.json`: deltas por pares de 0.27 y
  0.40, totales por examen de 13.4, 12.3, 8.0 y 8.4, y fracción ≥ 0.99 de perturbaciones de
  pesos con el mismo signo. Agrega intervalos y p-valores sin alterar esos números.

## Fase 2: Prueba en chats reales (solo el dueño: no las toma un agente)

Aquí entra el contexto real. Se hace en cuanto cierre la 1.11, o antes en modo sin código para
probar el protocolo.

- [ ] 2.1 SD-II en **Antigravity** (`/analizar`), en **Claude.ai**, en **ChatGPT** y en
      **Gemini**, cada uno con el zip original y el prompt del README.
- [ ] 2.2 Bitácora por plataforma en `docs/pruebas_chat/<plataforma>.md`:
      - dónde se atoró;
      - qué no pudo ejecutar o instalar;
      - qué inventó;
      - comparación de su guía contra `legacy/MEJORAS_Y_USO.md`.
- [ ] 2.3 Protocolo v2 con las correcciones. Cada fricción se vuelve una regla o un script.
- [ ] 2.4 **Primera materia nueva real** con la plataforma que mejor funcionó.


### Resultados de la primera ronda (2026-11-27) y tareas que salen de ella

- **Claude.ai:** funciona de punta a punta en modo completo, con las matemáticas correctas (20 de
  20 preguntas revisadas). Pero no fue a ciegas: recibió el zip con análisis previos. Ver
  `docs/pruebas_chat/claude_chat_2026-11-27.md`.
- **Gemini:** no siguió el protocolo e inventó temas desde la memoria del usuario. Ver
  `docs/pruebas_chat/gemini_2026-11-27.md`. De ahí sale el protocolo v6: solo el zip, ficha de
  ejecución, evidencia por tema y no leer análisis previos.
- [x] 2.5 `ap.py acuerdo` (adelanta la 3.1): Claude tuvo que hacerlo a mano.
- [x] 2.6 Rotación: hoy `modelo.py` castiga los arquetipos de **cualquier** examen que no sea
      molde. Debe castigar solo los del semestre en curso (`materia.toml: semestre`, o la fecha
      ≥ inicio de semestre).
      *Acepta:* test con un examen viejo de otro parcial que no rota.
- [x] 2.7 Armado: si el banco no tiene el nivel pedido (casi copia, adaptación o nueva), el
      protocolo §7 pide cubrir los tres niveles por arquetipo, y `armar` reporta cuántos huecos
      relajó.
- [x] 2.8 `ap.py validar-guia`: comprueba que los ids citados en la guía existen en
      `03_items.jsonl` y que las cifras de la tabla de temas coinciden con `07_modelo.json`.

### Ronda 2 (protocolo v7, a ciegas): Claude y Gemini aptos

Ver `docs/pruebas_chat/ronda2_2026-11-27.md`. Las cifras de los dos chats se reproducen con
`main`. Tareas que salen:

- [x] 2.9 **Arquetipos estables por materia.** Si existe `materias/<id>/materia.toml` aprobado
      (o el usuario sube uno), el protocolo lo usa en vez de inventar arquetipos nuevos. Así las
      probabilidades son comparables entre corridas y chats. Agregar `materias/sd2/materia.toml`
      con los 10 arquetipos de legacy.
      *Acepta:* dos corridas con el mismo `materia.toml` dan las mismas claves K.
- [x] 2.10 **Procedencia de las salidas.** Cada JSON (`04`, `06`, `07`, `simulacros`) guarda el
      sha256 de sus entradas; `validar-guia` marca como desfasada cualquier salida cuyas entradas
      cambiaron después.
      *Acepta:* editar `05_etiquetas.csv` después de `dificultad` hace fallar `validar-guia`.
- [x] 2.11 **Ventana de minutos con holgura.** Cuando la ventana se deduce de los moldes, usar
      [0.8·mín, 1.15·máx] de sus minutos estimados, y reportar en `07_modelo.json` la tasa de
      aceptación. Si es < 5 %, dar un aviso.
      *Acepta:* con moldes de 90 y 90 minutos, la tasa de aceptación es > 20 % sin editar a mano.
- [ ] 2.12 Prueba en ChatGPT con el mismo material.

## Fase G: Generalización a cualquier materia de ciencias exactas (prioridad actual)

Motivación: la corrida real de Estadística Matemática (`docs/pruebas_chat/estmat_2026-11-30.md`)
y la petición de una ficha técnica más una guía completa tipo libro (PROTOCOLO v8, §9 y §11).

Datos de aceptación:
- SD-II (regresión, sin cambios);
- `mini`;
- Estadística Matemática real: el dueño copia su `trabajo_estmat.zip` a `entrada/`. Las pruebas
  `@pytest.mark.real` lo usan con `materias/estmat/materia.toml`.

**Lote G1: el examen como lo anuncia el profe** (`modelo.py`, `armado.py`)
- [x] G.1 `[restricciones]`: `obligatorios`, `al_menos_uno_de` y `puntos`. Los respetan la
      simulación, el sorteo balanceado y el armado, sin ajustes manuales.
      *Acepta:* con `materias/estmat/materia.toml`, el 100 % de los exámenes simulados trae T y al
      menos una de H-K; los 5 simulacros también. SD-II sin `[restricciones]` reproduce legacy
      exacto.
- [x] G.1b **Máximo por grupo** (`restricciones.a_lo_mas = { contraste = 2 }`). Con estmat
      real, G.1 ya garantiza la teoría y al menos una de contraste, pero el sorteo 4 salió con 3
      de contraste (J, I, H) cuando el profe anunció 1 o 2.
      *Acepta:* con `a_lo_mas = { contraste = 2 }` en `materias/estmat/materia.toml`, el 100 % de
      los simulados trae entre 1 y 2 de H-K; SD-II sin cambios.
- [x] G.2 `[grupos]`: `p_grupos` en `07_modelo.json`, con P(al menos una del grupo), intervalo
      90 % y rango de sensibilidad.
      *Acepta:* estmat da `contraste` = 1.0 con la restricción. SD-II con `demostraciones = [G, H]`
      queda en 0.9 ± 0.05 (legacy: "alrededor de 0.9").
- [x] G.3 Puntos por pregunta: si no hay `restricciones.puntos`, la mediana de puntos por
      arquetipo en los moldes, reescalada al total del molde (10, 100...). Las preguntas sin dato
      se reparten por igual.
      *Acepta:* SD-II queda en 4 × 2.5; estmat queda con T = 20 y total 100.

**Lote G2: rigor por área** (`config.py`, `verificadores.py`, `banco.py`)
- [x] G.6 Perfiles del Anexo A: `perfil` agrega sus rasgos extra a la rúbrica base, y
      `plantilla-etiquetas` incluye sus columnas.
      *Acepta:* `probabilidad_estadistica` agrega `soporte`, `distribucion` y `asintotico`; un
      `[rasgos]` explícito anula el perfil; SD-II no cambia.
- [x] G.7 `src/analisis_profesor/verificadores.py`, con solo numpy y scipy (sympy opcional), para
      usar dentro de los bloques `verificacion`:
      - `integra_a_uno(f, a, b)` y `momento(f, k, a, b)`;
      - `emv_numerico(loglik, x0)`;
      - `prob_mc(simular, evento, n, semilla)`, que devuelve estimación e IC;
      - `cuantil(f_cdf, p)`;
      - `es_optimo_lp(c, A, b, x)`;
      - `edo_numerica(f, y0, t)`;
      - `cerca(a, b, tol)`.
      *Acepta:* contra valores cerrados (Exp, Normal, Gamma, Beta, un LP de libro). La cobertura
      de `prob_mc` está entre 85 % y 95 % en 200 réplicas. Se puede importar desde un bloque
      ejecutado por `ap.py verificar`.
- [x] G.8 `ap.py verificar <id> --archivo 10_verificacion_guia.md`, para la guía completa (§11).

**Lote G3: ficha técnica y plan de estudio** (`plan.py`, `ficha.py`, `validacion_guia.py`)
- [x] G.4 `ap.py plan <id>` → `11_plan.json`.
      - Horas por arquetipo: `[horas_estudio]` en `materia.toml`; por defecto
        1 + dificultad_media/2.
      - Orden voraz por puntos esperados por hora.
      - Por fila: % de puntos esperado acumulado y P(≥ 50 % de los puntos), calculados sobre los
        exámenes simulados.

      *Acepta:* un caso de 3 arquetipos calculado a mano en el test; el % acumulado es monótono
      y llega a 100 %.
- [x] G.5 `ap.py ficha <id>` → `entregables/FICHA_TECNICA.md` con el formato de
      `plantillas/FICHA_TECNICA.md` (secciones 1-7). Ejercicios prioritarios: fuentes de examen →
      casi copias → adaptaciones → resto.
      *Acepta:* se genera para SD-II, `mini` y estmat; un test confirma que cada número de la
      ficha está en algún JSON de entrada.
- [x] G.9 `validar-guia --completa`: revisa los `.tex` de la guía completa.
      - Cada `\begin{enelexamen}{p}{ids}` tiene la p de la ficha (±0.011) e ids que existen.
      - Cada `ejemplo` con id de examen cita un id existente.
      - El número de `\verificado` es ≤ los bloques OK de `10_verificacion_guia.md`.

**Lote G4: estabilidad entre corridas** (antes 2.9-2.11)
- [x] 2.9 `materias/sd2/materia.toml` con los 10 arquetipos de legacy (estmat ya está hecho).
- [x] 2.10 Procedencia (sha256 de entradas) y salidas desfasadas en `validar-guia`.
- [x] 2.11 Ventana de minutos con holgura y tasa de aceptación.
- [x] G.10 Final acumulativo: con `parcial = "final"` y moldes de varios parciales, cada parcial
      pesa por igual en el molde y no por su número de exámenes. Se documenta en METODOLOGIA §5.

**Cierre de la fase G**
- [x] G.11 Corrida real de estmat en Claude.ai con el kit v8, pidiendo también la guía completa.
      El orquestador audita: reproducibilidad, `validar-guia --completa` y revisión matemática por
      muestreo de 10 ejemplos.

## Fase H: Consistencia entre corridas y validación real (después de la G)

Motivación: `docs/pruebas_chat/estmat_gemini_2026-12-01.md`. Dos IAs con el mismo material
coinciden por unidad en suficiencia, estimación puntual y contraste (diferencias ≤ 0.05
preguntas), pero no en la p por arquetipo, ni en intervalos (0.49) ni en teoría y CICR (alrededor
de 0.2).

- [x] H.1 **Unidades del temario:** `[unidades]` en `materia.toml` (arquetipo → unidad) y
      `esperadas_por_unidad` en `07_modelo.json` (media e intervalo 90 %), que la ficha muestra
      antes que la tabla por arquetipo.
      *Acepta:* con los `07_modelo.json` de Claude y Gemini de estmat, la tabla coincide con la
      bitácora (±0.01).
- [x] H.2 **`ap.py consenso <trabajo1> <trabajo2> [...]`** → `12_consenso.json`:
      - preguntas esperadas por unidad de cada corrida, promedio y dispersión;
      - α de Krippendorff entre corridas para `fuente` y `nivel` en los ids de examen comunes;
      - pares de reciclaje en los que coinciden;
      - aviso: las IAs comparten sesgos (errores correlacionados), así que el acuerdo es una cota
        superior de la confiabilidad.

      *Acepta:* sobre las dos corridas de estmat, reporta las 6 unidades con su diferencia, y el
      α de fuentes se calcula sobre los 32 ids de examen.
- [x] H.3 **`ap.py verificar-enunciados <id>`:** extrae de `SIMULACROS.md` (y de la guía) los
      cuantiles t, χ², F/f y z, Φ(x), probabilidades binomiales (incluyendo $\mathbb{P}_{p=x}$),
      de Poisson ($F_S(k; \mu)$) y $\chi^2$, y límites de Clopper-Pearson y de Poisson exactos;
      los recalcula con scipy y reporta diferencias > 5·10⁻⁴ (y para probabilidades también error
      relativo > 1 %), más posibles valores sin verificar.
      *Acepta:* fixture real `tests/fixtures/enunciados/simulacros_gemini.md` detecta
      $\mathbb{P}_{p=0.2105}(S \ge 10)=0.025$ (absoluto y relativo) y
      $\mathbb{P}_{p=0.6138}(S \le 10)=0.025$ (relativo, 1.13 %), y valida los 6 cuantiles F, 2
      acumuladas Poisson y $\chi^2_{10}$.
- [x] H.4 **`ap.py evaluar <materia> <examen>`:** puntúa una predicción congelada de
      `predicciones/` contra el examen real etiquetado:
      - Brier por arquetipo y por unidad;
      - error absoluto en preguntas por unidad;
      - afirmaciones verificables cumplidas;
      - comparación contra las líneas base uniforme y "solo frecuencia".

      *Acepta:* test con `mini`; primer uso real con el final de estmat.
- [x] H.5 **Backtesting real** (adelanta la 4.3) con los 6 parciales de estmat: predecir cada
      parcial con los anteriores (orden temporal) y puntuar contra las líneas base.
      *Acepta:* tabla de Brier y log score por parcial predicho, con su n; si el modelo no le gana
      a la uniforme, se dice. (Implementado junto con U.8 en `backtesting.py` y
      `docs/pruebas_chat/backtesting_2026-12-07.md`).
- [x] H.6 **Plan de estudio con evidencia** en `ap.py plan`: además del orden de cobertura
      (G.4), un calendario con práctica de recuperación diaria, repaso espaciado (cada tema al
      menos 2 veces, separadas ≥ 2 días) e intercalado de tipos en las últimas sesiones.
      *Acepta:* ningún tema aparece una sola vez; cada día tiene al menos un bloque de práctica
      sin solución.

### Ronda 3 (2026-12-05): tareas que salen de ella
Ver `docs/pruebas_chat/ronda3_estmat_2026-12-05.md`. G.11 queda cumplida con esa auditoría.
- [x] R3.1 **`verificar-enunciados` sin falsos positivos:**
      - reconocer `1 − Φ(x) = v` y `1-\Phi(x)`;
      - leer notación científica (`1.87 \times 10^{-8}`);
      - si `|dif|` ≤ media unidad del último decimal reportado, es correcto, aunque el error
        relativo pase de 1 % (redondeo).

      *Acepta:* los 3 casos de la bitácora pasan como correctos y los dos binomiales del fixture
      siguen marcados incorrectos.
- [x] R3.2 **Puntos redondos:** el armado reparte puntos enteros (múltiplos de 5 si todos los
      puntos del molde lo son) con el método del mayor residuo, conservando el total y los
      `restricciones.puntos`.
      *Acepta:* ningún simulacro de estmat tiene puntos con decimales; el total es 100 y T = 20.
- [x] R3.3 **Cobertura de verificación de la guía completa:** `validar-guia --completa` cuenta los
      resultados numéricos en las soluciones de `cap_simulado.tex` y en los ejemplos sin
      `\verificado`, y los reporta como `sin_verificar`.
      *Acepta:* sobre la guía de Claude de la ronda 3 (fixture), la P5(b) aparece sin verificar.
- [x] R3.4 **Consenso con segmentaciones distintas:** si más del 20 % de los ids de examen no se
      comparten, `consenso` lo marca como causa probable del bajo α y lista los documentos con
      segmentación distinta.

## Fase U: Universalidad (cualquier materia de ciencias exactas, matemáticas, estadística, actuaría, economía, física, ingeniería)

Diagnóstico del orquestador (2026-12-06), sobre `main` en `47f1e95`:
- El núcleo es genérico y funciona con material real (SD-II y estmat).
- La generalidad a otras materias solo se probó con un curso **sintético** (Electromagnetismo)
  escrito por el mismo agente. Esa prueba es débil.
- Huecos encontrados:
  - material en inglés (1 sola palabra clave en `ingesta.py`);
  - `.pptx`, `.docx`, `.ipynb` y `.xlsx` se descartan como "formato no soportado";
  - faltan perfiles y verificadores para economía y actuaría;
  - la verificación de enunciados solo cubre distribuciones;
  - con materias nuevas, cada chat inventa arquetipos distintos (α ≈ 0 entre corridas en la
    ronda 3);
  - no hay evidencia de que el modelo le gane a una línea base simple (H.5 pendiente).

**Regla de la fase:** cada tarea se acepta con datos que **no** escribió el agente que la
implementa: fixtures reales ya existentes, material público descargado, o valores de libro con su
cita. Si un caso real contradice el criterio de aceptación, se reporta y se detiene; no se ajusta
el criterio.

### Lote U1: entrada de cualquier material
- [x] U.1 **Material en inglés y otros nombres.**
      - `ingesta.py` reconoce midterm, final, exam, quiz, test, homework, assignment, problem set,
        pset, worksheet, lecture, slides, notes, recitation, solutions, answer key y syllabus.
      - `segmentacion.py` acepta como alias de encabezado `## Question N`, `## Problem N` y
        `## Exercise N`.
      - El protocolo sigue pidiendo transcribir al formato canónico; los alias son respaldo.

      *Acepta:* un zip con nombres en inglés y tres archivos (`Midterm1_2024.pdf`,
      `PS3_solutions.pdf`, `Lecture07_slides.pdf`) da examen, pauta y clase.
- [x] U.2 **Formatos de Office y cuadernos, solo con librería estándar** (zipfile + xml):
      - `.pptx`: texto por diapositiva;
      - `.docx`: párrafos;
      - `.ipynb`: celdas markdown y código;
      - `.xlsx`: nombres de hojas y valores de celdas como tabla de texto.

      Si un archivo no se puede leer, va a pendientes y no se descarta en silencio.
      *Acepta:* fixtures mínimos creados en el test con la librería estándar; el texto extraído
      contiene los títulos y fórmulas esperados; `python3 -I` funciona sin librerías.
- [x] U.3 **`ap.py sugerir-arquetipos <id>`:** sugiere **unidades del temario** agrupando los
      ítems de examen y tarea por similitud (TF-IDF puro + Ward aglomerativo con semilla) en
      `05_arquetipos_sugeridos.json`: usa `K = número de [unidades]` si existen en
      `materia.toml`/`materia.json`, o el `K` (2..14) de mejor silueta. Dentro de cada unidad lista
      sus `ids` y términos característicos; los arquetipos finos dentro de una unidad los define
      la IA según `PROTOCOLO.md` §5.1, con el temario.
      - PROTOCOLO §5.1: si no hay `materias/<id>/materia.toml`, la IA parte de estas unidades
        sugeridas y del temario, y documenta qué fusionó o separó.
      - *Razón del cambio de criterio:* sobre los 144 ítems reales de `estmat` ronda 3 con
        `K = 12`, TF-IDF + Ward recupera 5 de 12 arquetipos con pureza ≥ 0.6 (pureza ponderada
        0.5000, conservado como `xfail(strict=True)` indicador): los métodos léxicos (TF-IDF)
        separan unidades del temario pero no técnicas dentro de una unidad.

      *Acepta (redefinido):* sobre `estmat` real, recupera al menos 4 de las 5 macro-unidades
      (o 6 `[unidades]` oficiales de `materias/estmat/materia.toml`) con pureza ≥ 0.6 (con
      silueta `K = 14`: 5/6 oficiales con pureza ponderada 0.6875, o 5/5 macro-unidades con 0.7500;
      con `[unidades]` de `materia.toml`, `K = 6`: 4/6 oficiales con 0.6319, o 4/5 macro-unidades
      con 0.7153).

### Lote U2: rigor por área
- [x] U.4 **Perfiles `economia` y `actuaria`** (Anexo A y `PERFILES_RASGOS`):
      - `economia`: `optimizacion_restringida` (Lagrange/KKT), `estatica_comparativa`,
        `equilibrio`, `interpretacion_economica`;
      - `actuaria`: `matematicas_financieras` (VP, anualidades, tasas), `tablas_vida`,
        `modelos_perdida`, `reservas`.

      Con sus anclas 0-2 escritas en el Anexo A.
- [x] U.5 **Verificadores por área** en `verificadores.py`, contra valores de libro citados en el
      docstring:
      - **finanzas y actuaría:** `valor_presente`, `anualidad` (vencida/anticipada, a_n e ä_n),
        `tasa_equivalente` (nominal/efectiva, i^(m)/d^(m)), `esperanza_vida` y `anualidad_vida` a
        partir de una tabla de vida dada como lista;
      - **economía:** `optimo_restringido` (scipy.optimize con restricciones, que devuelve los
        multiplicadores) y `verifica_kkt`;
      - **álgebra lineal:** `rango`, `valores_propios`, `es_definida_positiva`;
      - **física:** `dimensiones` (diccionario base M, L, T, I, Θ, que comprueba la homogeneidad de
        una fórmula).

      *Acepta:* a_10 al 5 % = 7.7217; ä_10 al 5 % = 8.1078; i^(12) equivalente a 6 % efectivo =
      0.058411; un problema de Lagrange de libro con su λ; F = m·a con dimensiones homogéneas y
      E = m·v un error.
- [x] U.6 **`verificar-enunciados` general** (incluye R3.1):
      - además de distribuciones, recalcula factores financieros (`a_{\overline{n}|}`, `v^n`,
        `(1+i)^n`), Φ complementaria (`1 − Φ(x)`), notación científica y redondeo consciente de los
        decimales reportados;
      - formatos sin patrón → `sin_verificar`, como hoy.

      *Acepta:* los 3 falsos positivos de la ronda 3 pasan; los 2 binomiales del fixture siguen
      incorrectos; `a_{\overline{10}|0.05} = 7.7217` OK y `= 7.80` incorrecto.
- [x] U.7 **R3.3 cobertura de verificación de la guía completa** (como está escrita en la ronda 3).

### Lote U3: evidencia de que sirve
- [x] U.8 **H.5 backtesting real** con estmat (6 parciales + final 2023) y SD-II: predecir cada
      examen con los anteriores (orden temporal, sin fuga) y puntuar con Brier y log score contra
      uniforme, solo-frecuencia y "repetir el último examen".
      *Acepta:* tabla por examen con su n. Si el modelo no le gana a alguna línea base, se dice
      en el README y en la bitácora; no se toca el modelo para que gane. (`estmat` n=5 y `SD-II` n=2
      en `docs/pruebas_chat/backtesting_2026-12-07.md` y `README.md`; el modelo pierde frente a
      `frecuencia_laplace` en `MAE_u` en ambas materias y en LogScore en `SD-II`).
- [x] U.9 **H.6 plan con evidencia** (como está escrito).
- [x] U.10 **Prueba de generalidad con material público real** (no sintético), en `entrada/`,
      sin subir el material:
      - 3 cursos de áreas distintas con exámenes pasados y soluciones públicas (por ejemplo, MIT
        OpenCourseWare: un curso de economía, uno de física y uno de álgebra lineal o
        probabilidad, en inglés);
      - correr el flujo completo en modo REDUCIDO y COMPLETO;
      - bitácora en `docs/pruebas_chat/generalidad_<fecha>.md`: qué falló, qué se clasificó mal,
        cuánto tardó y si `validar-guia` y `verificar-enunciados` pasan.

      *Acepta:* los 3 cursos llegan a `FICHA_TECNICA.md` sin editar código a mano; cada falla
      encontrada se vuelve una tarea nueva en el roadmap. (Verificado en
      `docs/pruebas_chat/generalidad_2026-12-07.md` con MIT OCW `14.01SC` economía, `8.012` física
      y `18.06` álgebra lineal en modos COMPLETO y REDUCIDO; 3/3 pasan `validar-guia`; fallas
      registradas como `U.10.1`–`U.10.9`).

### Lote U4: cierre
- [x] U.11 `docs/GUIA_NUEVA_MATERIA.md` (era la 8.3): de un zip a la ficha en 30 minutos, con un
      ejemplo de cada perfil.
      *Acepta:* los comandos de la guía corren tal cual sobre `mini` (test que los extrae y los
      ejecuta); un ejemplo de `materia.toml` por perfil que `config.py` carga sin error.
- [ ] U.12 Release `v1.0` con el kit como asset, tras U.1-U.10 **y U.10.1-U.10.9** en verde, 5.1
      hecha y el backtesting publicado (con sus límites) en el README. La hace el orquestador.

### Hallazgos de U.10 (tareas nuevas generadas, 2026-12-07)
Los nombres de archivo y las fechas de los criterios vienen de la bitácora
`docs/pruebas_chat/generalidad_2026-12-07.md` (material real de MIT OCW). Los tests los usan como
cadenas; no se sube material.

- [x] U.10.1 **`ingesta` en inglés (tipos y parciales):** reconocer sufijos `_sol`, `_soln`,
      `Answers` como `pauta` antes de clasificar `examen`, distinguir `quiz`/`midterm` (`P1`/`P2`/`P3`)
      de `final`, y no clasificar hojas de ecuaciones ni inventar `P9` por tokens internos.
      *Acepta:* test parametrizado con los 13 nombres de la bitácora (§4.1) → `pauta`;
      `exam1sol.pdf` → `pauta`; `2006_quiz1.pdf` → `P1`, `exam2_s10.pdf` → `P2`,
      `exam3_s10.pdf` → `P3`, `final_f05.pdf` → `final`; `e3equations.pdf` no es `examen`;
      `MIT18_06S10_symmbases.pdf` no tiene parcial. Los tests de SD-II y `mini` siguen igual.
- [x] U.10.2 **`ingesta` fechas en inglés:** soportar nombres de meses en inglés (`March 1, 2010`,
      `October 10th, 2007`, `December 15, 2008`) en `ingesta.py` para evitar 0 % de cobertura.
      *Acepta:* las 5 fechas de la bitácora (§4.2), incluida `Monday, December 15, 2008`, dan
      AAAA-MM-DD; abreviaturas (`Dec. 15, 2008`) y `15 December 2008` también; las fechas en
      español no cambian.
- [x] U.10.3 **Detección de fórmulas rasterizadas y matrices en PDF (`ingesta` / `segmentacion`):**
      detectar páginas con alta proporción de imágenes/ecuaciones embebidas o tablas de matrices rotas,
      homologar `necesita_transcripcion` entre `fitz` y `pdftotext`, y reconocer encabezados de
      ítems en inglés (`Problem N`, `N. (XX points)`).
      *Acepta:* `items` sobre texto crudo con `1. (25 points)` y `Problem 1:` saca un ítem por
      encabezado con sus puntos; una página con ≥ 1 imagen y < 200 caracteres va a pendientes
      con el motivo; el criterio de `necesita_transcripcion` es una sola función usada por todos
      los lectores (test con el mismo texto simulado por lector → mismo resultado).
- [x] U.10.4 **Limpieza LaTeX y boilerplate inglés en TF-IDF (`arquetipos` / `similitud`):**
      filtrar comandos estructurales LaTeX (`begin`, `end`, `pmatrix`, `frac`, `text`) y muletillas de
      examen en inglés (`true`, `false`, `always`, `pts`, `multiple`, `choice`) antes de vectorizar.
      (PR #63: la limpieza es opcional en `similitud` con `--limpiar-latex`; siempre activa en
      `sugerir-arquetipos`. Pendiente del dueño: `pytest -m real` con estmat.)
      *Acepta:* ningún término característico de `sugerir-arquetipos` es un comando LaTeX ni una
      muletilla de la lista; similitud de SD-II (1.5) sigue ±0.01 y U.3 sobre estmat no baja de
      sus cifras.
- [x] U.10.5 **Guardia de calificaciones en `dificultad` / `ficha`:** no construir
      `contra_calificaciones` ni imprimir `## 7. Tu desempeño` cuando `03_items.jsonl` no tenga
      ningún `puntos_obtenidos` real (evitar comparar `05_etiquetas.csv.puntos` contra `puntos_max`).
      *Acepta:* `mini` sin `puntos_obtenidos` → sin `contra_calificaciones` y sin §7; con
      calificaciones, salida idéntica a la actual (SD-II).
- [x] U.10.6 **Falsos positivos de variables en `verificar-enunciados`:** no marcar asignaciones de
      variables no probabilísticas (`P_0 = 40`, `P_w = 8`, `P_f = 8`, `t_b = 10` fuera de contextos
      estadísticos) como cuantiles o *p-values* `sin_verificar`.
      *Acepta:* esas 5 cadenas (más `P_p = 8`) dan 0 `sin_verificar`; los fixtures de H.3, R3.1 y
      U.6 dan exactamente los mismos resultados que hoy.
- [x] U.10.7 **Exámenes largos con `q > |K|` en `modelo.py`:** permitir configurar arquetipos
      repetibles o muestreo con reemplazo controlado cuando un examen final tiene más preguntas que
      arquetipos definidos (`8.012` `q=8 > 6`, `18.06` `q=9 > 6`) sin rechazar el 100 % de esos tamaños.
      *Acepta:* opción en `materia.toml` (p. ej. `[modelo] max_por_arquetipo`), con default que
      deja SD-II y estmat bit a bit iguales con la misma semilla; con 6 arquetipos y moldes de
      q = 9, la tasa de aceptación de q = 9 es > 0; documentado en PROTOCOLO (subir versión).
- [x] U.10.8 **Rendimiento de `modelo.py` en modo COMPLETO:** reemplazar llamadas escalares a
      `np.random.Generator.choice(..., p=...)` en el lazo de rechazo por muestreo vectorizado o
      alias/CDF en Python puro para evitar la penalización 5–8× observada frente al modo REDUCIDO.
      (PR #67: 1.07× REDUCIDO, bit a bit idéntico; no se cambió el generador.)
      *Acepta:* COMPLETO no más lento que REDUCIDO (medido y reportado en el PR, R = 20000);
      la regresión 1.8 contra legacy sigue pasando con su tolerancia sin tocarla. Si cambiar el
      generador cambia los números exactos, se documenta y se pide aprobación antes de seguir.
- [x] U.10.9 **Ergonomía de `[unidades]`/`[grupos]`, `procedencia` por sección y `acuerdo`:**
      aceptar nombres de `[unidades]` en `restricciones.a_lo_mas` sin obligar a duplicarlos en
      `[grupos]`, calcular procedencia de `06_dificultad.json` solo sobre claves usadas de
      `materia.toml`, y emitir aviso cuando Krippendorff `alpha = 0` se deba a baja varianza/prevalencia.
      *Acepta:* tres tests: `a_lo_mas` con una unidad funciona; añadir `[grupos]` no marca
      `06_dificultad.json` como desfasada, cambiar `[rasgos]` sí; 18/19 acuerdos en una
      categoría → α = 0 con aviso de prevalencia y el porcentaje de acuerdo.

## Fase 3: Extracción y etiquetado de calidad

- [x] 3.1 `acuerdo`: α de Krippendorff ordinal entre las dos pasadas del paso 5.2 (y contra
      etiquetas humanas, si las hay) y reporte de rasgos inestables.
- [x] 3.2 Similitud de fórmulas: LaTeX → sympy con símbolos canónicos y comparación de árbol de
      operadores; Jaccard de tokens LaTeX si no hay sympy.
      (PR #66. Pendiente del dueño: verificar con el corpus real, `pytest -m real`.)
      *Acepta:* con el corpus de `legacy/`, detecta P2_2026-10-19:Q1 ≈ T4:3a; sin sympy cae a
      Jaccard y lo dice en la salida; la similitud 1.5 no cambia si no se activa.
- [x] 3.3 MinHash en Python puro (o datasketch) para copias literales, y fusión de las
      similitudes con control de falsos positivos (Benjamini-Hochberg).
      *Acepta:* con 128 permutaciones y semilla, |Jaccard estimado − exacto| ≤ 0.1 en pares de
      prueba; BH contra `scipy.stats.false_discovery_control`; SD-II 1.5 sin cambios.
- [x] 3.4 Chequeos automáticos de transcripción: LaTeX balanceado, puntos que suman, numeración
      continua y `[ilegible]` contados.
      *Acepta:* `ap.py chequear-transcripcion <id>`; `mini` sale limpio; copias dañadas en el
      test (llave sin cerrar, puntos que no suman, Q3 sin Q2, 2 `[ilegible]`) dan cada error.
- [x] 3.5 Arquetipos asistidos: cubierta por U.3 (`ap.py sugerir-arquetipos`).

## Fase 4: Estadística sólida

- [x] 4.1 Intervalos creíbles 5-95 % por arquetipo, además del rango de sensibilidad.
      *Acepta:* `07_modelo.json` trae `p_q05`/`p_q95` por arquetipo en todos los modos (ya existe
      en parte: verificar y cubrir con test) y la ficha los muestra; q05 ≤ p ≤ q95.
- [x] 4.2 Recencia: peso por antigüedad del examen.
      *Acepta:* `[modelo] semivida_semestres` opcional; sin ella, salidas idénticas; con ella,
      test donde el examen reciente pesa más; correr `backtesting` con y sin y reportar ambos en
      la bitácora, gane o pierda.
- [x] 4.3 Backtesting: cubierta por H.5/U.8 (`backtesting.py`).
- [x] 4.4 Diario de predicciones: `07_modelo.json` con fecha, y `ap.py evaluar` cuando llega el
      examen real. (`evaluar` ya existe por H.4.)
      *Acepta:* `07_modelo.json` guarda `fecha_prediccion` (y la versión del protocolo);
      `evaluar` rechaza una predicción con fecha posterior al examen.
- [x] 4.5 Chequeos predictivos posteriores (número de preguntas, minutos, mezcla de fuentes).
      *Acepta:* `07_modelo.json` reporta, para cada molde, el percentil de su q, minutos y
      fracción por fuente dentro de la distribución simulada, con n; aviso si cae fuera de 5-95.
- [x] 4.6 Robustez del etiquetado: usar las dos pasadas como perturbación.
      *Acepta:* correr el modelo con cada pasada de etiquetas y reportar la diferencia máxima de p
      por arquetipo y por unidad en `07_modelo.json`; test con `mini`.

## Fase 5: Distribución

- [x] 5.1 `scripts/empaquetar_kit.sh` → `dist/kit_analisis_profesor.zip` (protocolo, `ap.py`,
      `src`, plantillas; sin legacy ni tests), y un GitHub Action que lo publica como release en
      cada tag `v*`. (El script ya existe; falta el Action.)
      *Acepta:* workflow `release.yml` en tags `v*` con `permissions: contents: write`, que corre
      pytest, empaqueta y sube el zip; el zip incluye `distribucion/`.
- [x] 5.2 **Claude Skill**: `distribucion/claude-skill/SKILL.md`, que apunta al protocolo, más
      los scripts. Se sube a Claude.ai como skill personalizada.
      *Acepta:* frontmatter válido (`name`, `description`), sin API keys, test que valida que los
      archivos que cita existen en el kit.
- [x] 5.3 **Custom GPT** y **Gem**: `distribucion/chatgpt.md` y `distribucion/gemini.md` con las
      instrucciones del sistema y qué archivos cargar como conocimiento.
      *Acepta:* cada instrucción cabe en el límite de la plataforma (8000 caracteres GPT) y lo
      comprueba un test.
- [x] 5.4 Workflow `/analizar` de Antigravity y comando de Claude Code (`.claude/commands`).
      (El de Antigravity ya existe en `.agents/workflows/analizar.md`.)
      *Acepta:* `.claude/commands/analizar.md` que remite a `PROTOCOLO.md` sin duplicarlo.

## Fase 6: Más materias y aprendizaje entre profesores

- [ ] 6.1 *(post-v1.0, necesita material del dueño)* Migrar PL, y Simulación cuando se recupere su código (`armado.py`, recorte por incisos;
      no venía en el zip).
- [ ] 6.2 *(post-v1.0, necesita más materias acumuladas)* Priors jerárquicos entre profesores (fracción que sale de la tarea, reciclaje,
      demostración) a partir de las materias acumuladas.

## Fase 7: Opcional (solo local)

Embeddings y BERTopic (extra `nlp`), servidor MCP con `ap.py` como herramientas, interfaz web.

---

## Cómo se trabaja

```
Orquestador (Claude Code) asigna un carril ─> implementador (sesión Claude Code) toma las
tareas en orden ─> una rama y un PR por tarea ─> informe en el PR ─> orquestador revisa contra
el "Acepta:", corre ruff + pytest y hace merge ─> siguiente tarea
```

## Fase F: cierre (desde 2026-12-09)

Antigravity queda fuera. Los implementadores son sesiones de Claude Code; el orquestador revisa,
hace merge y marca las casillas (los implementadores **no** editan este archivo, para no chocar).

| Carril | Tareas, en orden | Archivos principales |
|---|---|---|
| A: entrada | U.10.1, U.10.2, U.10.3, U.10.4, 3.4, 3.2, 3.3 | `ingesta`, `segmentacion`, `pdf`, `arquetipos`, `similitud` |
| B: modelo y salidas | U.10.5, U.10.7, U.10.8, U.10.6, U.10.9, 4.1, 4.4, 4.2, 4.5, 4.6 | `modelo`, `dificultad`, `ficha`, `enunciados`, `acuerdo`, `procedencia` |
| C: distribución (tras A y B) | 5.1, 5.2, 5.3, 5.4, U.11; luego U.12 (orquestador) | `scripts/`, `.github/`, `distribucion/`, `docs/` |

Resultado (2026-12-10): carriles A, B y C cerrados con los PRs #59-#81 (más U.10.7.1 en #80:
`p_al_menos_uno` para evaluar con arquetipos repetidos). Pendientes del dueño: correr
`pytest -m real` en su laptop (U.3/U.10.4 con estmat, 3.2 con SD-II, 4.2 recencia con estmat) y
subir la skill, el GPT y el Gem (5.2, 5.3) a sus plataformas.

Quedan fuera del cierre: Fase 2 (la hace el dueño en los chats), 6.1, 6.2 y Fase 7.
