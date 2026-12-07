# Bitácora de backtesting sin fuga (U.8 / H.5, 2026-12-07)

Evaluación retrospectiva estrictamente temporal del modelo bayesiano Dirichlet-multinomial
(`ap.py backtesting`) sobre dos materias con etiquetas reales, sin modificar `modelo.py`.

## 1. Datos y diseño sin fuga

- **`estmat` (`entrada/estmat_backtesting`, copia local de `~/Descargas/trabajo/estmat`):**
  corrida de Gemini de la ronda 3 con **7 exámenes** fechados (`P1_2022` `2022-10-08`, `P1_2023`
  `2023-10-08`, `Final_2023` `2023-12-05`, `P1_2025` `2025-10-08`, `P2_2025` `2025-11-15`,
  `P1_2026` `2026-10-08`, `P2_2026` `2026-11-20`), $K = 12$ arquetipos (`A..K, T`), 6 unidades y
  $N_{\text{esp}} = 5.4$ preguntas esperadas en `[formato]`. Evaluados desde el tercero:
  **`n = 5` exámenes objetivo** (`exploratorio: true`, $n < 10$).
- **`SD-II` (`entrada/sd2_backtesting`, `legacy/.../sistemas_dinamicos_ii/rasgos_dificultad.csv`
  convertido con `convertir_legacy_csv` + `materias/sd2/materia.toml`):** **4 exámenes**
  (`P2_2020-04-29`, `P1_2026-03-04`, `P2_2026-05-04`, `P2_2026-10-19`), $K = 10$ arquetipos
  (`A..J`), 7 unidades y $N_{\text{esp}} = 4.0$. Evaluados desde el tercero: **`n = 2` exámenes
  objetivo** (`exploratorio: true`, $n < 10$). Nota de datos reales sin alterar:
  `P1_2026-03-04` tiene `0/4` preguntas en el alcance de Parcial 3 (`arq = '-'`), y
  `P2_2026-10-19` solo tiene `1/4` (`D`, con `3/4` en `'-'`).

**Supuestos declarados:**
1. **Tareas y notas completas:** en todos los cortes temporales se conservan completos los ítems
   de tarea, notas y clase, porque `PROTOCOLO.md` asume que los problemarios se repiten entre
   semestres. En contraste, **ningún examen objetivo ni examen posterior** entra a `molde`,
   `pi_molde`, `beta_dem`, `niveles`, rotación ni `similitud` (de `04_similitud.json` solo se usa
   `tareas_entre_si`).
2. **Restricciones del final (`estmat`):** en la corrida principal, las `[restricciones]` de
   `materia.toml` (`obligatorios = ["T"]`, `al_menos_uno_de = [["H","I","J","K"]]`, configuradas
   para `objetivo.parcial = "final"`) solo se aplican al examen objetivo cuyo parcial coincide
   (`Final_2023`), para no filtrar requisitos del final de 2026 hacia parciales previos
   `P1`/`P2`. Se reporta aparte la sensibilidad con `--restricciones-siempre`.
3. **Métricas (menor = mejor en las tres) y recorte:**
   - **Brier de presencia por arquetipo** (Brier, 1950): $\frac{1}{K}\sum_{k=1}^K (p_k - y_k)^2$.
   - **Log score binario** (entropía cruzada promedio con recorte $\varepsilon = 10^{-3}$ en
     $[10^{-3}, 1 - 10^{-3}]$; Good, 1952; Gneiting & Raftery, 2007):
     $-\frac{1}{K}\sum_{k=1}^K [y_k\ln \tilde{p}_k + (1-y_k)\ln(1-\tilde{p}_k)]$.
   - **MAE de preguntas por unidad:** $\frac{1}{|U|}\sum_{u \in U} |\mathbb{E}[N_u] - N_{u,\text{obs}}|$.
4. **Líneas base (sin fuga, solo exámenes anteriores):** `uniforme` ($p_k = \min(1, N_{\text{esp}}/K)$),
   `frecuencia_laplace` ($\hat{\theta}_k = (c_k + 1)/(T_{\text{prev}} + K)$,
   $p_k = \min(1, N_{\text{esp}}\hat{\theta}_k)$) y `ultimo_examen` ($p_k = \mathbf{1}\{c_k^{\text{ult}} > 0\}$).

