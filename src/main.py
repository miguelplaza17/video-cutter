"""Pipeline: monitora canal → baixa → analisa → corta → publica.

Uso:
    python -m src.main                # processa vídeos novos do feed
    python -m src.main --video URL    # processa um vídeo específico (teste)
    python -m src.main --no-upload    # tudo menos o upload
    python -m src.main --video URL --reprocess  # pula download, chama LLM
    python -m src.main --video URL --reedit     # pula download e LLM, só edita
"""

import argparse
import json
import sys
import traceback

from . import analyzer, downloader, editor, watcher
from .config import load_config


def process_video(video: dict, cfg: dict, do_upload: bool, teaser: bool,
                  reprocess: bool = False, reedit: bool = False) -> None:
    workdir = cfg["paths"]["workdir_abs"]
    vid_dir = workdir / video["id"]
    print(f"==> Processando: {video['title']} ({video['url']})")

    if reedit:
        cuts_file = vid_dir / "cuts.json"
        video_file = vid_dir / "video.mp4"
        if not cuts_file.exists() or not video_file.exists():
            raise FileNotFoundError(
                f"Arquivos não encontrados em {vid_dir}. Execute sem --reedit primeiro."
            )
        cuts = json.loads(cuts_file.read_text(encoding="utf-8"))
        result = {"video": video_file}
        print(f"    {len(cuts)} cortes carregados do arquivo.")

    else:
        if reprocess:
            video_file = next(vid_dir.glob("video.mp4"), None)
            sub_file = next(vid_dir.glob("video.*.json3"), None)
            if not video_file or not sub_file:
                raise FileNotFoundError(
                    f"Arquivos não encontrados em {vid_dir}. Baixe o vídeo primeiro."
                )
            from . import downloader as _dl
            transcript = _dl._parse_json3(sub_file)
            transcript_text = _dl.transcript_to_text(transcript)
            print(f"    Reprocessando legenda existente ({len(transcript)} segmentos).")
            result = {"video": video_file, "transcript": transcript}
        else:
            result = downloader.download(video["url"], video["id"], workdir)
            transcript_text = downloader.transcript_to_text(result["transcript"])
            print(f"    Legenda com {len(result['transcript'])} segmentos. Analisando com LLM...")

        cuts = analyzer.find_cuts(transcript_text, video["title"], cfg)
        print(f"    {len(cuts)} cortes sugeridos.")

        (vid_dir / "cuts.json").write_text(
            json.dumps(cuts, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    out_dir = vid_dir / "cortes"
    for i, cut in enumerate(cuts, 1):
        print(f"    Corte {i}: {cut['title']} ({cut['start']:.0f}s–{cut['end']:.0f}s)")
        clip = editor.make_cut(result["video"], cut, i, cfg, out_dir, teaser=teaser)
        print(f"      Gerado: {clip}")
        if do_upload:
            from . import uploader
            video_id = uploader.upload(clip, cut, video, cfg)
            print(f"      Publicado: https://youtu.be/{video_id}")

    watcher.mark_processed(workdir, video["id"])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--video", help="URL de um vídeo específico (ignora o feed)")
    parser.add_argument("--no-upload", action="store_true")
    parser.add_argument(
        "--teaser", action="store_true", default=None,
        help="abre com highlights em P&B ('AINDA NESSE VÍDEO')",
    )
    parser.add_argument(
        "--no-teaser", dest="teaser", action="store_false",
        help="desativa o teaser de abertura",
    )
    parser.add_argument("--config", default=None)
    parser.add_argument(
        "--reprocess", action="store_true",
        help="pula download, usa legenda local e chama LLM novamente",
    )
    parser.add_argument(
        "--reedit", action="store_true",
        help="pula download e LLM, recorta com cuts.json existente",
    )
    args = parser.parse_args()

    cfg = load_config(args.config)
    do_upload = cfg["upload"]["enabled"] and not args.no_upload
    teaser = cfg["editing"].get("teaser", False) if args.teaser is None else args.teaser

    if args.video:
        vid = args.video.split("v=")[-1].split("&")[0].split("/")[-1]
        videos = [{"id": vid, "title": vid, "url": args.video}]
    else:
        videos = watcher.fetch_new_videos(cfg["channel_id"], cfg["paths"]["workdir_abs"])
        if not videos:
            print("Nenhum vídeo novo.")
            return 0

    errors = 0
    for video in videos:
        try:
            process_video(video, cfg, do_upload, teaser,
                          reprocess=args.reprocess, reedit=args.reedit)
        except Exception:
            errors += 1
            print(f"ERRO ao processar {video['url']}:", file=sys.stderr)
            traceback.print_exc()
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
