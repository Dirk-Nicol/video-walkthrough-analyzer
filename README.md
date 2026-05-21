# Video Walkthrough Analyzer

**Turn competitor product walkthrough videos into structured analysis documents for Claude.**

Claude can't watch videos. This tool extracts key frames + narration from any product walkthrough and packages them into a single PDF. Upload it to a Claude project and get full competitive analysis.

One command. One PDF. Full insight.

---

## Get Started

### Option A: Hand it to Claude Code (recommended)

Clone this repo, open it in Claude Code, and say:

> **"Set up this video analysis tool on my machine and make sure everything is installed correctly."**

Claude Code will read the `CLAUDE.md` file, detect your OS, install dependencies, and verify the setup. Done.

Then to analyze a video:

> **"Analyze the video `competitor_demo.mp4` in my Downloads folder. Use the small whisper model for better transcription."**

### Option B: Hand it to any AI coding assistant

Copy the contents of `CLAUDE.md` into your AI assistant's context, then ask it to set up and run the tool. The `CLAUDE.md` file contains everything an LLM needs: dependencies, OS-specific instructions, usage patterns, and troubleshooting.

### Option C: Set it up yourself

```bash
# Install ffmpeg (macOS: brew, Ubuntu: apt, Windows: winget install ffmpeg)
# Then:
pip install yt-dlp reportlab Pillow openai-whisper
python analyze_video.py walkthrough.mp4
```

---

## What It Does

You point it at a video file (or YouTube URL). It:

1. **Detects scene changes** — captures frames when the screen actually changes (page navigations, modals, new features)
2. **Adds interval sampling** — also grabs frames at regular intervals as a safety net
3. **Deduplicates** — merges both sets, removes near-identical frames
4. **Transcribes narration** — uses OpenAI Whisper to produce timestamped text
5. **Generates a single PDF** — each page shows a screenshot + what was being said at that moment

Upload the PDF to a Claude project → ask Claude to analyze it → get structured competitive intelligence.

---

## Prompts for Analysis

After uploading your PDF to a Claude project, try:

> "List every product feature visible in the screenshots, with screen numbers."

> "Analyze the onboarding flow. What steps does a new user go through?"

> "What UI patterns and design system are they using? Strengths and weaknesses?"

> "Based on the transcript, what value propositions do they emphasize?"

> "Compare this product's approach against [OUR PRODUCT]. Where are the gaps?"

> "Map the user journey. What are the key decision points?"

---

## Prompts for Customization

Want to modify the tool? Give Claude Code a prompt:

> "Modify the analyzer to also extract any visible URLs from the screenshots using OCR."

> "Add a flag that outputs a markdown file instead of PDF."

> "Add support for splitting long videos into chapters before analysis."

> "Create a batch mode that processes all .mp4 files in a folder."

The codebase is a single Python file — easy for any LLM to read, understand, and modify.

---

## Options Reference

| Flag | Default | What it does |
|------|---------|-------------|
| `--whisper-model` | `base` | Transcription quality: `tiny` / `base` / `small` / `medium` / `large` |
| `--threshold` | `0.3` | Scene sensitivity (lower = more frames) |
| `--interval` | `10` | Safety net frame interval in seconds |
| `--max-frames` | `40` | Cap on frames in the PDF |
| `--no-transcribe` | — | Skip audio transcription |
| `--frames-only` | — | Screenshots only, no audio processing |

**Tip:** If transcription produces gibberish or repeated words, use `--whisper-model small` or `medium`.

---

## How This Repo Is Structured

```
├── analyze_video.py    # The tool (single file, ~600 lines)
├── requirements.txt    # Python dependencies
├── CLAUDE.md           # Machine-readable instructions for AI agents
├── README.md           # You're reading this
├── LICENSE             # MIT
└── .gitignore
```

`CLAUDE.md` is the key innovation here. It contains setup instructions, usage patterns, OS-specific guidance, and troubleshooting — all written for an LLM to act on, not just a human to read. Claude Code reads it automatically. Other AI coding tools can use it as context.

---

## Why a Single PDF?

Claude projects limit you to 20 files per chat upload. A single PDF containing all screenshots sidesteps this entirely. Claude can see every embedded image and read all the text — screenshots, narration, and transcript in one file, one upload.

---

## The Bigger Idea

This repo is an experiment in **prompt-first code distribution**. Instead of writing documentation for humans to interpret and execute, the instructions are structured so an AI agent can read them and just do the work.

You shouldn't need to understand Python, pip, or ffmpeg to use this tool. You should be able to say *"set this up and analyze my video"* and have it happen.

The `CLAUDE.md` file is the interface. The code is the implementation. The prompts in this README are the user manual.

---

## License

MIT — see [LICENSE](LICENSE)

## Credits

Built during a conversation with [Claude](https://claude.ai) as a bridge between video content and Claude's analysis capabilities.
