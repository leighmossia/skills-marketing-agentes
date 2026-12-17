# video-use install

First-time install or reconnect. For daily editing, read `SKILL.md`. Always read `helpers/`: that's where the scripts live.

This folder is an adapted version of [browser-use/video-use](https://github.com/browser-use/video-use). Do not replace it with a clone of the original: the original uses another transcription provider and does not have several helpers used here.

Four things must exist on the machine:

1. This whole folder, in the skills directory of your agent.
2. `ffmpeg` and `ffprobe` on `$PATH` (plus optional `yt-dlp` for online sources).
3. The Python runtime, outside the skill folder.
4. An AssemblyAI API key.

## Steps

### 1. Put the folder where your agent finds it

Copy or symlink the **whole folder**, not just `SKILL.md`: `helpers/`, `models/` and `references/` must sit next to it.

- **OpenBot:** ask the agent to register this folder as a local skill.
- **Claude Code:** `~/.claude/skills/video-use`
- **Codex:** `${CODEX_HOME:-$HOME/.codex}/skills/video-use`
- **Another agent:** its own skills directory, or a line in its instructions pointing at this `SKILL.md`.

### 2. Install the Python runtime

With [uv](https://docs.astral.sh/uv/):

```bash
skill_dir=<path to this folder>
UV_PROJECT_ENVIRONMENT="$HOME/.local/share/video-use/venv" \
  uv sync --frozen --no-dev --no-install-project --python 3.12 --project "$skill_dir"
```

Without uv:

```bash
python3 -m venv "$HOME/.local/share/video-use/venv"
"$HOME/.local/share/video-use/venv/bin/pip" install requests pillow "numpy>=1.24" "onnxruntime>=1.16.1,<2"
```

PyTorch is not required. `VIDEO_USE_PYTHON` points the launcher at another interpreter. On Windows, the default runtime is `%USERPROFILE%\.local\share\video-use\venv`.

### 3. Install ffmpeg

```bash
# macOS
command -v ffmpeg >/dev/null || brew install ffmpeg
# Debian / Ubuntu
# sudo apt-get update && sudo apt-get install -y ffmpeg
# Arch
# sudo pacman -S ffmpeg
```

If the command needs a password, show the user the exact command and wait. Install `yt-dlp`, HyperFrames, Remotion or Manim only when a project needs them. HyperFrames needs Node.js 22+.

### 4. AssemblyAI API key

Create an account and a key in the [AssemblyAI dashboard](https://www.assemblyai.com/dashboard/). It is a paid service: check the current price and free credits there.

The helpers read `ASSEMBLYAI_API_KEY` from the environment, then from a `.env` file in this folder, then from `.env` in the current directory. To use the file:

```bash
cp -n .env.example .env && chmod 600 .env   # then the user fills in the value
```

Never ask for the key in chat, echo it, or commit `.env`. On OpenBot, prefer the agent's key vault and export the variable when calling a helper.

Sanity check, without spending credits. `200` means the key works; `401` means it must be corrected:

```bash
printf 'header = "authorization: %s"\n' "$ASSEMBLYAI_API_KEY" |
  curl -s -o /dev/null -w '%{http_code}\n' -K - 'https://api.assemblyai.com/v2/transcript?limit=1'
```

`OPENAI_API_KEY` is optional. It is used only by `range_gates.py --second-asr openai`, for a second transcript of doubtful ranges.

### 5. Verify

```bash
bash run-python.sh helpers/timeline_view.py --help >/dev/null && echo "helpers OK"
bash run-python.sh helpers/vad.py --help >/dev/null && echo "VAD helper OK"
bash run-python.sh -m unittest discover -s tests
ffprobe -version | head -1
```

The tests use synthetic media and make no API calls. Never run a transcription as part of the install: it costs money.

### 6. Hand off

Tell the user where the skill is, that raw footage goes in any folder, that outputs land in `<videos_dir>/edit/`, and that a good first message is *"inventory these takes and propose a strategy."*