Ejecución reproducible: `semilla = 2026`, `R = 10_000`, `R_rejilla = 2_000`, `bootstrap_bca` sobre
exámenes objetivo (`n_remuestras = 10_000`, IC 95 %).

---

## 2. Resultados en `estmat` (`n = 5` exámenes objetivo, `exploratorio`)

### Por examen (`ap.py backtesting estmat_backtesting --raiz entrada`)

| Examen objetivo | Fecha | Parcial | $n_{\text{prev}}$ | $n_{\text{q}}$ ($n_{\text{alc}}$) | Brier Mod / Unif / Lap / Últ | LogScore Mod / Unif / Lap / Últ | MAE_u Mod / Unif / Lap / Últ |
|---|---|---|---|---|---|---|---|
| `Final_2023` | 2023-12-05 | `final` | 2 | 6 (6) | **0.2215** / 0.2442 / 0.3016 / 0.5000 | **0.6165** / 0.6815 / 1.1854 / 3.4544 | **0.9352** / 1.0000 / 1.0391 / 1.5000 |
| `P1_2025` | 2025-10-08 | `P1` | 3 | 5 (5) | 0.1745 / 0.2358 / **0.0860** / 0.4167 | 0.5374 / 0.6647 / **0.3166** / 2.8788 | 0.7428 / 0.8333 / **0.5931** / 1.1667 |
| `P2_2025` | 2025-11-15 | `P2` | 4 | 5 (5) | **0.2283** / 0.2358 / 0.2728 / 0.3333 | **0.6480** / 0.6647 / 0.8256 / 2.3033 | 1.0907 / 1.1333 / 1.0294 / **1.0000** |
| `P1_2026` | 2026-10-08 | `P1` | 5 | 5 (5) | **0.2238** / 0.2442 / 0.2779 / 0.5833 | **0.6391** / 0.6815 / 1.1683 / 4.0299 | 0.9197 / 0.9833 / **0.9026** / 1.3333 |
| `P2_2026` | 2026-11-20 | `P2` | 6 | 6 (6) | **0.2416** / 0.2442 / 0.2503 / 0.6667 | **0.6746** / 0.6815 / 0.6937 / 4.6055 | 0.9070 / 0.9667 / **0.7545** / 1.5000 |

### Promedio (`n = 5`, `exploratorio: true`) con IC 95 % bootstrap BCa

| Predictor | Brier [IC 95 %] | LogScore [IC 95 %] | MAE_u [IC 95 %] | Error abs. total unidades [IC 95 %] |
|---|---|---|---|---|
| **Modelo** | **0.2179** [0.1879, 0.2323] | **0.6231** [0.5690, 0.6533] | 0.9191 [0.8167, 1.0206] | 5.5144 [4.8848, 6.1184] |
| **Uniforme ($N/K$)** | 0.2408 [0.2375, 0.2442] | 0.6748 [0.6681, 0.6815] | 0.9833 [0.8966, 1.0733] | 5.9000 [5.3800, 6.4400] |
| **Frecuencia Laplace** | 0.2377 [0.1234, 0.2809] | 0.8379 [0.5202, 1.0997] | **0.8637** [0.6873, 0.9826] | **5.1825** [4.1237, 5.9070] |
| **Último examen** | 0.5000 [0.4000, 0.6000] | 3.4544 [2.7637, 4.1451] | 1.3000 [1.1000, 1.4667] | 7.8000 [6.6000, 8.6000] |

**Sensibilidad (`--restricciones-siempre` en `estmat`, aplicando `[restricciones]` del final a P1/P2):**
`Brier = 0.2031` [0.1637, 0.2190], `LogScore = 0.5804` [0.4976, 0.6136],
`MAE_u = 0.8533` [0.7354, 0.9407]. Se excluye del resultado principal por usar una restricción
anunciada para el final (`al_menos_uno_de contraste`) sobre parciales `P1`/`P2` previos.

---

## 3. Resultados en `SD-II` (`n = 2` exámenes objetivo, `exploratorio`)

### Por examen (`ap.py backtesting sd2_backtesting --raiz entrada`)

