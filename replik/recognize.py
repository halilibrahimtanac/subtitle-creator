"""Standalone Whisper process. Only --download needs a network connection."""

from __future__ import annotations

import argparse
import json
import os
import sys
import wave
from dataclasses import asdict
from pathlib import Path

from .captions import MODEL, Cue, segment_cues

ROOT = Path(__file__).resolve().parent.parent
MODEL_DIR = Path(os.environ.get("REPLIK_MODEL", ROOT / "models" / MODEL)).resolve()
FILES = ("model.bin", "config.json", "tokenizer.json", "vocabulary.json", "preprocessor_config.json")
REPOSITORY = "mobiuslabsgmbh/faster-whisper-large-v3-turbo"
DLL_HANDLES = []


def installed() -> bool:
    return all((MODEL_DIR / name).is_file() and (MODEL_DIR / name).stat().st_size for name in FILES)


def download():
    if installed():
        return
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "180")
    from huggingface_hub import snapshot_download

    snapshot_download(REPOSITORY, local_dir=MODEL_DIR, allow_patterns=list(FILES))
    if not installed():
        raise RuntimeError(f"Model dosyaları eksik. Klasör: {MODEL_DIR}")


def enable_cuda_libraries():
    if sys.platform != "win32":
        return
    import sysconfig

    nvidia = Path(sysconfig.get_path("purelib")) / "nvidia"
    for directory in nvidia.glob("*/bin"):
        if directory.is_dir():
            os.environ["PATH"] = str(directory) + os.pathsep + os.environ["PATH"]
            DLL_HANDLES.append(os.add_dll_directory(str(directory)))


def signal(**values):
    print(json.dumps(values), flush=True)


def trim_leading_silence(cue: Cue, samples):
    """Skip clear silence left by VAD padding, keeping 80 ms before the first sound."""
    import numpy as np

    # Check only the beginning. Leave quiet, ambiguous or very short cues alone.
    window = samples[cue.start * 16 : min(cue.end, cue.start + 600) * 16]
    audible = np.flatnonzero(np.abs(window) > 0.0025)
    if audible.size:
        offset = int(audible[0]) // 16 - 80
        if offset >= 100 and cue.end - cue.start - offset >= 400:
            cue.start += offset


def transcribe(audio: Path, duration: int, device: str, language: str):
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    if not installed():
        raise RuntimeError("Önce large-v3-turbo modelini indirin.")
    enable_cuda_libraries()
    import ctranslate2
    import numpy as np
    from faster_whisper import WhisperModel

    compute = "int8"
    if device == "cuda":
        if not ctranslate2.get_cuda_device_count():
            raise RuntimeError("CUDA desteği olan bir NVIDIA ekran kartı bulunamadı.")
        types = ctranslate2.get_supported_compute_types("cuda")
        compute = "int8_float16" if "int8_float16" in types else "default"
    model = WhisperModel(str(MODEL_DIR), device=device, compute_type=compute, local_files_only=True)
    # FFmpeg has already aligned and converted this track to 16 kHz mono PCM.
    with wave.open(str(audio), "rb") as wav:
        samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").astype(np.float32)
    samples /= 32768.0
    stream, info = model.transcribe(
        samples,
        task="transcribe",
        language=language or None,
        beam_size=5,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 500},
        word_timestamps=True,
        condition_on_previous_text=False,
    )
    signal(language=info.language)
    if info.duration_after_vad <= 0:
        return
    previous = 0
    for segment in stream:
        for cue in segment_cues(segment, previous, duration):
            trim_leading_silence(cue, samples)
            signal(cue=asdict(cue))
            previous = cue.end


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--audio", type=Path)
    parser.add_argument("--duration", type=int)
    parser.add_argument("--device", choices=["cuda", "cpu"])
    parser.add_argument("--language", default="")
    args = parser.parse_args()
    if args.download:
        download()
        print("Model hazır:", MODEL_DIR)
    elif args.audio and args.duration and args.device:
        transcribe(args.audio, args.duration, args.device, args.language)
    else:
        parser.error("--download veya --audio, --duration ve --device gerekli.")
