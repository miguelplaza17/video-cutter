"""Analisa a transcrição via OpenRouter e retorna os cortes com maior potencial viral."""

import json
import re

import requests

PROMPT = """Você é um editor especialista em cortes virais para redes sociais.

Abaixo está a transcrição timestampada de um vídeo do YouTube intitulado "{title}".

Identifique QUANTOS trechos com potencial de viralização você achar que valem a
pena. Não há limite — pode ser 1, 5, 10 ou mais. Cada corte deve ter:
- Gancho forte nos primeiros segundos (frase polêmica, curiosa ou emocional)
- Arco completo: o trecho faz sentido sozinho, sem contexto externo
- DURAÇÃO: maximize ao máximo a duração de cada corte. Estenda o início e o fim
  o quanto for possível DESDE QUE o assunto principal do trecho permaneça o mesmo.
  Inclua contexto, introduções e desfechos — quanto mais longo melhor, desde que
  o tema central não mude. Prefira cortes de 1 a 5 minutos quando possível.
- Comece e termine em fronteiras naturais de fala (não corte palavras no meio)

Para cada corte, selecione também 2 ou 3 "highlights": falas CURTÍSSIMAS (2 a 6
segundos cada) de altíssimo impacto retiradas de dentro do próprio corte —
frases de efeito, afirmações chocantes ou momentos de pico emocional. Eles
serão usados como teaser na abertura do vídeo. Cada highlight deve conter uma
frase completa e impactante por si só.

Responda APENAS com JSON válido, no formato:
{{
  "cuts": [
    {{
      "start": "HH:MM:SS",
      "end": "HH:MM:SS",
      "title": "título chamativo para o corte (máx 80 chars)",
      "reason": "por que esse trecho tem potencial viral",
      "highlights": [
        {{"start": "HH:MM:SS", "end": "HH:MM:SS"}}
      ]
    }}
  ]
}}

TRANSCRIÇÃO:
{transcript}
"""


def find_cuts(transcript_text: str, video_title: str, cfg: dict) -> list[dict]:
    orc = cfg["openrouter"]
    prompt = PROMPT.format(
        title=video_title,
        transcript=transcript_text,
    )
    resp = requests.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {orc['api_key']}",
            "Content-Type": "application/json",
        },
        json={
            "model": orc["model"],
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.3,
        },
        timeout=300,
    )
    resp.raise_for_status()
    content = resp.json()["choices"][0]["message"]["content"]
    data = _extract_json(content)

    cuts = []
    for cut in data["cuts"]:
        start = _to_seconds(cut["start"])
        end = _to_seconds(cut["end"])
        if end <= start:
            continue
        highlights = []
        for h in cut.get("highlights", []):
            hs, he = _to_seconds(h["start"]), _to_seconds(h["end"])
            if he > hs:
                highlights.append({"start": hs, "end": he})
        cuts.append(
            {
                "start": start,
                "end": end,
                "title": cut["title"].strip(),
                "reason": cut.get("reason", "").strip(),
                "highlights": highlights,
            }
        )
    return cuts


def _extract_json(text: str) -> dict:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError(f"LLM não retornou JSON:\n{text}")
    return json.loads(match.group(0))


def _to_seconds(ts: str) -> float:
    parts = [float(p) for p in ts.strip().split(":")]
    while len(parts) < 3:
        parts.insert(0, 0.0)
    h, m, s = parts
    return h * 3600 + m * 60 + s
