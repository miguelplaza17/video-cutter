# Comandos

> Sempre rode da raiz do projeto, com o venv ativo: `source .venv/bin/activate`

## Pipeline

```bash
# Processa todos os vídeos novos do canal (feed RSS) e publica
python3 -m src.main

# Processa um vídeo específico (ignora o feed)
python3 -m src.main --video "https://www.youtube.com/watch?v=XXXX"

# Gera os cortes SEM publicar no YouTube
python3 -m src.main --video "URL" --no-upload

# COM teaser de abertura (highlights em P&B + "AINDA NESSE VÍDEO")
python3 -m src.main --video "URL" --teaser

# SEM teaser de abertura
python3 -m src.main --video "URL" --no-teaser

# Sem flag, vale o que está em config.yaml → editing.teaser
```

As flags combinam livremente, ex.: `--video "URL" --no-upload --teaser`.

Os cortes ficam em `data/<video_id>/cortes/corte_NN.mp4`.

## Setup (uma vez só)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
brew install ffmpeg
```

- Chave do OpenRouter: arquivo `.env` na raiz (`OPENROUTER_API_KEY=...`)
- Som de finalização: `assets/end_sound.mp3`
- Moldura opcional: PNG com transparência, apontar em `config.yaml` → `editing.overlay`
- Upload: `client_secrets.json` na raiz (Google Cloud → YouTube Data API v3, OAuth Desktop)

## Manutenção

```bash
# Reprocessar um vídeo já processado: remova o ID dele de data/state.json

# Agendamento (ver plist de exemplo no README.md)
launchctl load ~/Library/LaunchAgents/com.miguelplaza.cortes.plist
launchctl unload ~/Library/LaunchAgents/com.miguelplaza.cortes.plist

# Log do agendamento
tail -f ~/Library/Logs/cortes.log
```
