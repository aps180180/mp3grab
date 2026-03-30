# mp3grab

Baixe áudio do YouTube como MP3 (ou M4A, OGG, WAV) direto pelo app desktop ou pela linha de comando.

![Python](https://img.shields.io/badge/Python-3.11%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)

---

## Funcionalidades

- Interface desktop com janela nativa (Windows)
- Download de vídeos avulsos e **playlists completas**
- Barra de progresso em tempo real por faixa e por playlist
- Suporte a múltiplos formatos: MP3, M4A, OGG, WAV
- Escolha de qualidade: 128 / 192 / 320 kbps ou melhor disponível
- Tema claro e escuro
- CLI para uso no terminal
- Histórico de downloads persistido em JSON

## Screenshots

| Vídeo avulso | Playlist |
|---|---|
| Barra de progresso individual | Card de playlist com contador `X / N baixados` + cards filhos |

---

## Pré-requisitos

- Python 3.11+
- [ffmpeg](https://ffmpeg.org/) no PATH
  ```bash
  winget install Gyan.FFmpeg   # Windows
  brew install ffmpeg           # macOS
  sudo apt install ffmpeg       # Linux
  ```
- Windows: Edge WebView2 Runtime (já incluso no Windows 11)

---

## Instalação

```bash
git clone https://github.com/aps180180/mp3grab.git
cd mp3grab
bash setup.sh
```

O script cria o ambiente virtual e instala as dependências automaticamente.

Ative o ambiente:

```bash
# Linux / macOS
source .venv/bin/activate

# Windows
.venv\Scripts\activate
```

---

## Uso

### App desktop

```bash
python -m desktop.main
```

Cole uma URL do YouTube (vídeo ou playlist), escolha qualidade e formato, e clique em **Baixar**.

### CLI

```bash
# Download básico
python -m cli.main download https://youtube.com/watch?v=...

# Qualidade e formato específicos
python -m cli.main download https://youtube.com/watch?v=... --quality 320 --format m4a

# Ver opções
python -m cli.main --help
```

---

## Formatos e qualidades disponíveis

| Formato | Extensão |
|---------|----------|
| MP3 | `.mp3` |
| M4A (AAC) | `.m4a` |
| OGG Vorbis | `.ogg` |
| WAV | `.wav` |

| Qualidade | Bitrate |
|-----------|---------|
| Melhor disponível | — |
| Alta | 320 kbps |
| Média | 192 kbps |
| Baixa | 128 kbps |

---

## Arquitetura

```
mp3grab/
├── extractor/       # Core: wrapper yt-dlp, config, exceções
├── api/             # FastAPI: REST + SSE; serve o frontend
├── desktop/         # Inicia a API em thread, abre janela pywebview
├── cli/             # CLI com Click + Rich
├── frontend/        # SPA single-file (HTML/CSS/JS)
├── tests/           # Testes automatizados (pytest)
├── data/            # downloads.json (histórico)
└── downloads/       # Arquivos de áudio gerados
```

O progresso é transmitido via **Server-Sent Events (SSE)**, então a interface atualiza em tempo real sem polling.

---

## Testes

```bash
pytest tests/ -v
```

---

## Dependências principais

| Pacote | Função |
|--------|--------|
| yt-dlp | Extração e download do YouTube |
| ffmpeg | Conversão de áudio |
| FastAPI + Uvicorn | API e SSE |
| pywebview | Janela nativa desktop |
| Click + Rich | CLI interativo |
| Pydantic | Schemas e validação |
