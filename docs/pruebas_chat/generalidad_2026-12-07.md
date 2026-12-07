# Bitácora de prueba de generalidad (U.10) — Material público real MIT OpenCourseWare

- **Fecha:** `2026-12-07`
- **Rama:** `faseU/u10-generalidad` (sin editar archivos de `src/` ni subir material descargado)
- **Modos ejecutados:**
  - **COMPLETO** (`.venv/bin/python ap.py ...`): Python `3.12.13`, `numpy`, `scipy`, `sklearn`, `sympy`, `fitz`, `pdftotext`, `pdflatex`.
  - **REDUCIDO** (`python3 -I -S ap.py ...`): Python `3.14.10`, librería estándar únicamente, `pdftotext` disponible.

---

## 1. Material público usado (en `entrada/`, sin subir al repo)

Los tres cursos provienen de MIT OpenCourseWare bajo licencia **CC BY-NC-SA 4.0** (con archivo `LICENSE_ATTRIBUTION.txt` dentro de cada `.zip` en `entrada/`, nunca subidos al repositorio):

| ID (`trabajo/`) | Curso público real (en inglés) | Perfil usado | Documentos en zip | Ítems tras Paso 2 | Exámenes molde (`n`) | Exploratorio |
|---|---|---|---|---|---|---|
| `u10_econ1401_*` | MIT OCW `14.01SC` *Principles of Microeconomics* (Fall 2011; exámenes 2007 y 2010, tareas 1–5) | `economia` | 19 PDFs + atribución | 48 raíz (82 totales c/ incisos) | 6 (`P1/P2/Final` 2007 y 2010) | `true` (`n < 10`) |
| `u10_phys8012_*` | MIT OCW `8.012` *Physics I: Classical Mechanics* (Fall 2005, 2006, 2008; problem sets 1–9) | `fisica` | 30 PDFs + atribución | 64 raíz | 9 (`P1/Final` 2005; `P1/P2/Final` 2006; `P1/P2/P3/Final` 2008) | `true` (`n < 10`) |
| `u10_alg1806_*` | MIT OCW `18.06` *Linear Algebra* (Spring 2010; 4 exámenes, problem sets 1–10) | `algebra` | 23 PDFs + atribución | 49 raíz | 4 (`P1/P2/P3/Final` 2010) | `true` (`n < 10`) |

---

## 2. Resultado general y cumplimiento del criterio de aceptación

- **¿Llegaron los 3 cursos a `entregables/FICHA_TECNICA.md` sin editar código de `src/` a mano?** **Sí (6 de 6 corridas):** `u10_econ1401_completo`, `u10_econ1401_reducido`, `u10_phys8012_completo`, `u10_phys8012_reducido`, `u10_alg1806_completo` y `u10_alg1806_reducido` generaron toda la cadena (`01_inventario.csv` -> `03_items.jsonl` -> `04_similitud.json` -> `05_arquetipos_sugeridos.json` -> `05_etiquetas.csv` + `05_acuerdo.json` -> `06_dificultad.json` -> `07_modelo.json` -> `08_banco.md` + `08_verificacion.json` -> `simulacros.json` / `SIMULACROS.md` -> `11_plan.json` -> `entregables/FICHA_TECNICA.md` -> `entregables/GUIA_PARCIAL.md`).
- **`ap.py validar-guia`:** **PASA (`VÁLIDA`, `0` IDs inexistentes, 100 % de arquetipos validados)** en los **3 cursos** y en **ambos modos** (`7/7` en `econ1401`, `6/6` en `phys8012`, `6/6` en `alg1806`), después de refrescar `06_dificultad.json` en `econ1401` tras editar `materia.toml`.
- **`ap.py verificar-enunciados`:**
  - En modo **COMPLETO**: devuelve `rc = 0` (`OK`) en los 3 cursos (`0/0 OK`), pero reporta **falsos positivos en `sin_verificar`** cuando enunciados de economía o física usan notación estándar con subíndices de precio o tiempo (`econ1401`: `sin_verificar = 6` por `P_0 = 40`, `P_w = 8`, `P_f = 8`, `P_p = 8`; `phys8012`: `sin_verificar = 1` por `t_b = 10`; `alg1806`: `sin_verificar = 0`).
  - En modo **REDUCIDO** (`python3 -I -S`): falla con `rc = 1` y mensaje explícito `Error: verificar-enunciados requiere scipy instalado`, como era esperado.

---

## 3. Tiempos por paso (COMPLETO vs REDUCIDO)

Todos los tiempos son reloj de pared (`subprocess`, segundos):

