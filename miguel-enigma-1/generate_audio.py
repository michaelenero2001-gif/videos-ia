import asyncio
import json
import math
import os
import struct
import subprocess
import wave
import edge_tts

VOICE = "es-MX-JorgeNeural"
RATE = "-10%"
PITCH = "-2Hz"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
VOICE_DIR = os.path.join(BASE_DIR, "assets", "voice")
SFX_DIR = os.path.join(BASE_DIR, "assets", "sfx")
os.makedirs(VOICE_DIR, exist_ok=True)
os.makedirs(SFX_DIR, exist_ok=True)

LINES = [
    ("hook", "¿Tienes mente de detective? Resuelve este enigma en 10 segundos."),
    ("s2_a", "Un ladrón robó un diamante y se escondió en esta cabaña."),
    ("s2_b", "El dueño dice que lleva todo el día adentro porque está enfermo."),
    ("s2_c", "Pero el detective mira la escena y lo arresta al instante. ¿Qué detalle lo delató?"),
    ("s4_a", "¡Las huellas!"),
    ("s4_b", "Solo van desde la puerta hacia afuera, lo que prueba que acababa de llegar y entró caminando de espaldas."),
    ("s4_c", "¿Lo adivinaste? Sígueme para más enigmas."),
]


async def synth_line(key: str, text: str):
    raw_mp3 = os.path.join(VOICE_DIR, f"{key}_raw.mp3")
    clean_mp3 = os.path.join(VOICE_DIR, f"{key}.mp3")
    communicate = edge_tts.Communicate(text, VOICE, rate=RATE, pitch=PITCH)
    await communicate.save(raw_mp3)
    # Trim leading/trailing silence cleanly so timing and the final hard cut are crisp
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", raw_mp3,
            "-af",
            "silenceremove=start_periods=1:start_duration=0.02:start_threshold=-45dB,"
            "areverse,silenceremove=start_periods=1:start_duration=0.03:start_threshold=-45dB,areverse",
            "-codec:a", "libmp3lame", "-b:a", "192k", "-ar", "44100", "-ac", "1",
            clean_mp3,
        ],
        check=True,
    )
    os.remove(raw_mp3)
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            clean_mp3,
        ],
        text=True,
    ).strip()
    return round(float(out), 3)


def generate_tick_tock(duration_sec: float = 10.0):
    """Crisp deterministic wooden/mechanical clock tick-tock every 1.0s (tick on even, tock on odd) + final chime."""
    sr = 44100
    n_samples = int(sr * (duration_sec + 0.05))
    samples = [0.0] * n_samples

    def add_click(t_sec: float, freq: float, amp: float, decay: float):
        start = int(t_sec * sr)
        length = int(0.09 * sr)
        for i in range(length):
            idx = start + i
            if idx >= n_samples:
                break
            dt = i / sr
            env = math.exp(-dt * decay)
            # Crisp mechanical tick: damped sine + tiny harmonic
            val = (math.sin(2 * math.pi * freq * dt) * 0.75
                   + math.sin(2 * math.pi * (freq * 2.45) * dt) * 0.25) * env * amp
            samples[idx] += val

    for sec in range(10):
        # Main beat tick/tock right on integer second
        if sec % 2 == 0:
            add_click(sec + 0.0, 1480.0, 0.85, 68.0)
        else:
            add_click(sec + 0.0, 1120.0, 0.78, 72.0)
        # Subtle halfway mechanical tick for suspense momentum
        add_click(sec + 0.5, 1950.0, 0.26, 95.0)
        # Subtle extra urgency ticks in the final 3 seconds
        if sec >= 7:
            add_click(sec + 0.25, 2200.0, 0.16, 110.0)
            add_click(sec + 0.75, 2200.0, 0.16, 110.0)

    wav_path = os.path.join(SFX_DIR, "tick_tock_10s.wav")
    mp3_path = os.path.join(SFX_DIR, "tick_tock_10s.mp3")
    with wave.open(wav_path, "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        raw = bytearray()
        for s in samples:
            s = max(-0.98, min(0.98, s))
            raw.extend(struct.pack("<h", int(s * 32767)))
        wf.writeframes(raw)
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", wav_path,
         "-codec:a", "libmp3lame", "-b:a", "192k", "-ar", "44100", mp3_path],
        check=True,
    )
    os.remove(wav_path)


