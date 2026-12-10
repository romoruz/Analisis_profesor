# Diario de predicciones

Cada archivo es una predicción **congelada antes del examen real**. No se edita después. Es la
única validación del sistema que no se puede maquillar (`docs/METODOLOGIA_ESTADISTICA.md` §5).

Cuando llega el examen real:
1. Se transcribe y se etiqueta con los mismos arquetipos y unidades.
2. Se registra en `<materia>/evaluacion_<examen>.json`.
3. Se puntúa: Brier por arquetipo y por unidad (presencia sí/no), error absoluto en el número de
   preguntas por unidad, y cuántas de las afirmaciones verificables se cumplieron.

Cada predicción es un `07_modelo.json` (o un archivo equivalente) con `fecha_prediccion` (o
`fecha_emision`) en formato AAAA-MM-DD; `ap.py evaluar` **rechaza** una predicción fechada
después del examen y avisa si no trae fecha. `ap.py modelo <id> --fecha AAAA-MM-DD` fija la
fecha (por defecto, hoy).

Con pocos exámenes, un solo resultado no prueba nada. El diario sirve porque se acumula entre
materias y semestres.