| Paso (`ap.py`) | `econ1401` (COMP / RED) | `phys8012` (COMP / RED) | `alg1806` (COMP / RED) | Notas clave |
|---|---|---|---|---|
| `ingesta` | `0.43s` / `0.52s` | `0.52s` / `0.70s` | `0.53s` / `0.75s` | Ambos leen todos los PDFs (`fitz` vs `pdftotext`) |
| `items` | `0.039s` / `0.071s` | `0.054s` / `0.075s` | `0.039s` / `0.075s` | 0 ítems sobre crudo; limpio tras Paso 2 |
| `similitud` | `1.112s` / `0.258s` | `1.322s` / `0.488s` | `1.201s` / `0.269s` | Python puro en REDUCIDO ~3–4× más rápido |
| `sugerir-arquetipos` | `0.052s` / `0.089s` | `0.105s` / `0.103s` | `0.053s` / `0.093s` | Salida JSON idéntica en ambos modos |
| `plantilla-etiquetas` | `0.041s` / `0.076s` | `0.047s` / `0.080s` | `0.051s` / `0.080s` | — |
| `acuerdo` | `0.765s` / `0.917s` | `1.108s` / `1.316s` | `0.587s` / `0.568s` | `n = 29, 52, 19` ítems de examen |
| `dificultad` | `3.520s` / `1.502s` | `2.930s` / `1.828s` | `2.373s` / `1.467s` | ~2× más rápido en REDUCIDO |
| `modelo` (`R=20000`) | `29.087s` / `6.040s` | **`120.313s` / `14.495s`** | `48.843s` / `7.602s` | **NumPy es 4.8–8.3× más lento** por llamadas escalares `rng.choice` en el lazo con rechazo (`tasa_acept`: 74.4 %, 56.1 %, 74.2 %) |
| `verificar` | `0.167s` / `0.234s` | `0.158s` / `0.170s` | `0.137s` / `0.173s` | `econ`: 20+1mn/0; `phys`: 17+1mn/0; `alg`: 17+1mn/0 |
| `armar --sin-pdf` | `0.145s` / `0.112s` | `0.138s` / `0.119s` | `0.170s` / `0.100s` | 5 simulacros generados por curso/modo |
| `plan --dias 10` | `5.658s` / `0.987s` | `17.251s` / `2.388s` | `8.234s` / `1.367s` | Calendario de 10 días con intercalado `[8, 9, 10]` |
| `ficha` | `0.225s` / `0.112s` | `0.179s` / `0.104s` | `0.136s` / `0.107s` | `FICHA_TECNICA.md` generada en los 6 casos |
| `validar-guia` | `0.087s` / `0.089s` | `0.046s` / `0.081s` | `0.052s` / `0.085s` | `valida: true` (0 citas inválidas) en los 6 casos |
| `verificar-enunciados` | `0.736s` / `0.102s (rc=1)` | `0.758s` / `0.082s (rc=1)` | `0.767s` / `0.080s (rc=1)` | En REDUCIDO falla limpiamente por falta de `scipy` |

---

## 4. Qué se clasificó mal, qué falló y fricciones detectadas

Cada hallazgo se dejó tal cual (sin tocar `src/`) y quedó registrado como tarea nueva (`U.10.1`–`U.10.9`) en `docs/ROADMAP.md`:

1. **`ingesta` clasifica soluciones de examen en inglés como `tipo = examen` (`parcial = final`):**
   - Evidencia: de 75 archivos en inventario (`20` econ + `31` phys + `24` alg), **13 archivos de soluciones/pautas** recibieron `tipo = examen` (`MIT14_01SCF11_exam01_sol.pdf`, `exam02_soln.pdf`, `final_soln.pdf`; `2006_final_sol.pdf`, `2006_quiz1_sol.pdf`, `2006_quiz2_sol.pdf`, `final_f05sol.pdf`, `final_sol.pdf`, `quiz3_pract_sol.pdf`; `MIT18_06S10_Final_Answers.pdf`, `exam1_s10_sol.pdf`, `exam2_s10_soln.pdf`, `exam3_s10_soln.pdf`), porque `_REGLAS_TIPO_NOMBRE` en `ingesta.py` busca `solution(s)`/`answer_keys` pero no los sufijos `_sol`, `_soln`, `Answers`.
   - Además `exam1sol.pdf` (`phys8012`) cayó en `tipo = otro`, todos los `quiz1`/`quiz2`/`exam2`/`exam3` cayeron en `parcial = final`, `e3equations.pdf` cayó en `examen/final`, y `MIT18_06S10_symmbases.pdf` inventó `parcial = P9`.
   - **Tarea generada:** `U.10.1`.

2. **`ingesta` extrae `0 / 75` fechas en material en inglés:**
   - Evidencia: los PDFs reales contienen fechas explícitas (`October 10th, 2007`, `March 1, 2010`, `April 7, 2010`, `May 18, 2010`, `Monday, December 15, 2008`), pero `MESES_ES` solo cubre español y todos los registros terminaron con `fecha = ""`, lo que obligó a transcribir fechas manualmente en Paso 1/2.
   - **Tarea generada:** `U.10.2`.