def generate_winter_wind(duration_sec: float = 55.0):
    """Soft, eerie winter wind bed using deterministic pink-ish noise shaped by bandpasses + gentle LFO."""
    mp3_path = os.path.join(SFX_DIR, "winter_wind.mp3")
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "lavfi",
            "-i", f"anoisesrc=d={duration_sec}:c=pink:r=44100:seed=42:a=0.45",
            "-af",
            "bandpass=f=360:width_type=h:w=280,"
            "lowpass=f=760,"
            "highpass=f=120,"
            "tremolo=f=0.14:d=0.65,"
            "volume=0.85",
            "-codec:a", "libmp3lame", "-b:a", "128k", "-ar", "44100", "-ac", "1",
            mp3_path,
        ],
        check=True,
    )


def generate_alert_reveal():
    """Sharp mystery alert / revelation sting for '¡Las huellas!'."""
    sr = 44100
    dur = 1.25
    n_samples = int(sr * dur)
    samples = [0.0] * n_samples
    # Two-note dramatic detective chime (A5 -> E6) + subtle warm low thump
    for i in range(n_samples):
        t = i / sr
        thump = math.sin(2 * math.pi * (95.0 - 35.0 * min(t, 0.25)) * t) * math.exp(-t * 9.0) * 0.55
        note1 = (math.sin(2 * math.pi * 880.0 * t) + 0.35 * math.sin(2 * math.pi * 1760.0 * t)) * math.exp(-t * 4.5) * 0.38
        note2 = 0.0
        if t >= 0.09:
            dt = t - 0.09
            note2 = (math.sin(2 * math.pi * 1318.5 * dt) + 0.3 * math.sin(2 * math.pi * 2637.0 * dt)) * math.exp(-dt * 3.8) * 0.36
        samples[i] = thump + note1 + note2

    wav_path = os.path.join(SFX_DIR, "reveal_alert.wav")
    mp3_path = os.path.join(SFX_DIR, "reveal_alert.mp3")
    with wave.open(wav_path, "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        raw = bytearray()
        for s in samples:
            s = max(-0.98, min(0.98, s))
            raw.extend(struct.pack("<h", int(s * 32767)))
        wf.writeframes(raw)
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", wav_path,
         "-codec:a", "libmp3lame", "-b:a", "192k", "-ar", "44100", mp3_path],
        check=True,
    )
    os.remove(wav_path)


def generate_handcuff_snap():
    """Metallic double-click snap for handcuffs."""
    sr = 44100
    dur = 0.45
    n_samples = int(sr * dur)
    samples = [0.0] * n_samples
    for offset, fbase in [(0.0, 2900.0), (0.075, 3400.0)]:
        start = int(offset * sr)
        for i in range(int(0.08 * sr)):
            idx = start + i
            if idx >= n_samples:
                break
            dt = i / sr
            env = math.exp(-dt * 95.0)
            samples[idx] += (
                math.sin(2 * math.pi * fbase * dt) * 0.5
                + math.sin(2 * math.pi * (fbase * 1.43) * dt) * 0.35
                + math.sin(2 * math.pi * (fbase * 2.11) * dt) * 0.25
            ) * env * 0.75

    wav_path = os.path.join(SFX_DIR, "handcuffs.wav")
    mp3_path = os.path.join(SFX_DIR, "handcuffs.mp3")
    with wave.open(wav_path, "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        raw = bytearray()
        for s in samples:
            s = max(-0.98, min(0.98, s))
            raw.extend(struct.pack("<h", int(s * 32767)))
        wf.writeframes(raw)
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", wav_path,
         "-codec:a", "libmp3lame", "-b:a", "192k", "-ar", "44100", mp3_path],
        check=True,
    )
    os.remove(wav_path)


def generate_low_suspense_drone(duration_sec: float = 55.0):
    """Very subtle dark winter mystery sub-drone underneath the voice."""
    mp3_path = os.path.join(SFX_DIR, "mystery_drone.mp3")
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "lavfi",
            "-i",
            f"aevalsrc=0.4*sin(2*PI*55*t)+0.25*sin(2*PI*82.41*t)+0.15*sin(2*PI*110*t)*(0.7+0.3*sin(2*PI*0.18*t)):s=44100:d={duration_sec}",
            "-af", "lowpass=f=220,volume=0.55",
            "-codec:a", "libmp3lame", "-b:a", "128k", "-ar", "44100", "-ac", "1",
            mp3_path,
        ],
        check=True,
    )


async def main():
    durations = {}
    for key, text in LINES:
        dur = await synth_line(key, text)
        durations[key] = dur
        print(f"{key}: {dur:.3f}s")

    generate_tick_tock(10.0)
    generate_winter_wind(55.0)
    generate_alert_reveal()
    generate_handcuff_snap()
    generate_low_suspense_drone(55.0)

    out_json = os.path.join(VOICE_DIR, "durations.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(durations, f, indent=2)
    print(f"Saved durations to {out_json}")


if __name__ == "__main__":
    asyncio.run(main())
