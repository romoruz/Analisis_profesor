# distribucion/

Archivos para publicar el kit en cada plataforma. Van dentro de `kit_analisis_profesor.zip`
(ver `scripts/empaquetar_kit.sh`) y los publica `.github/workflows/release.yml` al subir un tag
`v*`.

| Archivo | Plataforma | Qué se hace con él |
|---|---|---|
| `claude-skill/SKILL.md` | Claude.ai (skill personalizada) | Se sube junto con el kit |
| `chatgpt.md` | Custom GPT | Instrucciones del sistema + archivos de conocimiento |
| `gemini.md` | Gem de Gemini | Instrucciones del sistema + archivos de conocimiento |

Ninguno contiene API keys: el juicio lo pone la IA del chat siguiendo `PROTOCOLO.md`.
