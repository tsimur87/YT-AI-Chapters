```markdown
# 📖 YT-AI-Chapters — Detailed Technical Description

---

## 🧱 Architecture Overview

YouTube URL
↓
yt.py
↓
┌──────────────────────────────────────────┐
│ chapters_from_llm_gemini.py │
│ ├─ Fetch subtitles (yt-dlp / API) │
│ ├─ Ask Gemini for structured chapters │
│ ├─ Normalize and balance durations │
└──────────────────┬───────────────────────┘
↓
ffmpeg split
↓
Final video segments

markdown
Копировать код

---

## 🔄 Processing Flow

1. **Input Detection**  
   Detects whether the URL is a playlist or a single video.  
   Fetches metadata and available formats via `yt-dlp`.

2. **User Choices**
   - Quality (`best`, `1080p`, `720p`, `360p`, or audio only)
   - Optional MP3 conversion or transcription
   - Optional splitting into chapters
   - Chapter density mode (minimal / balanced / detailed)

3. **Download Stage**  
   - Uses safe filenames and creates output directories  
   - Supports partial playlist download (e.g. `1-5,8`)  
   - Renames videos with numeric prefixes for better sorting  

4. **Subtitle Extraction**
   - Tries multiple sources:
     - Auto-generated subtitles via `yt-dlp`
     - YouTube Transcript API
     - Description timestamps
     - Gemini fallback (AI-generated)

5. **Gemini Chapter Generation**
   - Subtitles are summarized and structured through the Gemini model (`google-generativeai`)  
   - Output → JSON-like list of segments with `start`, `end`, and `title`
   - Chapters normalized by duration to ensure no overlaps

6. **Normalization and Cleanup**
   `_normalize_and_clip_chapters()` removes empty or overlapping timestamps,  
   merges tiny fragments, and balances chapter density according to user settings.

7. **Video Splitting**
   Each chapter segment is cut via `ffmpeg` using `-ss` / `-to` for lossless splitting.  
   Output names:  
01 - Introduction.mp4
02 - Main Discussion.mp4
03 - Summary.mp4

yaml
Копировать код

8. **Optional Transcription**
For audio mode, the tool runs `transcribe.py` to produce `.txt` transcripts.

---

## ⚙️ Environment Configuration

- `.env` parameters:
```env
GEMINI_API_KEY=...
YTDLP_COOKIES=/path/to/cookies.txt
CHAPTER_DENSITY=balanced
GEMINI_MODEL=gemini-2.0-flash
Both GEMINI_API_KEY and GOOGLE_API_KEY are supported.

cookies.txt helps bypass YouTube 429 (rate limit).

🧠 Chapter Density
Mode	Chapters	Description
minimal	3–5	General overview (short videos)
balanced	6–10	Default mode for 10–40 min videos
detailed	up to 15	Long lectures, technical talks

Internally, Gemini prompt adapts to each density mode.

⚙️ Error Handling
Issue	Behavior
429 Too Many Requests	Retry using cookies
No subtitles found	Use transcript API or fallback text
Gemini API unavailable	Skips AI phase gracefully
FFmpeg error	Skips current segment, continues next

🧩 Main Functions (by module)
yt.py
Function	Description
get_media_info()	Get YouTube metadata
get_quality_format()	Choose optimal quality format
split_video_by_segments()	Split MP4 using chapters
run_transcription()	Trigger transcription
parse_chapters_from_description()	Extract timestamps from text

chapters_from_llm_gemini.py
Function	Description
fetch_autosubs_via_ytdlp()	Downloads subtitles through yt-dlp
fetch_autosubs_via_api()	Fetches transcripts via YouTube API
_ask_gemini_for_chapters()	Generates structured chapters using Gemini
_normalize_and_clip_chapters()	Balances and cleans chapter data
propose_chapters_from_youtube_url()	Main callable interface

🧩 Example Output
markdown
Копировать код
downloads/
└── MyVideo/
    ├── 01 - Introduction.mp4
    ├── 02 - Development Setup.mp4
    ├── 03 - Core Logic.mp4
    ├── MyVideo_autosub.txt
    └── MyVideo_chapters.json
🧰 Future Improvements
Optional OpenAI / Claude support for chapter generation

Web interface for preview and manual editing

Offline mode using local LLM (Gemma / Llama)

Multi-threaded ffmpeg splitting

🧾 License
MIT License — free for personal and commercial use.
© 2025 — Created with using Chatgpt.