#!/usr/bin/env python3
"""Troca só a voz masculina de um podcast do NotebookLM pela sua voz (ElevenLabs), mantendo a voz feminina original.

  python tools/trocar_voz.py audio-original.m4a audio.m4a --voz-masculina <VOICE_ID>

Passos: transcreve com separação de 2 falantes (Scribe) -> descobre qual falante é o homem (tom mais grave)
-> converte cada trecho dele com o Voice Changer (mantém tempo e entonação) -> encaixa no áudio original.
Requer ffmpeg e a variável ELEVENLABS_API_KEY (permissões: Speech to Text, Voice Changer).
Use --homem speaker_0|speaker_1 para forçar quem é o homem se a detecção por tom errar.
"""
import argparse, json, os, subprocess, sys, tempfile, wave
from pathlib import Path

import httpx
import numpy as np

SR = 44100


def ff(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


def ler_wav(p: Path) -> np.ndarray:
    with wave.open(str(p)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32)


def f0_mediana(x: np.ndarray, sr: int, trechos) -> float:
    vals = []
    for s, e in trechos:
        seg = x[int(s * sr):int(e * sr)]
        for i in range(0, len(seg) - 800, 400):
            f = seg[i:i + 800] - seg[i:i + 800].mean()
            if np.sqrt((f ** 2).mean()) < 300:
                continue
            ac = np.correlate(f, f, "full")[len(f) - 1:]
            lo, hi = int(sr / 300), int(sr / 70)
            k = lo + int(np.argmax(ac[lo:hi]))
            if ac[k] > 0.4 * ac[0]:
                vals.append(sr / k)
    return float(np.median(vals)) if vals else 0.0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("entrada", type=Path)
    ap.add_argument("saida", type=Path)
    ap.add_argument("--voz-masculina", required=True, help="Voice ID da sua voz no ElevenLabs")
    ap.add_argument("--homem", choices=["speaker_0", "speaker_1"], help="força quem é o homem")
    a = ap.parse_args()
    chave = os.environ.get("ELEVENLABS_API_KEY", "")
    if not chave:
        sys.exit("Defina ELEVENLABS_API_KEY.")
    h = {"xi-api-key": chave}
    tmp = Path(tempfile.mkdtemp(prefix="trocarvoz-"))

    print("1/4 Transcrevendo com separação de falantes…")
    with open(a.entrada, "rb") as fh:
        r = httpx.post("https://api.elevenlabs.io/v1/speech-to-text", headers=h, timeout=900,
                       data={"model_id": "scribe_v1", "diarize": "true", "num_speakers": "2",
                             "language_code": "por", "timestamps_granularity": "word"},
                       files={"file": (a.entrada.name, fh)})
    if r.status_code != 200:
        sys.exit(f"Transcrição falhou ({r.status_code}): {r.text[:300]}")
    palavras = [w for w in r.json()["words"] if w.get("type") == "word"]

    ff("-i", a.entrada, "-ac", "1", "-ar", 16000, tmp / "x16.wav")
    x16 = ler_wav(tmp / "x16.wav")
    por_falante: dict[str, list] = {}
    for w in palavras:
        if w["end"] - w["start"] > 0.1:
            por_falante.setdefault(w["speaker_id"], []).append((w["start"], w["end"]))
    if a.homem:
        homem = a.homem
    else:
        tons = {k: f0_mediana(x16, 16000, v) for k, v in por_falante.items()}
        print("    tom (Hz):", {k: round(v) for k, v in tons.items()})
        homem = min(tons, key=lambda k: tons[k] or 999)
    print(f"    homem = {homem}")

    segs, cur = [], None
    for w in palavras:
        if w["speaker_id"] == homem:
            if cur and w["start"] - cur["e"] < 0.6:
                cur["e"] = w["end"]
            else:
                cur = {"s": w["start"], "e": w["end"]}
                segs.append(cur)
        else:
            cur = None
    segs = [s for s in segs if s["e"] - s["s"] > 0.4]
    total = sum(s["e"] - s["s"] for s in segs)
    print(f"2/4 {len(segs)} trechos do homem, {total / 60:.1f} min a converter (consome créditos do ElevenLabs)…")

    ff("-i", a.entrada, "-ac", 1, "-ar", SR, tmp / "orig.wav")
    base = ler_wav(tmp / "orig.wav")
    mix = base.copy()
    mascara = np.zeros(len(base), dtype=bool)
    for i, s in enumerate(segs):
        ini = max(0.0, s["s"] - 0.05)
        ff("-i", tmp / "orig.wav", "-ss", ini, "-to", s["e"] + 0.05, tmp / f"m{i}.wav")
        with open(tmp / f"m{i}.wav", "rb") as fh:
            r = httpx.post(f"https://api.elevenlabs.io/v1/speech-to-speech/{a.voz_masculina}?output_format=mp3_44100_128",
                           headers=h, timeout=300,
                           data={"model_id": "eleven_multilingual_sts_v2", "remove_background_noise": "false",
                                 "voice_settings": json.dumps({"stability": 0.5, "similarity_boost": 0.85})},
                           files={"audio": (f"m{i}.wav", fh, "audio/wav")})
        if r.status_code != 200:
            sys.exit(f"Voice Changer falhou no trecho {i} ({r.status_code}): {r.text[:300]}")
        (tmp / f"v{i}.mp3").write_bytes(r.content)
        ff("-i", tmp / f"v{i}.mp3", "-ac", 1, "-ar", SR, tmp / f"v{i}.wav")
        v = ler_wav(tmp / f"v{i}.wav")
        v[:900] *= np.linspace(0, 1, 900)   # entrada suave
        v[-900:] *= np.linspace(1, 0, 900)
        i0 = int(ini * SR)
        mascara[int((s["s"] - 0.03) * SR):int((s["e"] + 0.03) * SR)] = True
        if (i + 1) % 10 == 0:
            print(f"    {i + 1}/{len(segs)}")
        segs[i]["_v"] = (i0, v)   # aplicado depois de silenciar os trechos originais
    mix[mascara] = 0
    for s in segs:
        i0, v = s["_v"]
        fim = min(len(mix), i0 + len(v))
        mix[i0:fim] += v[: fim - i0]

    print("3/4 Montando o áudio final…")
    mix = np.clip(mix, -32768, 32767).astype(np.int16)
    with wave.open(str(tmp / "final.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(mix.tobytes())
    ff("-i", tmp / "final.wav", "-c:a", "aac", "-b:a", "128k", a.saida)
    print(f"4/4 Pronto: {a.saida}")


if __name__ == "__main__":
    main()
