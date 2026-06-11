"""Monitora novos vídeos de um canal via feed RSS (não gasta quota da API)."""

import json
import xml.etree.ElementTree as ET
from pathlib import Path

import requests

NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
}


def _state_file(workdir: Path) -> Path:
    return workdir / "state.json"


def load_state(workdir: Path) -> dict:
    f = _state_file(workdir)
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    return {"processed": []}


def save_state(workdir: Path, state: dict) -> None:
    _state_file(workdir).write_text(
        json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def fetch_new_videos(channel_id: str, workdir: Path) -> list[dict]:
    """Retorna vídeos do feed ainda não processados (mais antigos primeiro)."""
    url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
    resp = requests.get(url, timeout=30)
    resp.raise_for_status()
    root = ET.fromstring(resp.content)

    state = load_state(workdir)
    new = []
    for entry in root.findall("atom:entry", NS):
        video_id = entry.find("yt:videoId", NS).text
        if video_id in state["processed"]:
            continue
        new.append(
            {
                "id": video_id,
                "title": entry.find("atom:title", NS).text,
                "url": f"https://www.youtube.com/watch?v={video_id}",
                "published": entry.find("atom:published", NS).text,
            }
        )
    new.reverse()
    return new


def mark_processed(workdir: Path, video_id: str) -> None:
    state = load_state(workdir)
    if video_id not in state["processed"]:
        state["processed"].append(video_id)
    save_state(workdir, state)
