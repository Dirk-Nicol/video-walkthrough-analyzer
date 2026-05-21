# CLAUDE.md

## What This Project Is

This is a Python CLI tool that extracts key frames and transcription from product walkthrough videos and packages them into a single PDF. The PDF is designed to be uploaded to a Claude project for competitive analysis — Claude can see the embedded screenshots and read the transcript.

## Architecture

Single-file Python script: `analyze_video.py`

Dependencies:
- **System**: ffmpeg, ffprobe (must be on PATH)
- **Python**: yt-dlp, reportlab, Pillow, openai-whisper (or faster-whisper as alternative)
- **Python version**: 3.9+

## Setup Instructions

When asked to set up this tool on a user's machine:

1. Check the operating system first. Adjust commands accordingly:
   - Windows: use `python` not `python3`, use `winget install ffmpeg` for ffmpeg, never use `chmod` or bash syntax like `&&`
   - macOS: use `brew install ffmpeg`, `python3`
   - Linux: use `sudo apt install ffmpeg`, `python3`

2. Check if ffmpeg is installed: run `ffmpeg -version`
   - If not installed, install it using the OS-appropriate method above

3. Check if Python is available: run `python --version` or `python3 --version`

4. Install Python dependencies:
   - Windows: `python -m pip install yt-dlp reportlab Pillow openai-whisper`
   - macOS/Linux: `pip install yt-dlp reportlab Pillow openai-whisper`
   - If pip fails with "externally managed environment": add `--break-system-packages` flag

5. Verify setup by running: `python analyze_video.py --help`

## Usage Patterns

```
# Basic usage — analyze a local video file
python analyze_video.py <video_file.mp4>

# Analyze a YouTube video
python analyze_video.py "https://www.youtube.com/watch?v=..."

# Better transcription (recommended for most videos)
python analyze_video.py <video_file.mp4> --whisper-model small

# More frames captured (for fast-paced demos)
python analyze_video.py <video_file.mp4> --threshold 0.2 --interval 5

# Fewer frames (for long videos or smaller PDF)
python analyze_video.py <video_file.mp4> --max-frames 25 --threshold 0.4

# Skip transcription entirely (screenshots only)
python analyze_video.py <video_file.mp4> --no-transcribe
```

## Output

The tool creates a directory `./analysis_<filename>/` containing:
- `<filename>_analysis.pdf` — the main deliverable, upload this to Claude project knowledge
- `frames/` — individual PNG screenshots (intermediate, not needed for upload)
- `transcript.json` — raw transcript data
- `transcript.txt` — plain text transcript

The PDF is the only file the user needs. It contains all screenshots embedded as images, one per page, with timestamp and narration text.

## Common Issues and Fixes

- **Transcription shows repeated "you" or gibberish**: The Whisper `base` model is too small. Rerun with `--whisper-model small` or `--whisper-model medium`.
- **PDF is too large (>30MB)**: Reduce frames with `--max-frames 25` or increase threshold with `--threshold 0.4`.
- **ffmpeg not found after install on Windows**: User needs to close and reopen their terminal/PowerShell so the PATH updates.
- **pip not found on Windows**: Use `python -m pip install ...` instead of `pip install ...`.
- **No audio in video**: Use `--no-transcribe` flag. The screenshots alone are still useful for Claude analysis.

## After Running

Tell the user:
1. The PDF is at: `./analysis_<name>/<name>_analysis.pdf`
2. Open their Claude project → Project Knowledge → upload the PDF
3. Start a conversation and ask Claude to analyze the competitor walkthrough
