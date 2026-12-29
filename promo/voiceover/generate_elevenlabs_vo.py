"""Generate studio Spanish Apple-Keynote narration for SkillForge AI via ElevenLabs API.

Matches the exact 6-scene HyperFrames timeline (60.0s total) in index.html.
Requires ELEVENLABS_API_KEY in environment (or run through ElevenLabs MCP: uvx elevenlabs-mcp).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

SCENES = [
    (
        "scene_01_opener",
        0.4,
        "Tu equipo corrige errores cada día en Odoo. SkillForge AI convierte esas correcciones en habilidades verificadas que protegen tu margen.",
    ),
    (
        "scene_02_leak",
        8.9,
        "En una auditoría real de setecientos ochenta y seis pedidos en Odoo, detectamos mil ochenta y tres líneas con descuentos por encima del quince por ciento. Treinta y cuatro mil setecientos dieciocho euros de margen expuesto.",
    ),
    (
        "scene_03_gate",
        18.9,
        "Durante el día, SkillForge registra cómo tu equipo corrige presupuestos y facturas. Por la noche, propone una versión mejorada, la prueba en una copia aislada y solo te permite aprobarla si supera el control estadístico con cero regresiones.",
    ),
    (
        "scene_04_compiler",
        29.9,
        "SkillCompiler compila las reglas repetitivas en código determinista y reserva el modelo de lenguaje solo cuando hace falta razonar. Cincuenta y cinco operaciones reales verificadas en veinte microsegundos, sin gastar un solo token y bloqueando diez de diez intentos de borrar asientos contabilizados.",
    ),
    (
        "scene_05_partners",
        41.4,
        "Cada viernes, dirección recibe el retorno en euros directamente en su correo. Y los partners de Odoo pueden exportar habilidades validadas, completamente anonimizadas, para desplegarlas en todos sus clientes en un clic.",
    ),
    (
        "scene_06_endcard",
        52.5,
        "SkillForge AI para Odoo veinte. Inteligencia operativa respaldada por pruebas.",
    ),
]

# Crisp, calm, authoritative voice (Adam / Daniel / custom Spanish voice ID overrideable via env)
DEFAULT_VOICE_ID = os.environ.get("ELEVENLABS_VOICE_ID", "onwK4e9ZLuTAKqWW03F9")
MODEL_ID = os.environ.get("ELEVENLABS_MODEL_ID", "eleven_multilingual_v2")


def synthesize_clip(api_key: str, text: str, out_path: Path) -> None:
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{DEFAULT_VOICE_ID}"
    payload = json.dumps(
        {
            "text": text,
            "model_id": MODEL_ID,
            "voice_settings": {
                "stability": 0.62,
                "similarity_boost": 0.78,
                "style": 0.18,
                "use_speaker_boost": True,
            },
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            "xi-api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        out_path.write_bytes(resp.read())


def assemble_master_track(clips: list[tuple[float, Path]], out_master: Path) -> None:
    """Places each scene clip at its exact timestamp and normalizes to -14 LUFS."""
    cmd = ["ffmpeg", "-y"]
    filter_parts = []
    labels = []
    for idx, (start_s, path) in enumerate(clips):
        cmd.extend(["-i", str(path)])
        delay_ms = int(start_s * 1000)
        filter_parts.append(f"[{idx}:a]adelay={delay_ms}|{delay_ms}[a{idx}]")
        labels.append(f"[a{idx}]")

    mix = f"{''.join(labels)}amix=inputs={len(clips)}:duration=longest:normalize=0,loudnorm=I=-14:TP=-1.2:LRA=9[out]"
    filter_parts.append(mix)
    cmd.extend(["-filter_complex", ";".join(filter_parts), "-map", "[out]", "-t", "60", str(out_master)])
    subprocess.run(cmd, check=True)


def main() -> int:
    api_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not api_key:
        print("ERROR: Define ELEVENLABS_API_KEY o invoca ElevenLabs MCP (uvx elevenlabs-mcp).", file=sys.stderr)
        return 1

    audio_dir = Path(__file__).resolve().parents[1] / "assets" / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    generated: list[tuple[float, Path]] = []
    for name, start_s, text in SCENES:
        clip_path = audio_dir / f"{name}.mp3"
        print(f"Synthesizing {name} ({start_s}s)...")
        synthesize_clip(api_key, text, clip_path)
        generated.append((start_s, clip_path))

    master = audio_dir / "voiceover_master.mp3"
    assemble_master_track(generated, master)
    print(f"OK: Master voiceover ready at {master}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