3. **Fórmulas como imágenes rasterizadas, matrices partidas y discrepancia entre lectores PDF (`ingesta` / `segmentacion`):**
   - Evidencia:
     - En `phys8012`, `05quiz1sol.pdf` (391 bytes de cabecera OCW) y `final_f05sol.pdf` (369 bytes) son escaneos sin capa de texto útil; y en `2006_quiz1`, `2006_quiz2`, `2006_final`, `final` (Word->PDF), varias ecuaciones completas ($\vec{F} = -k/r^n \hat{r}$, $\vec{F} = -A r^3 \hat{r}$, $F(x)$) y símbolos griegos (`θ`, `μ`) están insertados como imágenes PNG sin marcarse en el texto extraído.
     - En `alg1806`, `pymupdf` y `pdftotext` parten las matrices por filas/columnas verticales y exigen inspección visual de los PDFs para reconstruir $A, B, C$.
     - Además, `pymupdf` (COMPLETO) y `pdftotext` (REDUCIDO) discreparon en el conteo de `necesita_transcripcion` (`11` vs `10` en `econ1401`; `17` vs `16` en `phys8012`), y `ap.py items` directo sobre `02_texto/` crudo de `ingesta` produce `0 ítems` con numeración inglesa (`1. (25 points)`, `Problem 1:`).
   - **Tarea generada:** `U.10.3`.

4. **TF-IDF de `sugerir-arquetipos` y `similitud` contaminado por macros LaTeX, boilerplate en inglés y citas externas de libro:**
   - Evidencia: sin `[unidades]`, los términos característicos en `sugerir-arquetipos` incluyen tokens de formato (`pmatrix`, `begin`, `end`, `frac`, `text`, `theta`, `omega`, `alpha`, `pts`, `true`, `false`, `always`, `vs`); en `alg1806`, todos los exámenes con matrices `pmatrix` quedaron agrupados en `G03` solo por el entorno LaTeX. En `phys8012`, ~80 % de las tareas citan números externos de *Kleppner & Kolenkow* sin enunciado en el PDF, limitando `similitud` a los problemas autónomos.
   - **Tarea generada:** `U.10.4`.

5. **Falso positivo de `Tu desempeño` en `dificultad.py` / `ficha.py` cuando no hay calificaciones:**
   - Evidencia: aunque los 3 cursos tenían `puntos_obtenidos = None` en el 100 % de `03_items.jsonl`, `06_dificultad.json` activó `contra_calificaciones` (`n = 29` en `econ1401`, `n = 52` en `phys8012`, `n = 19` en `alg1806`) usando `05_etiquetas.csv.puntos` contra `03_items.jsonl.puntos_max`, imprimiendo la sección `## 7. Tu desempeño (si hay calificaciones)` en `FICHA_TECNICA.md` (y en `econ1401` incluso inventó `5` puntos perdidos en `A` y `4` en `B` por diferencias de puntaje de incisos).
   - **Tarea generada:** `U.10.5`.

6. **Falsos positivos de `verificar-enunciados` con variables de economía y física (`P_0, P_w, P_f, P_p, t_b`):**
   - Evidencia: en `econ1401`, `verificar-enunciados` reportó `sin_verificar = 6` al confundir precios (`P_0 = 40`, `P_w = 8`, `P_f = 8`, `P_p = 8`) con *p-values*/probabilidades; en `phys8012` reportó `sin_verificar = 1` al confundir el tiempo de combustión `t_b = 10` con un cuantil $t$ de Student.
   - **Tarea generada:** `U.10.6`.

7. **Modelo bayesiano (`modelo.py`): sorteos con `q > |K|` son rechazados al 100 % y `numpy` resulta 5–8× más lento que Python puro:**
   - Evidencia: en `phys8012` (6 arquetipos, finales de 7–8 preguntas) y `alg1806` (6 arquetipos, final de 9 preguntas), `_intentar_examen_bajo_theta` sortea arquetipos estrictamente sin reemplazo; todo sorteo con `q > |K|` falla tras 100 intentos internos (`tasa_aceptacion = 56.1 %` en `phys8012` y `74.2 %` en `alg1806`), sub-muestreando exámenes finales largos o abortando si todos tienen `q > |K|`. Además, el muestreo escalar con `np.random.Generator.choice` tomó `120.3s` vs `14.5s` en Python puro (8.3× más lento).
   - **Tareas generadas:** `U.10.7` (reemplazo/arquetipos múltiples en exámenes finales largos) y `U.10.8` (rendimiento de `modelo.py` con NumPy).

8. **Ergonomía de `materia.toml` / `procedencia` / `acuerdo`:**
   - Evidencia:
     - `restricciones.a_lo_mas` falló inicialmente en `econ1401` con `ValueError: Grupo desconocido: 'poder_mercado'` porque no reconoce nombres de `[unidades]` si no se duplican en `[grupos]`; y al añadir `[grupos]` a `materia.toml`, `procedencia` marcó `06_dificultad.json` como *desfasada* e invalidó `validar-guia` aunque `[grupos]` no afecta dificultad.
     - En `alg1806`, `acuerdo` reportó `nivel: alpha = 0.000` (`inestable`) con `18/19` acuerdos (`94.7 %`) por la paradoja de prevalencia de Krippendorff cuando casi todas las etiquetas caen en una categoría.
   - **Tarea generada:** `U.10.9`.
