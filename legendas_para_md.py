#!/usr/bin/env python3
"""
Baixa as legendas dos 10 vídeos e gera UM arquivo Markdown (legendas.md)
com o título de cada vídeo e o texto da legenda abaixo.

Requisitos:
    python3 -m pip install -U yt-dlp

Uso:
    python3 legendas_para_md.py
    python3 legendas_para_md.py --diagnostico   # só mostra idiomas disponíveis
"""

import argparse
import re
import sys
import tempfile
from pathlib import Path

try:
    import yt_dlp
except ImportError:
    sys.exit("yt-dlp não encontrado. Instale com: python3 -m pip install yt-dlp")

# ── Os 10 vídeos ──────────────────────────────────────────────────────────────
URLS = [
    "https://www.youtube.com/watch?v=acvQ0cr08_M",
    "https://www.youtube.com/watch?v=WyNCC-fDzhs",
    "https://www.youtube.com/watch?v=XEi32EKPXy4",
    "https://www.youtube.com/watch?v=ZZ4V65SSdRo",
    "https://www.youtube.com/watch?v=JrAI3Ac8F6s",
    "https://www.youtube.com/watch?v=CQo5ZQu_IJY",
    "https://www.youtube.com/watch?v=bbyWohsy8Mw",
    "https://www.youtube.com/watch?v=7aAxFfc2Gl4",
    "https://www.youtube.com/watch?v=K0GUf08pPww",
    "https://www.youtube.com/watch?v=G8LWA5RQfUg",
]

# Wildcards cobrem variantes como pt-BR, pt-orig, en-US, a.pt etc.
IDIOMAS_PADRAO = ["pt"]  # uma única variante = uma requisição por vídeo, evita HTTP 429
# ──────────────────────────────────────────────────────────────────────────────


def limpar_vtt_srt(conteudo: str) -> str:
    """Remove timestamps, numeração e tags, deixando só o texto corrido."""
    linhas: list[str] = []
    for linha in conteudo.splitlines():
        linha = linha.strip()
        if not linha:
            continue
        if linha.startswith(("WEBVTT", "Kind:", "Language:", "NOTE", "Style:")):
            continue
        if re.match(r"^\d+$", linha):
            continue
        if "-->" in linha:
            continue
        linha = re.sub(r"<[^>]+>", "", linha)
        linha = re.sub(r"\{[^}]+\}", "", linha)
        linha = linha.strip()
        if not linha:
            continue
        if linhas and linhas[-1] == linha:
            continue
        linhas.append(linha)
    return "\n".join(linhas)


def diagnostico(urls: list[str]) -> None:
    """Mostra quais legendas cada vídeo realmente oferece."""
    with yt_dlp.YoutubeDL({"quiet": True, "skip_download": True}) as ydl:
        for url in urls:
            try:
                info = ydl.extract_info(url, download=False)
            except Exception as e:
                print(f"\n❌ {url}\n   Erro: {e}")
                continue
            manuais = sorted((info.get("subtitles") or {}).keys())
            autos = sorted((info.get("automatic_captions") or {}).keys())
            print(f"\n📺 {info.get('title', url)}")
            print(f"   Manuais    : {', '.join(manuais) or 'nenhuma'}")
            resumo = ", ".join(autos[:12]) + (f" ... (+{len(autos)-12})" if len(autos) > 12 else "")
            print(f"   Automáticas: {resumo or 'nenhuma'}")


def baixar_legenda(url: str, idiomas: list[str], pasta_tmp: Path) -> tuple[str, str | None]:
    """Baixa a legenda de um vídeo. Retorna (título, texto ou None)."""
    opcoes = {
        "skip_download": True,
        "writesubtitles": True,
        "writeautomaticsub": True,
        "subtitleslangs": idiomas,
        "subtitlesformat": "best",
        "outtmpl": str(pasta_tmp / "%(id)s.%(ext)s"),
        "quiet": False,           # mostra erros reais (ex.: HTTP 429)
        "no_warnings": False,
        "sleep_interval_subtitles": 5,   # evita bloqueio por excesso de requisições
    }
    titulo, video_id = url, ""
    try:
        with yt_dlp.YoutubeDL(opcoes) as ydl:
            info = ydl.extract_info(url, download=True)
        titulo = info.get("title", url)
        video_id = info.get("id", "")
    except Exception as erro:
        # Mesmo com erro parcial (ex.: HTTP 429 em uma variante), arquivos
        # já baixados continuam no disco — vamos aproveitá-los.
        print(f"   (aviso: {erro})")
        m = re.search(r"(?:v=|youtu\.be/)([\w-]{11})", url)
        if m:
            video_id = m.group(1)
        with yt_dlp.YoutubeDL({"quiet": True, "skip_download": True}) as ydl:
            try:
                titulo = ydl.extract_info(url, download=False).get("title", url)
            except Exception:
                pass

    # Pega QUALQUER arquivo de legenda gerado para esse vídeo
    arquivos = sorted(pasta_tmp.glob(f"{video_id}.*"))
    arquivos = [a for a in arquivos if a.suffix in {".vtt", ".srt", ".ass", ".ttml", ".srv3", ".json3"}
                or a.suffixes[-1] in {".vtt", ".srt"}]
    if not arquivos:
        arquivos = sorted(p for p in pasta_tmp.glob(f"{video_id}*") if p.is_file())

    if arquivos:
        # Prefere arquivo em pt, depois en, depois o primeiro que houver
        def prioridade(p: Path) -> int:
            nome = p.name.lower()
            if ".pt" in nome: return 0
            if ".en" in nome: return 1
            return 2
        arquivos.sort(key=prioridade)
        bruto = arquivos[0].read_text(encoding="utf-8", errors="replace")
        return titulo, limpar_vtt_srt(bruto)

    return titulo, None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--lang", nargs="+", default=IDIOMAS_PADRAO)
    parser.add_argument("--saida", type=Path, default=Path("legendas.md"))
    parser.add_argument("--diagnostico", action="store_true",
                        help="Só listar os idiomas de legenda disponíveis em cada vídeo")
    args = parser.parse_args()

    if args.diagnostico:
        diagnostico(URLS)
        return

    secoes: list[str] = ["# Legendas dos vídeos\n"]

    with tempfile.TemporaryDirectory() as tmp:
        pasta_tmp = Path(tmp)
        for i, url in enumerate(URLS, 1):
            print(f"\n[{i}/{len(URLS)}] {url}")
            try:
                titulo, texto = baixar_legenda(url, args.lang, pasta_tmp)
            except Exception as erro:
                titulo, texto = url, None
                print(f"   ⚠️  Erro: {erro}")

            secoes.append(f"\n## {i}. {titulo}\n")
            secoes.append(f"🔗 {url}\n")
            if texto:
                secoes.append(f"\n{texto}\n")
                print(f"   ✅ OK: {titulo}")
            else:
                secoes.append("\n_(legenda não disponível para este vídeo)_\n")
                print(f"   ⚠️  Sem legenda: {titulo}")
            secoes.append("\n---\n")

    args.saida.write_text("\n".join(secoes), encoding="utf-8")
    print(f"\n✅ Arquivo gerado: {args.saida.resolve()}")


if __name__ == "__main__":
    main()