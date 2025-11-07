# 🎬 YT-AI-Chapters

**YT-AI-Chapters** — an advanced AI-powered CLI tool that downloads YouTube videos or playlists, extracts subtitles, and automatically generates **intelligent chapters (timestamps)** using **Google Gemini AI**.  
It can also **split videos by chapters**, extract **audio (MP3)**, and create **transcriptions**.

🔍 For a detailed technical overview, see [docs/DESCRIPTION.md](docs/DESCRIPTION.md)

---

## 🚀 Key Features

- 🎥 **Download videos or playlists** with quality and range selection  
- 🧠 **Gemini-based chapter generation** from subtitles or description  
- ✂️ **Split videos** into segments using `ffmpeg`  
- 🎧 **Audio mode (MP3)** with transcription option  
- 🧩 **Multiple sources for chapters:**
  - YouTube chapters metadata  
  - Timestamps in video description  
  - Manual input  
  - Gemini AI (LLM inference)
- ⚙️ **Adjustable chapter density:** minimal / balanced / detailed  
- 🧾 **Playlist renaming** with clean numeric prefixes (`01 -`, `02 -`, …)  
- 💾 **Cookie and .env support** for safer API keys and downloads  
- 🔁 **Fallback modes** if subtitles or AI access fail  

---

## 📦 Installation

```bash
git clone https://github.com/<username>/yt-ai-chapters.git
cd yt-ai-chapters
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
⚙️ Configuration
Create a .env file (see .env.example):

env
Копировать код
GEMINI_API_KEY=your_api_key_here
YTDLP_COOKIES=/path/to/cookies.txt
CHAPTER_DENSITY=balanced
GEMINI_MODEL=gemini-2.0-flash
🧩 Usage
bash
Копировать код
python yt.py
Typical workflows:

Download a video and auto-generate chapters via Gemini

Process a playlist (1-5,8 range supported)

Extract MP3 and create transcript

Split video by AI-generated chapters

🧠 Core Components
File	Purpose
yt.py	CLI logic: download, split, transcription
chapters_from_llm_gemini.py	Subtitles fetching, Gemini AI chapter generation, normalization

⚙️ Requirements
txt
Копировать код
yt-dlp
google-generativeai
youtube-transcript-api
python-dotenv
ffmpeg
📜 License
MIT License — free to use and modify.

© 2025 • Built with ❤️ using Gemini AI