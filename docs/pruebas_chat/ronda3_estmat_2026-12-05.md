# Ronda 3: Estadística Matemática, final (kit v0.9-fase-g), Claude chat contra Gemini (modo tarea)

Mismo prompt y mismo material, más dos datos nuevos del usuario: un **final muestra de 2023** y
la regla de **formulario hecho a mano**. Auditoría del orquestador (2026-12-05) sobre `main`
(`428700b`).

## Reproducibilidad y validación
| | Claude | Gemini |
|---|---|---|
| Cifras recalculadas con `main` | 1231 de 1231 idénticas | 1684 de 1698 (14 percentiles desfasados) |
| `validar-guia --completa` (carpetas originales) | VÁLIDA, 14 de 14 `\verificado` | VÁLIDA, 16 de 16 `\verificado` |
| Banco | 36 (33 automáticos + 3 manuales) | 42 (37 + 5) |
| Restricciones (teoría, 1-2 de contraste, total 100) | 5 de 5 | 5 de 5 |
| Guía completa | 27 páginas, cajas idénticas a la plantilla | 54 páginas, más completa; cajas sin barra de color |

## Errores encontrados
- **Claude, examen simulado P5(b):** escribe "potencia = 1 − Φ(k − 1) = Φ(0.3551) = 0.6388". Lo
  correcto es 1 − Φ(0.6449) = **0.2595**. No tenía bloque de verificación (protocolo v9 §11.2).
- **`verificar-enunciados`, 3 falsos positivos:**
  - `1 − Φ(5.5023) ≈ 1.87 × 10⁻⁸` y `1 − Φ(1.8985) = 0.0288`: el parser no entiende "1 −" ni la
    notación científica;
  - `P(χ²₈₀ ≤ 40) = 0.0001`: es el redondeo correcto de 0.000053, pero el criterio relativo no
    considera los decimales reportados.
- **Puntos poco naturales en los simulacros** (15.65, 7.11, 5.05), por el reescalamiento de G.3.

## Por qué las corridas discrepan (α de Krippendorff: fuente −0.07, nivel 0.05; mismo arquetipo en 15 de 32)
No es el modelo, es el criterio de cada IA:
1. Claude partió la Parte I en preguntas separadas (60 preguntas de examen contra 38).
2. Claude reclasificó los Bloques de ejercicios como no examinables y marcó 43 de 60 preguntas
   como "nueva por prudencia". Gemini marcó 4 de 38.
3. Ids distintos para el mismo examen (`FINAL_muestra_2023` contra `Final_2023`).

El protocolo v9 fija las tres cosas: nombre canónico de examen, Parte I como una pregunta, los
problemarios son tarea, y la regla de `nivel` sin sesgo "por prudencia".

## El final muestra cambia la calibración
- Dificultad total del final 2023: 24.6 (Claude) y 25.7 (Gemini), contra medianas de los
  parciales de 17.0 y 20.6. Pesa entre 1.25 y 1.45 veces un parcial.
- Ninguna corrida lo usó como molde, porque `materias/estmat/materia.toml` solo listaba parciales.
- El orquestador lo agregó (`molde = ["Final_2023", ...]`) y recalculó la corrida de Gemini:
  - contraste sube a **1.46** preguntas esperadas;
  - la meta de dificultad pasa de 21.1 a 21.7;
  - queda la segunda predicción congelada, `predicciones/estmat/final_2026-12-05.json` (la del
    2026-12-01 se conserva sin cambios).

## Formulario a mano
No hay exámenes de este profe con y sin formulario, así que su efecto **no se puede estimar** con
datos. No se ajustan probabilidades por eso. Lo que sí se hizo: calibrar con el final (más
pesado). La guía completa trae un capítulo de formulario que sirve de base para el formulario
propio.
