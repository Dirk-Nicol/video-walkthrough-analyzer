#!/usr/bin/env python3
"""
Competitor Video Walkthrough Analyzer
======================================
Extracts key frames + transcript from product walkthrough videos,
then packages everything into a SINGLE PDF ready to upload to a Claude project.

Usage:
    python analyze_video.py <video_file_or_youtube_url> [options]

Examples:
    python analyze_video.py walkthrough.mp4
    python analyze_video.py "https://www.youtube.com/watch?v=..." 
    python analyze_video.py demo.mp4 --interval 5 --threshold 0.25
    python analyze_video.py demo.mp4 --no-transcribe
    python analyze_video.py demo.mp4 --max-frames 30

Requirements:
    pip install yt-dlp reportlab Pillow openai-whisper
    + ffmpeg installed on system
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import timedelta
from pathlib import Path


# ─── Dependency Checks ─────────────────────────────────────────

def check_dependencies():
    """Check that required tools are installed."""
    missing = []
    if not shutil.which("ffmpeg"):
        missing.append("ffmpeg  -> Install: https://ffmpeg.org/download.html")
    if not shutil.which("ffprobe"):
        missing.append("ffprobe -> Comes with ffmpeg")
    try:
        from reportlab.lib.pagesizes import letter  # noqa: F401
    except ImportError:
        missing.append("reportlab -> pip install reportlab")
    try:
        from PIL import Image  # noqa: F401
    except ImportError:
        missing.append("Pillow -> pip install Pillow")
    if missing:
        print("Missing required dependencies:")
        for m in missing:
            print(f"   - {m}")
        sys.exit(1)


def check_whisper():
    """Check if whisper is available for transcription."""
    try:
        import whisper  # noqa: F401
        return "openai-whisper"
    except ImportError:
        pass
    try:
        from faster_whisper import WhisperModel  # noqa: F401
        return "faster-whisper"
    except ImportError:
        pass
    return None


# ─── Video Utilities ───────────────────────────────────────────

def download_video(url, output_dir):
    """Download video from YouTube or other supported sites."""
    try:
        import yt_dlp
    except ImportError:
        print("yt-dlp not installed. Install with: pip install yt-dlp")
        sys.exit(1)
    print(f"Downloading video from: {url}")
    output_path = os.path.join(output_dir, "source_video.mp4")
    ydl_opts = {
        'format': 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best',
        'outtmpl': output_path,
        'merge_output_format': 'mp4',
        'quiet': False,
        'no_warnings': True,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        title = info.get('title', 'Unknown Video')
        duration = info.get('duration', 0)
    print(f"   Downloaded: {title} ({format_time(duration)})")
    return output_path, title


def get_video_info(video_path):
    """Get video metadata using ffprobe."""
    cmd = [
        "ffprobe", "-v", "quiet", "-print_format", "json",
        "-show_format", "-show_streams", video_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    info = json.loads(result.stdout)
    duration = float(info["format"].get("duration", 0))
    video_stream = next(
        (s for s in info["streams"] if s["codec_type"] == "video"), None
    )
    width = int(video_stream["width"]) if video_stream else 0
    height = int(video_stream["height"]) if video_stream else 0
    fps = eval(video_stream.get("r_frame_rate", "30/1")) if video_stream else 30
    return {
        "duration": duration, "width": width, "height": height,
        "fps": fps, "filename": os.path.basename(video_path),
    }


def format_time(seconds):
    """Format seconds into MM:SS or HH:MM:SS."""
    total = int(seconds)
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


# ─── Frame Extraction ──────────────────────────────────────────

def extract_frames_scene_detection(video_path, threshold=0.3, min_interval=2.0):
    """Detect scene change timestamps using ffmpeg."""
    print(f"Detecting scene changes (threshold: {threshold})...")
    cmd = [
        "ffmpeg", "-i", video_path,
        "-vf", f"select='gt(scene,{threshold})',showinfo",
        "-vsync", "vfr", "-f", "null", "-"
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    scene_times = []
    for line in result.stderr.split("\n"):
        if "pts_time:" in line:
            match = re.search(r"pts_time:(\d+\.?\d*)", line)
            if match:
                scene_times.append(float(match.group(1)))
    print(f"   Found {len(scene_times)} scene changes")
    filtered = []
    last_time = -min_interval
    for t in scene_times:
        if t - last_time >= min_interval:
            filtered.append(t)
            last_time = t
    print(f"   After filtering (min {min_interval}s gap): {len(filtered)} frames")
    return filtered


def extract_frames_interval(duration, interval=10.0):
    """Generate timestamps at fixed intervals."""
    times = []
    t = 0.0
    while t < duration:
        times.append(t)
        t += interval
    return times


def deduplicate_timestamps(scene_times, interval_times, min_gap=3.0):
    """Merge scene + interval timestamps, removing near-duplicates."""
    all_times = set()
    for t in scene_times:
        all_times.add(round(t, 1))
    for t in interval_times:
        t_rounded = round(t, 1)
        if not any(abs(t_rounded - existing) < min_gap for existing in all_times):
            all_times.add(t_rounded)
    return sorted(all_times)


def capture_frames_at_timestamps(video_path, output_dir, timestamps):
    """Capture frames at specific timestamps. Returns list of (path, timestamp)."""
    frames_dir = os.path.join(output_dir, "frames")
    os.makedirs(frames_dir, exist_ok=True)
    frames = []
    for i, ts in enumerate(sorted(timestamps)):
        output_path = os.path.join(
            frames_dir,
            f"frame_{i+1:04d}_{format_time(ts).replace(':', '-')}.png"
        )
        cmd = [
            "ffmpeg", "-ss", str(ts), "-i", video_path,
            "-vframes", "1", "-q:v", "2", "-y", output_path
        ]
        subprocess.run(cmd, capture_output=True, text=True)
        if os.path.exists(output_path):
            frames.append((output_path, ts))
    return frames


def select_best_frames(frames, max_frames):
    """Select an evenly-spaced subset if we have more than max_frames."""
    if len(frames) <= max_frames:
        return frames
    print(f"   Selecting best {max_frames} frames from {len(frames)} candidates...")
    if max_frames < 2:
        return [frames[0]]
    step = (len(frames) - 1) / (max_frames - 1)
    selected_indices = set()
    for i in range(max_frames):
        idx = round(i * step)
        selected_indices.add(min(idx, len(frames) - 1))
    return [frames[i] for i in sorted(selected_indices)]


# ─── Audio / Transcription ─────────────────────────────────────

def extract_audio(video_path, output_dir):
    """Extract audio track from video as WAV."""
    audio_path = os.path.join(output_dir, "audio.wav")
    print("Extracting audio track...")
    cmd = [
        "ffmpeg", "-i", video_path,
        "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1",
        "-y", audio_path
    ]
    subprocess.run(cmd, capture_output=True, text=True)
    if os.path.exists(audio_path) and os.path.getsize(audio_path) > 1000:
        print("   Audio extracted successfully")
        return audio_path
    else:
        print("   No audio track found in video")
        return None


def transcribe_whisper(audio_path, whisper_type, model_size="base"):
    """Transcribe audio using Whisper."""
    print(f"Transcribing with {whisper_type} (model: {model_size})...")
    print("   (First run downloads the model — may take a minute)")
    segments = []
    if whisper_type == "openai-whisper":
        import whisper
        model = whisper.load_model(model_size)
        result = model.transcribe(audio_path, verbose=False)
        for seg in result["segments"]:
            segments.append({
                "start": seg["start"], "end": seg["end"],
                "text": seg["text"].strip()
            })
    elif whisper_type == "faster-whisper":
        from faster_whisper import WhisperModel
        model = WhisperModel(model_size, compute_type="int8")
        segs, _ = model.transcribe(audio_path)
        for seg in segs:
            segments.append({
                "start": seg.start, "end": seg.end,
                "text": seg.text.strip()
            })
    print(f"   Transcribed {len(segments)} segments")
    return segments


# ─── PDF Generation ────────────────────────────────────────────

def generate_pdf_bundle(video_info, frames, transcript_segments, output_dir, video_title=None):
    """
    Generate a single PDF with all screenshots + transcript.
    One file to upload to Claude project knowledge.
    
    Layout: each frame gets its own page with the screenshot,
    timestamp, and narration from that moment.
    Final pages contain the full transcript and analysis prompts.
    """
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.units import inch
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.colors import HexColor
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer,
        Image as RLImage, PageBreak, KeepTogether
    )
    from PIL import Image as PILImage

    title = video_title or video_info["filename"]
    safe_title = re.sub(r'[^\w\s-]', '', title).strip().replace(' ', '_')[:50]
    pdf_path = os.path.join(output_dir, f"{safe_title}_analysis.pdf")

    print(f"Generating PDF bundle...")

    doc = SimpleDocTemplate(
        pdf_path, pagesize=letter,
        leftMargin=0.75*inch, rightMargin=0.75*inch,
        topMargin=0.75*inch, bottomMargin=0.75*inch
    )
    usable_width = letter[0] - 1.5 * inch

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        'VideoTitle', parent=styles['Title'],
        fontSize=20, spaceAfter=6, textColor=HexColor('#1a1a2e')
    )
    meta_style = ParagraphStyle(
        'Meta', parent=styles['Normal'],
        fontSize=10, textColor=HexColor('#555555'), spaceAfter=2
    )
    screen_header_style = ParagraphStyle(
        'ScreenHeader', parent=styles['Heading2'],
        fontSize=14, spaceBefore=12, spaceAfter=6,
        textColor=HexColor('#1a1a2e'),
    )
    narration_style = ParagraphStyle(
        'Narration', parent=styles['Normal'],
        fontSize=10, leftIndent=12, rightIndent=12,
        spaceBefore=4, spaceAfter=4,
        textColor=HexColor('#333333'),
        backColor=HexColor('#f5f5f5'),
        borderPadding=(8, 8, 8, 8),
    )
    timestamp_style = ParagraphStyle(
        'Timestamp', parent=styles['Normal'],
        fontSize=9, textColor=HexColor('#888888'), spaceAfter=2
    )
    transcript_header_style = ParagraphStyle(
        'TranscriptHeader', parent=styles['Heading1'],
        fontSize=18, spaceBefore=20, spaceAfter=12,
        textColor=HexColor('#1a1a2e')
    )
    transcript_style = ParagraphStyle(
        'Transcript', parent=styles['Normal'],
        fontSize=10, spaceBefore=2, spaceAfter=2,
        textColor=HexColor('#333333')
    )
    prompt_style = ParagraphStyle(
        'Prompt', parent=styles['Normal'],
        fontSize=10, leftIndent=12, spaceBefore=4, spaceAfter=4,
        textColor=HexColor('#1a4d2e'), backColor=HexColor('#eef7ee'),
        borderPadding=(6, 6, 6, 6),
    )

    story = []

    # ── Title Page ─────────────────────────────────────────
    story.append(Spacer(1, 1.5*inch))
    story.append(Paragraph("Competitor Video Analysis", title_style))
    story.append(Spacer(1, 6))
    story.append(Paragraph(title, ParagraphStyle(
        'Subtitle', parent=styles['Heading2'],
        fontSize=16, textColor=HexColor('#444444')
    )))
    story.append(Spacer(1, 24))
    story.append(Paragraph(f"Duration: {format_time(video_info['duration'])}", meta_style))
    story.append(Paragraph(f"Resolution: {video_info['width']}x{video_info['height']}", meta_style))
    story.append(Paragraph(f"Key Frames Captured: {len(frames)}", meta_style))
    story.append(Paragraph(f"Transcript Segments: {len(transcript_segments)}", meta_style))
    story.append(Spacer(1, 36))
    story.append(Paragraph(
        "This document contains every key screen captured from the video "
        "walkthrough, paired with the narration at each moment. Upload this "
        "single PDF to a Claude project for competitive analysis.",
        styles['Normal']
    ))
    story.append(PageBreak())

    # ── Screen-by-Screen Pages ─────────────────────────────
    for i, (frame_path, timestamp) in enumerate(frames):
        screen_elements = []

        screen_elements.append(Paragraph(
            f"Screen {i+1} of {len(frames)}  |  {format_time(timestamp)}",
            screen_header_style
        ))

        # Screenshot — scale to fit width, cap height
        try:
            pil_img = PILImage.open(frame_path)
            img_w, img_h = pil_img.size
            scale = usable_width / img_w
            display_w = usable_width
            display_h = img_h * scale
            max_img_height = 5 * inch
            if display_h > max_img_height:
                display_h = max_img_height
                display_w = img_w * (max_img_height / img_h)
            rl_image = RLImage(frame_path, width=display_w, height=display_h)
            screen_elements.append(rl_image)
        except Exception as e:
            screen_elements.append(Paragraph(f"[Image error: {e}]", meta_style))

        screen_elements.append(Spacer(1, 8))

        # Find narration near this timestamp
        nearby_text = []
        for seg in transcript_segments:
            if abs(seg["start"] - timestamp) < 8 or (seg["start"] <= timestamp <= seg["end"]):
                nearby_text.append(f"[{format_time(seg['start'])}] {seg['text']}")

        if nearby_text:
            screen_elements.append(Paragraph("<b>Narration:</b>", timestamp_style))
            combined = "<br/>".join(nearby_text)
            screen_elements.append(Paragraph(combined, narration_style))
        else:
            screen_elements.append(Paragraph(
                "<i>No narration at this point in the video</i>", timestamp_style
            ))

        story.append(KeepTogether(screen_elements))
        story.append(Spacer(1, 16))

        # Each screen gets its own page for clarity
        if i < len(frames) - 1:
            story.append(PageBreak())

    # ── Full Transcript ────────────────────────────────────
    story.append(PageBreak())
    story.append(Paragraph("Full Transcript", transcript_header_style))
    story.append(Spacer(1, 8))

    if transcript_segments:
        for seg in transcript_segments:
            story.append(Paragraph(
                f"<b>[{format_time(seg['start'])}]</b> {seg['text']}",
                transcript_style
            ))
    else:
        story.append(Paragraph(
            "No transcript available. Video may not have audio, "
            "or transcription was skipped with --no-transcribe.",
            transcript_style
        ))

    # ── Suggested Analysis Prompts ─────────────────────────
    story.append(PageBreak())
    story.append(Paragraph("Suggested Analysis Prompts", transcript_header_style))
    story.append(Spacer(1, 8))
    story.append(Paragraph(
        "Use these prompts with Claude after uploading this PDF:",
        styles['Normal']
    ))
    story.append(Spacer(1, 8))

    prompts = [
        "<b>Feature Inventory:</b> Review every screenshot and the transcript. "
        "List every product feature shown, noting the screen number and description.",

        "<b>UX Analysis:</b> Analyze the UI patterns, navigation flow, and design "
        "choices visible in the screenshots. What design system are they using? "
        "Strengths and weaknesses?",

        "<b>Messaging Analysis:</b> Based on the transcript, what value propositions "
        "and positioning language does this competitor emphasize? What pain points "
        "do they address?",

        "<b>Competitive Comparison:</b> Compare the features and approach shown here "
        "against [YOUR PRODUCT]. Where do they lead? Where do we lead? What gaps?",

        "<b>User Journey Map:</b> Based on the walkthrough sequence, map out the "
        "user journey. What are the key decision points and what actions does the "
        "UI guide users toward?",
    ]

    for p in prompts:
        story.append(Paragraph(p, prompt_style))
        story.append(Spacer(1, 6))

    # ── Build ──────────────────────────────────────────────
    doc.build(story)

    file_size_mb = os.path.getsize(pdf_path) / (1024 * 1024)
    print(f"   PDF generated: {pdf_path} ({file_size_mb:.1f} MB)")

    if file_size_mb > 28:
        print(f"   WARNING: PDF is {file_size_mb:.1f}MB — close to Claude's 30MB limit!")
        print(f"   Try: --max-frames 25 or --threshold 0.4 to reduce size")

    return pdf_path


# ─── Main ──────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Extract frames + transcript from competitor walkthrough videos, "
                    "bundled into a single PDF for Claude project upload.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python analyze_video.py walkthrough.mp4
  python analyze_video.py "https://youtube.com/watch?v=..."
  python analyze_video.py demo.mp4 --max-frames 25
  python analyze_video.py demo.mp4 --threshold 0.2 --interval 5
  python analyze_video.py demo.mp4 --no-transcribe
        """
    )

    parser.add_argument("source", help="Video file path or YouTube URL")
    parser.add_argument("-o", "--output", default=None,
                        help="Output directory (default: ./analysis_<filename>)")
    parser.add_argument("-t", "--threshold", type=float, default=0.3,
                        help="Scene detection sensitivity 0.0-1.0 (lower=more, default: 0.3)")
    parser.add_argument("-i", "--interval", type=float, default=10.0,
                        help="Safety net interval in seconds (default: 10)")
    parser.add_argument("--min-gap", type=float, default=3.0,
                        help="Minimum gap between frames in seconds (default: 3)")
    parser.add_argument("--max-frames", type=int, default=40,
                        help="Max frames to include in PDF (default: 40)")
    parser.add_argument("--whisper-model", default="base",
                        choices=["tiny", "base", "small", "medium", "large"],
                        help="Whisper model size (default: base)")
    parser.add_argument("--no-transcribe", action="store_true",
                        help="Skip audio transcription")
    parser.add_argument("--frames-only", action="store_true",
                        help="Only extract frames, skip audio entirely")

    args = parser.parse_args()

    # ─── Dependency checks ─────────────────────────────────
    check_dependencies()

    whisper_type = None
    if not args.no_transcribe and not args.frames_only:
        whisper_type = check_whisper()
        if not whisper_type:
            print("Whisper not installed. Transcription will be skipped.")
            print("   Install with: pip install openai-whisper")
            print("   Or faster:    pip install faster-whisper\n")

    # ─── Source handling ───────────────────────────────────
    video_title = None
    is_url = args.source.startswith(("http://", "https://"))

    if is_url:
        tmp_dir = tempfile.mkdtemp()
        video_path, video_title = download_video(args.source, tmp_dir)
    else:
        video_path = args.source
        if not os.path.exists(video_path):
            print(f"File not found: {video_path}")
            sys.exit(1)

    # ─── Output directory ──────────────────────────────────
    if args.output:
        output_dir = args.output
    else:
        base_name = Path(video_path).stem if not is_url else "video"
        output_dir = f"./analysis_{base_name}"
    os.makedirs(output_dir, exist_ok=True)

    # ─── Video info ────────────────────────────────────────
    print(f"\nAnalyzing: {video_path}")
    video_info = get_video_info(video_path)
    print(f"   Duration: {format_time(video_info['duration'])}")
    print(f"   Resolution: {video_info['width']}x{video_info['height']}\n")

    # ─── PHASE 1: Frame Extraction ─────────────────────────
    print("=" * 50)
    print("PHASE 1: Frame Extraction")
    print("=" * 50)

    scene_times = extract_frames_scene_detection(
        video_path, threshold=args.threshold, min_interval=args.min_gap
    )

    print(f"Adding interval safety net (every {args.interval}s)...")
    interval_times = extract_frames_interval(
        video_info["duration"], interval=args.interval
    )

    all_times = deduplicate_timestamps(
        scene_times, interval_times, min_gap=args.min_gap
    )
    print(f"Total unique timestamps: {len(all_times)}")

    print("   Extracting frames...")
    frames = capture_frames_at_timestamps(video_path, output_dir, all_times)
    print(f"   Captured {len(frames)} frames")

    # Select best subset if over the limit
    frames = select_best_frames(frames, args.max_frames)
    print(f"   Using {len(frames)} frames for PDF\n")

    # ─── PHASE 2: Audio Transcription ──────────────────────
    transcript_segments = []

    if not args.frames_only:
        print("=" * 50)
        print("PHASE 2: Audio Transcription")
        print("=" * 50)

        audio_path = extract_audio(video_path, output_dir)

        if audio_path and whisper_type and not args.no_transcribe:
            transcript_segments = transcribe_whisper(
                audio_path, whisper_type, model_size=args.whisper_model
            )
            with open(os.path.join(output_dir, "transcript.json"), "w") as f:
                json.dump(transcript_segments, f, indent=2)
            with open(os.path.join(output_dir, "transcript.txt"), "w") as f:
                for seg in transcript_segments:
                    f.write(f"[{format_time(seg['start'])}] {seg['text']}\n")
            os.remove(audio_path)
        print()

    # ─── PHASE 3: PDF Bundle ──────────────────────────────
    print("=" * 50)
    print("PHASE 3: PDF Bundle Generation")
    print("=" * 50)

    pdf_path = generate_pdf_bundle(
        video_info, frames, transcript_segments, output_dir, video_title
    )

    # ─── Summary ──────────────────────────────────────────
    print()
    print("=" * 50)
    print("DONE!")
    print("=" * 50)
    print(f"   PDF Bundle:      {pdf_path}")
    print(f"   Frames included: {len(frames)}")
    print(f"   Transcript segs: {len(transcript_segments)}")
    print()
    print("Next steps:")
    print("   1. Open your Claude Project")
    print("   2. Go to Project Knowledge")
    print(f"   3. Upload the single PDF: {pdf_path}")
    print("   4. Start a conversation — Claude can see every screenshot!")
    print()

    if is_url:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
