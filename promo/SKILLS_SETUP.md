# Studio Setup — SkillForge AI Motion Graphics + Anti-Slop Skills + ElevenLabs MCP

Este directorio en tu Escritorio (`C:\Users\User\Desktop\odoo_ai_skillforge_promo`) reúne el pipeline completo de producción audiovisual programática **estilo Apple Keynote / Odoo 20 Enterprise**, eliminando cualquier rastro de *AI slop* tanto en diseño visual como en guión y locución.

## 1. Skills SOTA integradas en este pipeline

| Rol en Producción | Skill Aplicada | Qué garantiza |
|---|---|---|
| **Dirección Visual Anti-Slop** | `frontend-design-deslop` | Sistema de tokens OKLCH 60-30-10 (`DESIGN.md`), tipografía `Plus Jakarta Sans` + `DM Sans` + `JetBrains Mono` (cero Inter/Space Grotesk/neones/gradientes morados/emojis). |
| **Guionista de Conversión** | `copywriting` | Arco narrativo Problema Real → Prueba → Compilación → Escala, regla de 3 preguntas (visualizable, falsable, imposible de copiar por un competidor). |
| **Editor Anti-AI-Tells** | `copy-editing` | Seven Sweeps + lista negra completa de muletillas IA (0 "No es X, es Y", 0 listas de 3 negaciones, 0 adjetivos vacíos). |
| **Producción Programática** | `video` + **HyperFrames (`v0.10.81`)** | Composición HTML/CSS/GSAP determinista frame a frame (`index.html`), validación con `hyperframes check`, captura de frames con `hyperframes snapshot` y render `MP4` 1080p. |
| **Locución de Estudio** | **ElevenLabs MCP** (`uvx elevenlabs-mcp`) | Voz ejecutiva española en `eleven_multilingual_v2` sincronizada por escena y normalizada a `-14 LUFS`. |

## 2. Cómo activar ElevenLabs MCP (1 paso)

1. Copia el bloque de `mcp_elevenlabs_setup.json` en tu configuración MCP de Antigravity/Claude (sustituyendo `REEMPLAZA_CON_TU_CLAVE_ELEVENLABS` por tu clave de ElevenLabs).
2. O ejecútalo directamente desde terminal:
   ```powershell
   $env:ELEVENLABS_API_KEY="tu_clave_aqui"
   python voiceover\generate_elevenlabs_vo.py
   ```
   Esto genera los 6 clips de locución en `assets/audio/`, los ensambla con las pausas exactas del guión en `assets/audio/voiceover_master.mp3` y los integra automáticamente en el `<audio>` del tráiler HyperFrames.

## 3. Comandos rápidos del estudio

```powershell
# Previsualizar en vivo en el navegador
npx.cmd hyperframes preview

# Validar lint, layout y tiempos sin solapes
npx.cmd hyperframes check

# Renderizar el MP4 final 1920x1080 @ 30fps
npx.cmd hyperframes render -o dist\skillforge_odoo20_trailer.mp4
```
