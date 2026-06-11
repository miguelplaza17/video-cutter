"""Corta e edita os trechos com ffmpeg.

Edição aplicada a cada corte:
- teaser opcional na abertura: 2-3 falas curtíssimas de alto impacto em
  preto e branco, com leve pausa entre elas e o texto "AINDA NESSE VÍDEO"
- fade de imagem e áudio na entrada e na saída
- som de finalização entra junto com o fade-out do conteúdo (aviso de que está
  acabando), o vídeo se estende em preto enquanto só ele toca, e ele encerra
  com um fade próprio
- moldura/overlay PNG opcional por cima do vídeo
- conversão opcional para 9:16 (Shorts)
"""

import subprocess
import tempfile
from pathlib import Path

from .config import ROOT

TEASER_TEXT = "ainda nesse vídeo"
FONT = "/System/Library/Fonts/Helvetica.ttc"
CUT_PADDING = 7.0
HIGHLIGHT_PAD_START = 0.3
HIGHLIGHT_PAD_END = 0.3
HL_AUDIO_CROSS = 0.15


ENCODE = [
    "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
    "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
]


def make_cut(
    video: Path, cut: dict, index: int, cfg: dict, out_dir: Path, teaser: bool = False
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    output = out_dir / f"corte_{index:02d}.mp4"

    if not teaser or not cut.get("highlights"):
        _render_main(video, cut, cfg, output)
        return output

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        parts = []
        for i, h in enumerate(cut["highlights"][:3]):
            part = tmp / f"hl_{i}.mp4"
            _render_highlight(video, h, cfg, part)
            parts.append(part)
        main = tmp / "main.mp4"
        _render_main(video, cut, cfg, main)
        parts.append(main)
        _concat(parts, output)
    return output


def _vertical_filters(cfg: dict) -> list[str]:
    if cfg["output_format"] == "vertical":
        return ["crop=ih*9/16:ih,scale=1080:1920"]
    return []


def _render_highlight(
    video: Path, h: dict, cfg: dict, output: Path
) -> None:
    """Trecho curtíssimo em preto e branco com texto animado."""
    vfilters = _vertical_filters(cfg) + ["hue=s=0"]
    font = "/System/Library/Fonts/Helvetica.ttc"
    text = TEASER_TEXT.replace("'", "'\\\\''")
    drawtext = (
        f"drawtext=fontfile={font}:text='{text}':"
        f"fontcolor=white:fontsize=max(20\\,w/18):"
        f"x='(w-text_w)/2':"
        f"y='h*0.82 - 40*max(0\\,(0.6-t)/0.6)':"
        f"shadowcolor=black@0.4:shadowx=2:shadowy=2:"
        f"alpha='if(lt(t\\,0.4)\\,t/0.4\\,1)'"
    )
    vchain = "[0:v]" + ",".join(vfilters) + "," + drawtext + "[vout]"
    hl_start = max(0.0, h["start"] - HIGHLIGHT_PAD_START)
    hl_end = h["end"] + HIGHLIGHT_PAD_END
    hl_dur = hl_end - hl_start
    cmd = (
        ["ffmpeg", "-y", "-ss", str(hl_start), "-to", str(hl_end), "-i", str(video)]
        + ["-filter_complex", vchain]
        + ["-map", "[vout]", "-map", "0:a"]
        + ["-af", f"afade=t=in:d={HL_AUDIO_CROSS},afade=t=out:st={hl_dur - HL_AUDIO_CROSS:.3f}:d={HL_AUDIO_CROSS}"]
        + ENCODE
        + [str(output)]
    )
    _run(cmd)


def _render_main(video: Path, cut: dict, cfg: dict, output: Path) -> None:
    ed = cfg["editing"]
    fade = float(ed["fade_seconds"])
    padded_start = max(0.0, cut["start"] - CUT_PADDING)
    padded_end = cut["end"] + CUT_PADDING
    duration = padded_end - padded_start

    end_sound = ROOT / ed["end_sound"]
    if not end_sound.exists():
        raise FileNotFoundError(f"Som de finalização não encontrado: {end_sound}")

    overlay = (ROOT / ed["overlay"]) if ed.get("overlay") else None
    if overlay and not overlay.exists():
        raise FileNotFoundError(f"Overlay não encontrado: {overlay}")

    end_sound_dur = _media_duration(end_sound)
    # O som entra quando começa o fade-out do conteúdo e toca até o fim,
    # estendendo o vídeo (em preto) além do corte original
    sound_start = max(0.0, duration - fade)
    total = sound_start + end_sound_dur
    tail = total - duration  # quanto o vídeo é estendido em preto
    sound_offset_ms = int(sound_start * 1000)

    inputs = ["-ss", str(padded_start), "-to", str(padded_end), "-i", str(video)]
    inputs += ["-i", str(end_sound)]
    overlay_idx = None
    if overlay:
        inputs += ["-i", str(overlay)]
        overlay_idx = 2

    # --- cadeia de vídeo ---
    vfilters = _vertical_filters(cfg)
    vfilters.append(f"fade=t=in:st=0:d={fade}")
    vfilters.append(f"fade=t=out:st={duration - fade:.3f}:d={fade}")
    if tail > 0:
        # estende em preto enquanto o som de finalização toca sozinho
        vfilters.append(f"tpad=stop_mode=add:stop_duration={tail:.3f}:color=black")
    vchain = "[0:v]" + ",".join(vfilters) + "[vbase]"

    if overlay_idx is not None:
        scaled = "scale=1080:1920" if cfg["output_format"] == "vertical" else "scale=iw:ih"
        vchain += (
            f";[{overlay_idx}:v]{scaled}[ovr];"
            "[vbase][ovr]overlay=0:0:format=auto[vout]"
        )
        vout = "[vout]"
    else:
        vout = "[vbase]"

    # --- cadeia de áudio ---
    vol = float(ed.get("end_sound_volume", 1.0))
    end_fade = min(fade, end_sound_dur / 2)
    achain = (
        f"[0:a]afade=t=in:st=0:d={fade},"
        f"afade=t=out:st={duration - fade:.3f}:d={fade}[amain];"
        f"[1:a]volume={vol},adelay={sound_offset_ms}|{sound_offset_ms},"
        f"afade=t=out:st={total - end_fade:.3f}:d={end_fade:.3f}[aend];"
        "[amain][aend]amix=inputs=2:duration=longest:normalize=0[aout]"
    )

    cmd = (
        ["ffmpeg", "-y", *inputs]
        + ["-filter_complex", f"{vchain};{achain}"]
        + ["-map", vout, "-map", "[aout]"]
        + ENCODE
        + ["-movflags", "+faststart", str(output)]
    )
    _run(cmd)


def _concat(parts: list[Path], output: Path) -> None:
    inputs = []
    for p in parts:
        inputs.extend(["-i", str(p)])
    n = len(parts)
    vconcat = "".join(f"[{i}:v]" for i in range(n)) + f"concat=n={n}:v=1:a=0[vout]"
    aconcat = "".join(f"[{i}:a]" for i in range(n)) + f"concat=n={n}:v=0:a=1[aout]"
    cmd = (
        ["ffmpeg", "-y"] + inputs
        + ["-filter_complex", f"{vconcat};{aconcat}"]
        + ["-map", "[vout]", "-map", "[aout]"]
        + ENCODE + ["-movflags", "+faststart", str(output)]
    )
    _run(cmd)


def _run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg falhou:\n{proc.stderr[-2000:]}")
    last_line = proc.stderr.strip().split("\n")[-1] if proc.stderr.strip() else "(sem output)"
    print(f"    [ffmpeg ok] {last_line}")


def _media_width(path: Path) -> int:
    out = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        check=True, capture_output=True, text=True,
    )
    return int(out.stdout.strip())


def _media_duration(path: Path) -> float:
    out = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        check=True, capture_output=True, text=True,
    )
    return float(out.stdout.strip())
