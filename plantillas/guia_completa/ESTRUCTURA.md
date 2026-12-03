# Guía completa del temario: estructura y reglas (PROTOCOLO §11)

Modelo de referencia: una guía tipo libro, de unas 60 a 100 páginas para un temario de 4 a 7
capítulos.

## Archivos

```
trabajo/<id>/entregables/guia_completa/
  guia.tex            copia de plantillas/guia_completa/guia.tex con la portada llena
  cap_01.tex ...      un archivo por capítulo del temario
  cap_estrategia.tex  capítulo de estrategia
  cap_simulado.tex    examen final simulado y soluciones
  formulario.tex      apéndice
trabajo/<id>/10_verificacion_guia.md   bloques de verificación (formato de 08_banco.md)
```

## Capítulo 0 (obligatorio)
1. Cómo usar la guía (la leyenda de cajas ya viene en la plantilla).
2. **Ficha técnica**: el contenido de `FICHA_TECNICA.md` en tablas, sin cambiar cifras.
3. Cómo es el examen: duración, puntos, componentes (teoría, planteamiento, cálculo), reglas de
   la portada del examen.
4. Mapa del curso: un diagrama (TikZ) o una lista de cómo se conectan los capítulos.
5. Caja de herramientas: lo de cursos previos que se usa (integrales, series, álgebra lineal...).

## Cada sección de un capítulo, en este orden
`intuicion` → `definicion` → `resultado` (con hipótesis) → `procedimiento` → `ejemplo`
(primero los de examen, con su fuente) → `enelexamen{p}{ids}` → `error` → `conexion`.

- `enelexamen` lleva **la p de la ficha** del arquetipo correspondiente y sus ids de evidencia.
  Si el tema no tiene arquetipo, pon "p = n/d" y explica por qué.
- Cada `ejemplo` con resultado calculable tiene su bloque en `10_verificacion_guia.md` y el
  `\verificado` solo se pone si el bloque pasó `ap.py verificar --archivo 10_verificacion_guia.md`.
- Al final del capítulo: "Ejercicios del capítulo N", con 5 a 10 ejercicios y la solución breve
  de cada uno.

## Capítulo de estrategia
Protocolo para cualquier problema; diccionario "si ves… → piensa en…"; mapa de decisión
("¿qué me piden?"); checklist de lo que más se olvida; errores que más puntos cuestan; atajos;
teoría V/F y completar (si el profe pone Parte I); plan de estudio de los últimos días (sale del
plan de cobertura de la ficha).

## Examen simulado
Con el formato exacto de la ficha (partes, número de preguntas, puntos y minutos). Las soluciones
van en una sección aparte, al final del capítulo.

## Lista de control antes de entregar
- [ ] Compila sin errores (o se entrega el .tex y se dice por qué no hay PDF).
- [ ] Ningún tema fuera del material; cada ejemplo con fuente.
- [ ] Todas las cajas `enelexamen` con p de la ficha y ids que existen (`ap.py validar-guia`).
- [ ] Verificación: N automáticos OK, M manuales releídos (anotarlo en la ficha de ejecución).
- [ ] Notación y parametrizaciones del curso declaradas en la portada.
