---
name: analisis-profesor
description: Analiza el material de un profesor (exámenes pasados, tareas, problemarios, láminas en un .zip) de una materia cuantitativa o científica y entrega 5 simulacros del próximo parcial, una ficha técnica y una guía de estudio con los temas más probables. Úsalo cuando el usuario suba un zip de material de curso y pida simulacros, predicción del parcial o una guía de estudio.
---

# Análisis de profesor

Esta skill convierte un `.zip` con el material de una materia (exámenes pasados, tareas,
problemarios, talleres, láminas o apuntes) en **5 simulacros del próximo parcial, una ficha
técnica y una guía de estudio**. No usa APIs externas ni llaves: tú haces el juicio (leer,
transcribir, clasificar, redactar) y los scripts del kit hacen las cuentas.

## Qué necesitas

- El kit `kit_analisis_profesor.zip` (viene en el release del repositorio, o se genera con
  `scripts/empaquetar_kit.sh`). Descomprímelo: trae `PROTOCOLO.md`, `ap.py`, `src/`,
  `plantillas/` y `materias/`.
- El `.zip` con el material de la materia, que sube el usuario.

Si el usuario no subió el kit, pídele que lo suba, o descárgalo de
`https://github.com/romoruz/Analisis_profesor/archive/refs/heads/main.zip` si tienes internet.

## Cómo trabajar

1. Lee `PROTOCOLO.md` completo y síguelo paso a paso: es el manual, esta skill no lo duplica.
2. Ejecuta `python ap.py diagnostico` para saber el modo (completo, reducido o sin código). Los
   pasos marcados `[script]` en el protocolo se ejecutan con `python ap.py <comando> <id>`; en
   modo sin código sigue el Anexo C del protocolo y dilo desde tu primer mensaje.
3. Haz las preguntas del paso 0.3 en un solo mensaje (materia, parcial que viene y temas). Si el
   usuario dijo "hazlo todo", no preguntes y anota los supuestos en `supuestos.md`.
4. Si la materia ya tiene configuración en `materias/<id>/materia.toml`, úsala; si no, parte de
   `materias/_plantilla/materia.toml`.
5. Entrega los archivos de `trabajo/<id>/entregables/` (`FICHA_TECNICA.md`, `GUIA_PARCIAL.md`,
   `SIMULACROS.md`, `SOLUCIONES.md`) y el zip de `trabajo/`.

## Reglas que no se negocian

- Usa solo los archivos que el usuario te dio en esta conversación; no uses tu memoria ni otras
  conversaciones.
- No presentes cifras como si vinieran de los scripts si no los corriste.
- No inventes fechas, preguntas ni calificaciones: lo que no esté en el zip es un supuesto.
- Cada afirmación sobre el profesor en la guía cita ids de `03_items.jsonl` como evidencia.
