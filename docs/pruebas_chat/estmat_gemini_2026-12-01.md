# Estadística Matemática: Gemini (modo tarea) contra Claude (Opus 5.5), mismo material

Auditoría del orquestador (2026-12-01). Las dos corridas usan protocolo v7, modo completo y los
mismos 4 zips.

## ¿Dio Gemini las métricas que tenía que dar?

Sí. Las cifras son reales:
- **Reproducibilidad con `main`:**
  - `04_similitud.json`: 452 de 452 idénticas.
  - `07_modelo.json`: 153 de 153 idénticas.
  - `06_dificultad.json`: 743 de 765. Las 22 distintas son percentiles desfasados porque editó
    etiquetas después de correr `dificultad`, igual que en la ronda 2 (tarea 2.10).
- **Tablas estadísticas en los enunciados:** 28 de 28 cuantiles t, χ², F, z y Φ correctos contra
  scipy.
- **Probabilidades dadas en los enunciados:**
  - Binomial(10, 0.5), Poisson y χ²₁₀: correctas.
  - Clopper-Pearson del Simulacro 4-P1: los límites exactos son (0.2113, 0.6133). El enunciado
    dice (0.2105, 0.6138), que da colas de 0.0244 y 0.0247 en vez de 0.025. Error pequeño, pero
    es justo el tipo de número que debe calcular un script (tarea H.3).
- **Soluciones revisadas a mano (4):** exponencial reflejada (MM, EMV, ECM 2/n² contra 1/n²),
  Rao-Blackwell de e^{2θ} con varianza e^{4θ}(e^{4/n}−1) > CICR, Neyman-Pearson con tabla
  discreta y LRT de Pareto con Wilks 3.78 frente a la χ²₁₂ exacta. Todas correctas.

## Comparación entre corridas

| Aspecto | Claude | Gemini |
|---|---|---|
| Arquetipos | 12 (contraste partido en 4) | 8 (contraste en 2) |
| Ítems | 254 | 264 |
| Banco | 44 (37 automáticos + 7 manuales) | 39 (30 + 9) |
| Examen contra tarea (global) | +0.69, IC [0.31, 1.09], p = 0.0026 | +0.68, IC [0.19, 1.18], p = 0.007 |
| Por pares | 0.01, no concluyente | +0.22, no concluyente |
| Reciclaje principal | exponencial desplazada, Gumbel, N(θ,1)+RB, dos muestras | los mismos cuatro |
| Anuncio del profe (teoría + contraste) | Lo forzó a mano en 3 huecos y lo declaró | No lo forzó: Parte I en 3 de 5 simulacros; contraste en 5 de 5 por azar del sorteo |
| Puntos | Reescritos a mano | 20/16 en `materia.toml` (sin reescritura) |
| Fecha del examen | No la inventó (días relativos) | Fijó 2026-12-10 como supuesto: declarado, pero inventado |
| Guía | 10 KB, directa | 24 KB, exhaustiva y con algunas exageraciones ("reproduce exactamente") |

### ¿Deben salir iguales?

**No en la p de cada arquetipo**, porque depende de cómo se parte el temario. Con 8 tipos, cada
uno se lleva más probabilidad que con 12. **Sí en las conclusiones y en las preguntas esperadas
por unidad del temario**:

| Unidad | Claude | Gemini | Diferencia |
|---|---|---|---|
| Muestreo y suficiencia | 0.94 | 0.91 | 0.03 |
| Estimación puntual | 0.93 | 0.89 | 0.05 |
| Contraste de hipótesis | 1.29 | 1.33 | 0.04 |
| Teoría | 0.51 | 0.70 | 0.20 |
| CICR / Rao-Blackwell | 0.52 | 0.73 | 0.22 |
| Intervalos | 0.94 | 1.43 | 0.49 |

Las tres primeras unidades coinciden. Las diferencias en teoría, CICR e intervalos vienen de
dónde clasificó cada IA las preguntas mixtas y de que Gemini fijó 6 preguntas (Claude: 5 o 6).
Esa dispersión **es incertidumbre de etiquetado** y debe reportarse junto con el intervalo del
modelo (tarea H.2).

## Veredicto
- Las dos son aptas y rigurosas en matemáticas.
- **Claude** siguió mejor el espíritu del protocolo: respetó y declaró los anuncios del profe, no
  inventó fechas y la guía es concisa.
- **Gemini** fue más exhaustivo con el material y codificó los puntos sin trucos, pero inventó la
  fecha, no garantizó la Parte I y se extiende de más.
- **Lo óptimo es correr las dos y consolidar** (tarea H.2). La predicción consolidada quedó
  congelada en `predicciones/estmat/final_2026-12-01.json`.