| Examen objetivo | Fecha | Parcial | $n_{\text{prev}}$ | $n_{\text{q}}$ ($n_{\text{alc}}$) | Brier Mod / Unif / Lap / Últ | LogScore Mod / Unif / Lap / Últ | MAE_u Mod / Unif / Lap / Últ |
|---|---|---|---|---|---|---|---|
| `P2_2026-05-04` | 2026-05-04 | `P2` | 2 | 4 (4) | 0.1960 / 0.2400 / **0.1796** / 0.4000 | 0.5841 / 0.6730 / **0.5461** / 2.7637 | 0.3731 / 0.4000 / **0.3673** / 0.5714 |
| `P2_2026-10-19` | 2026-10-19 | `P2` | 3 | 4 (1) | 0.1883 / **0.1800** / 0.2086 / 0.3000 | 0.5639 / **0.5514** / 0.5951 / 2.0730 | 0.5989 / 0.6000 / 0.5873 / **0.4286** |

### Promedio (`n = 2`, `exploratorio: true`) con IC 95 % bootstrap BCa

| Predictor | Brier [IC 95 %] | LogScore [IC 95 %] | MAE_u [IC 95 %] | Error abs. total unidades [IC 95 %] |
|---|---|---|---|---|
| **Modelo** | **0.1922** [0.1883, 0.1960] | 0.5740 [0.5639, 0.5841] | 0.4860 [0.3731, 0.5989] | 3.4020 [2.6120, 4.1920] |
| **Uniforme ($N/K$)** | 0.2100 [0.1800, 0.2400] | 0.6122 [0.5514, 0.6730] | 0.5000 [0.4000, 0.6000] | 3.5000 [2.8000, 4.2000] |
| **Frecuencia Laplace** | 0.1941 [0.1796, 0.2086] | **0.5706** [0.5461, 0.5951] | **0.4773** [0.3673, 0.5873] | **3.3413** [2.5714, 4.1111] |
| **Último examen** | 0.3500 [0.3000, 0.4000] | 2.4184 [2.0730, 2.7637] | 0.5000 [0.4286, 0.5714] | 3.5000 [3.0000, 4.0000] |

---

## 4. Dónde NO gana el modelo (hallazgos sin maquillar)

1. **Contra `frecuencia_laplace` en `MAE_u` en ambas materias:**
   - En `estmat` ($n = 5$), `frecuencia_laplace` logra mejor error por unidad (`0.8637` vs `0.9191`,
     diferencia `-0.0553`, IC `[-0.1320, 0.0467]`). Además, en `P1_2025` gana al modelo en las tres
     métricas (`Brier 0.0860` vs `0.1745`).
   - En `SD-II` ($n = 2$), `frecuencia_laplace` le gana al modelo en promedio tanto en **LogScore**
     (`0.5706` vs `0.5740`, diferencia `-0.0034`) como en **`MAE_u`** (`0.4773` vs `0.4860`,
     diferencia `-0.0087`), y domina las tres métricas en `P2_2026-05-04`.
2. **Contra `uniforme` en `SD-II` (`P2_2026-10-19`):** cuando `3/4` preguntas del examen están
   fuera del catálogo de arquetipos `A..J` (`n_alc = 1`), `uniforme` obtiene mejor **Brier**
   (`0.1800` vs `0.1883`) y mejor **LogScore** (`0.5514` vs `0.5639`).
3. **Qué sí gana:** en ambas materias el modelo supera ampliamente a `ultimo_examen` en Brier y
   LogScore (y evita la penalización extrema de asignar probabilidad $0$ a arquetipos ausentes en
   el examen anterior), y en `estmat` supera a `uniforme` y `frecuencia_laplace` en Brier y LogScore
   promedio (aunque con IC de diferencia que cruza $0$ frente a `frecuencia_laplace` con $n = 5$).
4. **Limitación estructural detectada (no corregida en esta tarea):** en evaluación cruzada entre
   parciales distintos (`P1` vs `P2` vs `final`), mezclar todos los exámenes previos como `molde`
   y usar tareas de todos los parciales diluye la señal específica del parcial objetivo; además con
   $n = 2$ y $n = 5$ toda comparación sigue siendo **exploratoria** ($n < 10$).
