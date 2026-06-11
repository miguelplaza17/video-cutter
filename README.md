# Cortes automáticos de YouTube

Pipeline que monitora um canal, baixa vídeos novos, analisa a legenda com LLM
(via OpenRouter) para encontrar trechos virais, corta com ffmpeg e publica no
seu canal.

## Etapas

1. **watcher** — lê o feed RSS do canal (sem gastar quota da API) e guarda os
   IDs já processados em `data/state.json`
2. **downloader** — `yt-dlp` baixa vídeo mp4 + legenda (pt/auto) em json3
3. **analyzer** — envia a transcrição timestampada ao OpenRouter e recebe JSON
   com os cortes. O LLM decide **quantos** cortes fazer e o **tamanho** ideal
   de cada um (de 30s a vários minutos), maximizando enquanto o assunto
   prevalecer.
4. **editor** — ffmpeg corta cada trecho com:
   - 7s de gordura antes e depois de cada corte
   - teaser animado na abertura: 2-3 highlights em P&B com "ainda nesse vídeo"
     deslizando suavemente (drawtext com fade/slide)
   - fade de imagem e áudio na entrada e saída
   - som de finalização mixado no final (`assets/end_sound.mp3`)
   - moldura/overlay PNG opcional (`editing.overlay` no config)
   - opcionalmente converte para 9:16 (`output_format: vertical`)
5. **uploader** — publica via YouTube Data API v3

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
brew install ffmpeg-full   # necessário para drawtext (texto animado)
brew link --overwrite ffmpeg-full
```

Copie o arquivo de ambiente e preencha sua chave:

```bash
cp .env.example .env
# edite .env com sua chave do OpenRouter
```

- Coloque seu som de finalização em `assets/end_sound.mp3`
- (Opcional) moldura PNG com transparência em `assets/moldura.png` e aponte em
  `config.yaml` → `editing.overlay`
- Edite `config.yaml`: `channel_id` do canal monitorado, modelo do OpenRouter,
  formato de saída etc.

### Upload (YouTube)

1. No Google Cloud Console, crie um projeto, ative a **YouTube Data API v3** e
   crie credenciais OAuth (tipo Desktop). Baixe como `client_secrets.json` na
   raiz do projeto.
2. Na primeira execução com upload, o navegador abre para autorizar; o token
   fica salvo em `token.json`.

Atenção: a quota padrão permite ~6 uploads/dia, e apps OAuth não verificados
pelo Google forçam os vídeos enviados a ficarem **privados**.

## Uso

```bash
python3 -m src.main                                  # processa vídeos novos do feed
python3 -m src.main --video "https://youtu.be/XXXX"  # testa com um vídeo específico
python3 -m src.main --no-upload                      # gera os cortes sem publicar

python3 -m src.main --video URL --reprocess          # pula download, usa legenda local + LLM
python3 -m src.main --video URL --reedit             # pula download e LLM, só re-edita com cuts.json

python3 -m src.main --teaser                         # força abertura com highlights
python3 -m src.main --no-teaser                      # desativa highlights
python3 -m src.main --video URL --config custom.yaml # configuração alternativa
```

Os cortes ficam em `data/<video_id>/cortes/`.

O resultado do LLM é salvo em `data/<video_id>/cuts.json`, permitindo re-edit
rápido sem chamar a API novamente.

## Configuração

Edite `config.yaml`:

| Chave | Descrição |
|-------|-----------|
| `channel_id` | ID do canal (começa com `UC...`) |
| `output_format` | `horizontal` (16:9) ou `vertical` (9:16) |
| `teaser` | Abre cada corte com highlights animados |
| `fade_seconds` | Duração do fade de entrada/saída |

## Agendamento (launchd)

Exemplo a cada 30 min — salve em
`~/Library/LaunchAgents/com.miguelplaza.cortes.plist`, ajuste os paths e rode
`launchctl load` nele:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.miguelplaza.cortes</string>
  <key>ProgramArguments</key>
  <array>
    <string>/Users/miguelplaza/Repositórios/Personal/Aulas estatistica Bia/.venv/bin/python</string>
    <string>-m</string><string>src.main</string>
  </array>
  <key>WorkingDirectory</key>
  <string>/Users/miguelplaza/Repositórios/Personal/Aulas estatistica Bia</string>
  <key>EnvironmentVariables</key>
  <dict><key>OPENROUTER_API_KEY</key><string>sk-or-...</string></dict>
  <key>StartInterval</key><integer>1800</integer>
  <key>StandardOutPath</key>
  <string>/Users/miguelplaza/Library/Logs/cortes.log</string>
  <key>StandardErrorPath</key>
  <string>/Users/miguelplaza/Library/Logs/cortes.log</string>
</dict>
</plist>
```
