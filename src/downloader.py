"""Baixa vídeo e legendas com yt-dlp e converte a legenda em transcrição timestampada."""

import json
import re
import time
from pathlib import Path

import yt_dlp


def download(video_url: str, video_id: str, workdir: Path) -> dict:
    """Baixa o vídeo (mp4) e a legenda (pt, manual ou automática).

    Retorna {"video": Path, "transcript": [{"start": float, "end": float, "text": str}]}
    """
    out_dir = workdir / video_id
    out_dir.mkdir(parents=True, exist_ok=True)

    # O YouTube limita downloads de legenda com HTTP 429, então primeiro
    # consultamos os idiomas disponíveis e baixamos UMA legenda só
    lang = _best_subtitle_lang(video_url)

    opts = {
        "format": "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b",
        "outtmpl": str(out_dir / "video.%(ext)s"),
        "merge_output_format": "mp4",
        "writesubtitles": True,
        "writeautomaticsub": True,
        "subtitleslangs": [lang],
        "subtitlesformat": "json3",
        "sleep_interval_subtitles": 3,
        "quiet": True,
        "no_warnings": True,
    }
    # YouTube às vezes responde 429 nas legendas; espera e tenta de novo
    for attempt in range(3):
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.download([video_url])
            break
        except yt_dlp.utils.DownloadError as e:
            if "429" not in str(e) or attempt == 2:
                raise
            wait = 60 * (attempt + 1)
            print(f"    HTTP 429 nas legendas; aguardando {wait}s para tentar de novo...")
            time.sleep(wait)

    video_file = next(out_dir.glob("video.mp4"))
    sub_file = _pick_subtitle(out_dir)
    if sub_file is None:
        raise RuntimeError(f"Nenhuma legenda encontrada para {video_url}")

    return {"video": video_file, "transcript": _parse_json3(sub_file)}


PREFERRED_LANGS = ("pt-BR", "pt", "pt-orig", "pt-PT", "en")


def _best_subtitle_lang(video_url: str) -> str:
    """Consulta os idiomas de legenda disponíveis (sem baixar nada) e escolhe
    o melhor: manual em pt > automática em pt > inglês > primeira disponível."""
    with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True}) as ydl:
        info = ydl.extract_info(video_url, download=False)
    manual = info.get("subtitles") or {}
    auto = info.get("automatic_captions") or {}
    for source in (manual, auto):
        for lang in PREFERRED_LANGS:
            if lang in source:
                return lang
    if manual:
        return next(iter(manual))
    if auto:
        return next(iter(auto))
    raise RuntimeError(f"Vídeo sem legendas disponíveis: {video_url}")


def _pick_subtitle(out_dir: Path) -> Path | None:
    candidates = sorted(out_dir.glob("video.*.json3"))
    return candidates[0] if candidates else None


def _parse_json3(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    segments = []
    for ev in data.get("events", []):
        text = "".join(seg.get("utf8", "") for seg in ev.get("segs", []))
        text = re.sub(r"\s+", " ", text).strip()
        if not text or "tStartMs" not in ev:
            continue
        start = ev["tStartMs"] / 1000
        end = start + ev.get("dDurationMs", 0) / 1000
        segments.append({"start": start, "end": end, "text": text})
    return segments


def transcript_to_text(transcript: list[dict]) -> str:
    lines = []
    for seg in transcript:
        lines.append(f"[{_fmt(seg['start'])} - {_fmt(seg['end'])}] {seg['text']}")
    return "\n".join(lines)


def _fmt(seconds: float) -> str:
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"
