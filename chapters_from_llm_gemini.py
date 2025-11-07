# -*- coding: utf-8 -*-
"""
chapters_from_llm_gemini.py
Генерация глав (таймкодов) для YouTube-видео через Gemini.
Порядок источников текста: yt-dlp автосабы → youtube-transcript-api → быстрый текст из метаданных.

Переменные окружения (.env поддерживается):
  GEMINI_API_KEY или GOOGLE_API_KEY — ключ Gemini
  YTDLP_COOKIES — путь к cookies.txt (Netscape format), например: /Users/me/yt/cookies.txt
"""

from __future__ import annotations
import os
import re
import json
import time
import glob
import math
import subprocess
from typing import List, Dict, Optional, Tuple

# .env (не обязателен)
try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

# --------- ЛЁГКИЕ УТИЛИТЫ ЛОГОВ ---------
def _log(msg: str) -> None:
    print(f"[Gemini] {msg}")

def _err(msg: str) -> None:
    print(f"[Gemini][ERR] {msg}")

def _save_text(path: str, text: str) -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", errors="ignore") as f:
        f.write(text.strip() + "\n")
    return path

def _read_text(path: str) -> str:
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        return f.read()

def _youtube_id_from_url(url: str) -> Optional[str]:
    # разные кейсы: youtu.be/<id>, watch?v=<id>, short, и т.п.
    # берём набор регулярных выражений
    pats = [
        r"(?:youtu\.be/)([A-Za-z0-9_-]{6,})",
        r"(?:v=)([A-Za-z0-9_-]{6,})",
        r"(?:shorts/)([A-Za-z0-9_-]{6,})",
        r"(?:embed/)([A-Za-z0-9_-]{6,})",
    ]
    for p in pats:
        m = re.search(p, url)
        if m:
            return m.group(1)
    return None


# --------- КОНВЕРТЕРЫ ВРЕМЕНИ ---------
def _t2s(hhmmss: str) -> int:
    h, m, s = [int(x) for x in hhmmss.split(":")]
    return h * 3600 + m * 60 + s

def _s2t(total: int) -> str:
    if total < 0:
        total = 0
    h = total // 3600
    m = (total % 3600) // 60
    s = total % 60
    return f"{h:02d}:{m:02d}:{s:02d}"

def _parse_hhmmss(value: str) -> Optional[str]:
    v = value.strip()
    if not v:
        return None
    try:
        if v.count(":") == 2:
            h, m, s = v.split(":")
            return f"{int(h):02d}:{int(m):02d}:{int(s):02d}"
        if v.count(":") == 1:
            m, s = v.split(":")
            return f"00:{int(m):02d}:{int(s):02d}"
        # секунды
        sec = int(v)
        return _s2t(sec)
    except Exception:
        return None


# --------- ПРЕОБРАЗОВАНИЕ .vtt/.srt В ПЛОСКИЙ ТЕКСТ ---------
def _strip_vtt_to_text(vtt_path: str) -> str:
    lines: List[str] = []
    with open(vtt_path, "r", encoding="utf-8", errors="ignore") as f:
        for raw in f:
            line = raw.strip()
            if not line:
                continue
            if line.upper().startswith("WEBVTT"):
                continue
            if "-->" in line:
                continue
            if re.match(r"^\d+$", line):  # номер блока .srt
                continue
            # удаляем html-теги
            line = re.sub(r"<[^>]+>", "", line)
            # оставляем
            lines.append(line)
    # схлопываем повторы
    out: List[str] = []
    prev = ""
    for l in lines:
        if l and l != prev:
            out.append(l)
        prev = l
    return "\n".join(out).strip()


# --------- ИСТОЧНИК 1: АВТОСАБЫ ЧЕРЕЗ yt-dlp ---------
def fetch_autosubs_via_ytdlp(url: str, work_dir: str, prefer_langs: Optional[List[str]] = None) -> Optional[str]:
    """
    Пытается скачать авто-субтитры через yt-dlp, склеивает в плоский текст, кладёт в work_dir/<video_id>_autosub.txt.
    Возвращает путь к .txt или None.
    """
    try:
        import yt_dlp
    except Exception:
        _log("yt-dlp не установлен — пропуск способа через yt-dlp.")
        return None

    if prefer_langs is None:
        prefer_langs = ["ru", "en", "tr", "ar", "de", "auto"]

    cookies_path = os.getenv("YTDLP_COOKIES") or os.path.join(os.getcwd(), "cookies.txt")
    if not os.path.isfile(cookies_path):
        cookies_path = None

    subs_dir = os.path.join(work_dir, "_autosubs")
    os.makedirs(subs_dir, exist_ok=True)

    for lang in prefer_langs:
        _log(f"Пытаюсь получить автосаб через yt-dlp для языка: {lang} ...")
        ydl_opts = {
            "skip_download": True,
            "quiet": True,
            "no_warnings": True,
            "writesubtitles": True,
            "writeautomaticsub": True,
            "subtitlesformat": "vtt/srt",
            "subtitleslangs": [lang],
            "outtmpl": os.path.join(subs_dir, "%(id)s.%(ext)s"),
            "nocheckcertificate": True,
            "retries": 5,
        }
        if cookies_path:
            _log(f"Использую cookies: {cookies_path}")
            ydl_opts["cookiefile"] = cookies_path

        # иногда yt-dlp ругается на формат — даём общий
        ydl_opts["format"] = "best/bestvideo+bestaudio"

        try:
            before = set(os.listdir(subs_dir))
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])
            time.sleep(0.4)
            after = set(os.listdir(subs_dir))
            new_files = sorted(list(after - before))
            cand = None
            # ищем свежий .vtt/.srt
            for nf in reversed(new_files):
                if nf.lower().endswith((".vtt", ".srt")):
                    cand = os.path.join(subs_dir, nf)
                    break
            if not cand:
                all_subs = glob.glob(os.path.join(subs_dir, "*.vtt")) + glob.glob(os.path.join(subs_dir, "*.srt"))
                if all_subs:
                    cand = max(all_subs, key=lambda p: os.path.getmtime(p))
            if not cand or not os.path.isfile(cand):
                _log("Не нашёл файлов сабов после yt-dlp.")
                continue

            text = _strip_vtt_to_text(cand)
            if not text.strip():
                _log("Файл сабов пустой после очистки — пробую другой язык.")
                continue

            vid = _youtube_id_from_url(url) or os.path.splitext(os.path.basename(cand))[0]
            out_txt = os.path.join(work_dir, f"{vid}_autosub.txt")
            _save_text(out_txt, text)
            _log(f"Автосаб (yt-dlp) сохранён: {os.path.basename(out_txt)}")
            return out_txt
        except Exception as e:
            _err(f"Ошибка при получении автосабов через yt-dlp: {e}")
            # продолжаем пытаться другими языками

    return None


# --------- ИСТОЧНИК 2: youtube-transcript-api (без cookies) ---------
def fetch_autosubs_via_api(url: str, work_dir: str, prefer_langs: Optional[List[str]] = None) -> Optional[str]:
    """
    Пытается получить стенограмму через youtube-transcript-api.
    Возвращает путь к .txt или None.
    """
    try:
        # ВАЖНО: Нужна библиотека youtube-transcript-api
        from youtube_transcript_api import YouTubeTranscriptApi, TranscriptsDisabled, NoTranscriptFound, VideoUnavailable
    except Exception as e:
        _log(f"youtube-transcript-api недоступна: {e}")
        return None

    if prefer_langs is None:
        prefer_langs = ["ru", "en", "tr", "ar", "de"]

    vid = _youtube_id_from_url(url)
    if not vid:
        _err("Не удалось извлечь video_id для youtube-transcript-api.")
        return None

    try:
        # Найти доступные стенограммы
        transcripts = YouTubeTranscriptApi.list_transcripts(vid)  # type: ignore[attr-defined]
        # Пытаемся выбрать предпочитаемый язык
        text = ""
        for lang in prefer_langs:
            try:
                t = transcripts.find_transcript([lang])  # type: ignore[attr-defined]
                items = t.fetch()
                text = "\n".join(item["text"] for item in items if item.get("text"))
                if text.strip():
                    break
            except Exception:
                continue

        # Если не нашли предпочитаемый — попробуем автоперевод на en
        if not text.strip():
            try:
                t = transcripts.find_transcript([prefer_langs[0]])  # попробуем первый снова
                items = t.translate("en").fetch()  # type: ignore[attr-defined]
                text = "\n".join(item["text"] for item in items if item.get("text"))
            except Exception:
                pass

        if not text.strip():
            _log("youtube-transcript-api не вернула текста.")
            return None

        out_txt = os.path.join(work_dir, f"{vid}_autosub_api.txt")
        _save_text(out_txt, text)
        _log(f"Стенограмма (api) сохранена: {os.path.basename(out_txt)}")
        return out_txt

    except (TranscriptsDisabled, NoTranscriptFound, VideoUnavailable) as e:
        _log(f"Стенограмма недоступна: {e}")
    except AttributeError:
        # пользовательская коллизия, если в проекте лежит файл youtube_transcript_api.py
        _err("Похоже, локальный файл 'youtube_transcript_api.py' перекрывает пакет. Удалите/переименуйте его.")
    except Exception as e:
        _err(f"Ошибка youtube-transcript-api: {e}")

    return None


# --------- ИСТОЧНИК 3: быстрый локальный текст из метаданных yt-dlp ---------
def fetch_quick_text_from_metadata(url: str, work_dir: str) -> Optional[str]:
    """
    Получает title + часть description через yt-dlp (без скачивания медиа) как простой текст,
    чтобы Gemini мог накинуть очень грубые главы.
    """
    try:
        import yt_dlp
    except Exception:
        _log("yt-dlp не установлен — пропуск быстрого текста.")
        return None

    vid = _youtube_id_from_url(url) or "video"
    ydl_opts = {
        "skip_download": True,
        "quiet": True,
        "no_warnings": True,
        "nocheckcertificate": True,
    }
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
        title = info.get("title") or ""
        desc = info.get("description") or ""
        # короткий конспект — первые 1200 символов описания
        desc_short = desc[:1200]
        text = f"{title}\n\n{desc_short}"
        if not text.strip():
            return None
        out_txt = os.path.join(work_dir, f"{vid}_quick.txt")
        _save_text(out_txt, text)
        _log(f"Использую локальный быстрый текст: {os.path.basename(out_txt)}")
        return out_txt
    except Exception as e:
        _err(f"Не удалось получить быстрый текст: {e}")
        return None


# --------- ОБЪЕДИНЁННЫЙ ВХОД ДЛЯ ПОЛУЧЕНИЯ ТЕКСТА ---------
def get_autosub_or_text(url: str, work_dir: str) -> Optional[str]:
    """
    Возвращает путь к .txt со стенограммой/быстрым текстом.
    """
    # 1) yt-dlp автосабы
    p = fetch_autosubs_via_ytdlp(url, work_dir)
    if p:
        return p
    # 2) youtube-transcript-api
    p = fetch_autosubs_via_api(url, work_dir)
    if p:
        return p
    # 3) быстрый текст (title + кусок description)
    p = fetch_quick_text_from_metadata(url, work_dir)
    return p


# --------- ВЫБОР ДОСТУПНОЙ GÉMINI-МОДЕЛИ ---------
def _list_models_and_pick() -> Optional[str]:
    """
    Выбирает модель с поддержкой generate_content. С приоритетом на «flash».
    """
    try:
        import google.generativeai as genai
    except Exception as e:
        _err(f"google-generativeai недоступен: {e}")
        return None

    key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not key:
        _log("GEMINI_API_KEY/GOOGLE_API_KEY не задан в окружении/.env — пропускаю генерацию глав.")
        return None

    genai.configure(api_key=key)

    try:
        models = list(genai.list_models())
    except Exception as e:
        _err(f"Ошибка ListModels: {e}")
        # допустим старое имя модели (современная стабильная)
        return "gemini-2.0-flash"

    # Составим список, где есть generateContent
    candidates = []
    for m in models:
        # sdk >=0.7: у объекта Model есть .generation_methods (list[str])
        methods = list(getattr(m, "generation_methods", []) or [])
        name = getattr(m, "name", None) or getattr(m, "model", None) or ""
        if not name:
            continue
        if any("generateContent" == method or "generatecontent" == method.lower() for method in methods):
            # сокращаем префикс "models/"
            if name.startswith("models/"):
                name = name.split("/", 1)[1]
            candidates.append(name)

    # приоритезируем известные модели
    preferred = [
        "gemini-2.5-flash",
        "gemini-flash-latest",
        "gemini-2.0-flash",
        "gemini-2.0-flash-001",
        "gemini-pro-latest",
        "gemini-2.5-pro",
    ]
    for p in preferred:
        if p in candidates:
            _log(f"Выбрана модель: {p}")
            return p

    if candidates:
        _log(f"Выбрана модель: {candidates[0]}")
        return candidates[0]

    # запасной вариант
    return "gemini-2.0-flash"


# --------- ВЫЗОВ GÉMINI ---------
def _ask_gemini_for_chapters(model_name: str, text: str, duration_hhmmss: str) -> Optional[List[Dict]]:
    """
    Отправляет промпт в Gemini и пытается распарсить JSON-ответ с главами.
    Формат ожидаемого JSON:
      [{"start":"HH:MM:SS","end":"HH:MM:SS","name":"..."} , ...]
    """
    try:
        import google.generativeai as genai
    except Exception as e:
        _err(f"google-generativeai недоступен: {e}")
        return None

    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key:
        _err("API ключ для Gemini не найден.")
        return None

    genai.configure(api_key=api_key)

    # Примечание: video_title и density не передаются в эту функцию.
    # Если они нужны для промпта, их нужно будет добавить в аргументы функции.
    # Сейчас я их не включаю, чтобы не менять сигнатуру.

    prompt = f"""
Ты — высококвалифицированный ассистент видеоредактора, специализирующийся на точном и контекстуально релевантном создании глав для видео. На основе фрагмента стенограммы или описания сгенерируй осмысленные главы (таймкоды)
для нарезки видео. Длительность видео: {duration_hhmmss}.

Основные задачи и Требования:
-   **Четкие темы:** Каждая глава должна представлять собой отдельный, логически завершенный сегмент видео, раскрывающий основную тему, подтему или значительный переход. Избегай общих или бессодержательных названий.
-   **Точность таймкодов:** "start" и "end" должны максимально точно соответствовать фактическому началу и концу соответствующей темы в стенограмме. Если точные таймкоды не указаны явно, определи их по естественным паузам, смене тем и структуре предложений.
-   **Качество названия:** Название главы должно быть кратким (3-8 слов), информативным и четко отражать суть содержимого главы. Избегай шаблонных названий типа "Часть 1" или "Обсуждение".
-   **Формат:** Строго JSON-массив объектов: [{{"start":"HH:MM:SS","end":"HH:MM:SS","name":"Название"}}...].
-   **Диапазон таймкодов:** "start" и "end" в пределах 00:00:00 .. {duration_hhmmss}; end > start.
-   **Язык названий:** Русский, если текст на русском, иначе на английском.
-   **Количество глав:** 5–12 глав, если позволяет длительность; если видео короткое — 2–4 главы. (Использую вашу оригинальную формулировку, так как `density` здесь не доступен).
-   **Полный охват:** Начинай с 00:00:00, последняя глава должна упираться в конец {duration_hhmmss}.
-   **Только JSON:** Никакого дополнительного текста или пояснений, только валидный JSON.

Входные данные:
Текст стенограммы (первые 9,000 символов для обработки):
{text[:9000]}

Пример желаемого формата (названия должны точно отражать содержание):
[
  {{ "start": "00:00:00", "end": "00:01:15", "name": "Введение в проблематику искусственного интеллекта" }},
  {{ "start": "00:01:15", "end": "00:03:05", "name": "История развития нейронных сетей" }},
  {{ "start": "00:03:05", "end": "00:05:40", "name": "Принципы работы глубокого обучения" }},
  {{ "start": "00:05:40", "end": "00:07:30", "name": "Применение ИИ в повседневной жизни" }}
]

Пожалуйста, верни только JSON-массив.
""".strip()

    try:
        model = genai.GenerativeModel(model_name)
        resp = model.generate_content(prompt)
    except Exception as e:
        _err(f"Ошибка Gemini generate_content: {e}")
        return None

    # Попытаемся вытащить текст
    out = ""
    try:
        out = (resp.text or "").strip()
    except Exception:
        # иногда структура другая
        try:
            if resp.candidates and resp.candidates[0].content.parts:
                out = "".join(getattr(p, "text", "") for p in resp.candidates[0].content.parts).strip()
        except Exception:
            pass

    if not out:
        _err("Пустой ответ от модели.")
        return None

    # В ответе часто JSON в ```json ... ```
    # Изменено регулярное выражение для большей гибкости: захватывает либо массив, либо объект.
    m = re.search(r"```json\s*(\[.*?\]|\{.*?\})\s*```", out, re.S | re.I)
    if m:
        out = m.group(1).strip()
    else:
        # Если нет ```json```, пытаемся захватить первый JSON-объект или массив
        jmatch = re.search(r"(\[.*\]|\{.*\})", out, re.S)
        if jmatch:
            out = jmatch.group(1)
        # Иначе оставляем как есть, попытка распарсить все равно будет

    try:
        data = json.loads(out)
    except Exception as e:
        _err(f"Не удалось распарсить JSON от модели: {e}\nСырой ответ (укорочено): {out[:400]}")
        return None

    # ожидаем список
    if isinstance(data, dict):
        # вдруг пришло {"chapters":[...]}
        if "chapters" in data and isinstance(data["chapters"], list):
            data = data["chapters"]
        else:
            # Если это один объект, который должен быть главой, оборачиваем в список
            # Этот случай может быть менее частым для глав, но обработка на всякий случай.
            data = [data]

    if not isinstance(data, list):
        _err("Ответ модели не список глав после обработки.")
        return None

    # Приведём поля к стандарту
    chapters: List[Dict] = []
    for i, it in enumerate(data, 1):
        if not isinstance(it, dict): # Проверяем, что элемент - это dict
            _err(f"Элемент главы не является словарем: {it}")
            continue

        start = _parse_hhmmss(str(it.get("start", "")))
        end = _parse_hhmmss(str(it.get("end", "")))
        # Также проверяем 'title' на случай, если модель будет использовать его
        name = (it.get("name") or it.get("title") if isinstance(it, dict) else None) or f"Chapter {i:02d}"

        if start and end and name:
            chapters.append({"start": start, "end": end, "name": str(name).strip()[:140]})
        else:
            _err(f"Пропущена глава из-за неполных данных: start={start}, end={end}, name={name}")

    return chapters or None

# --------- НОРМАЛИЗАЦИЯ И ПРОВЕРКА ГЛАВ ---------
def _normalize_and_clip_chapters(chapters, duration_hhmmss, mode: str = "balanced"):
    """
    Чистим, сортируем, сливаем короткие блоки, распиливаем длинный хвост
    и приводим к целевому числу глав в зависимости от режима.
    mode: "minimal" | "balanced" | "detailed"
    """
    def t2s(hms: str) -> int:
        h, m, s = [int(x) for x in hms.split(":")]
        return h*3600 + m*60 + s

    def s2t(total: int) -> str:
        if total < 0: total = 0
        h = total // 3600
        m = (total % 3600) // 60
        s = total % 60
        return f"{h:02d}:{m:02d}:{s:02d}"

    def parse(hms: str) -> str | None:
        if not hms: return None
        p = hms.strip()
        try:
            if p.count(":")==2:
                h,m,s = p.split(":"); return f"{int(h):02d}:{int(m):02d}:{int(s):02d}"
            if p.count(":")==1:
                m,s = p.split(":");   return f"00:{int(m):02d}:{int(s):02d}"
            return s2t(int(p))
        except: return None

    # ---- параметры режима
    T = t2s(duration_hhmmss)
    if mode == "minimal":
        target_min, target_max = 3, 5
        min_len = max(30, T // 30)   # короче этого сливаем
    elif mode == "detailed":
        target_min, target_max = 10, 15
        min_len = max(10, T // 120)
    else:  # balanced
        target_min, target_max = 6, 10
        min_len = max(20, T // 90)

    # ---- первичная фильтрация
    tmp = []
    for ch in chapters or []:
        st = parse(ch.get("start","")); en = parse(ch.get("end",""))
        name = (ch.get("name") or "").strip()
        if not st or not en or not name: continue
        s, e = t2s(st), t2s(en)
        if s < 0: s = 0
        if e > T: e = T
        if e <= s: continue
        tmp.append({"start": s, "end": e, "name": name[:140]})

    if not tmp:
        # дефолт 2 главы
        split = min(120, max(30, T // 2))
        return [
            {"start": "00:00:00", "end": s2t(split), "name": "Начало видео"},
            {"start": s2t(split), "end": s2t(T), "name": "Содержание видео"},
        ]

    # ---- сортировка и устранение пересечений
    tmp.sort(key=lambda x: x["start"])
    merged = []
    last_end = 0
    for ch in tmp:
        s = max(ch["start"], last_end)
        e = ch["end"]
        if e - s < 1:  # выкидываем пустяки
            continue
        merged.append({"start": s, "end": e, "name": ch["name"]})
        last_end = e

    if not merged:
        return [{"start": "00:00:00", "end": s2t(T), "name": "Содержание видео"}]

    # ---- склейка коротышей
    out = []
    for ch in merged:
        if out and (ch["end"] - ch["start"]) < min_len:
            # сливаем с предыдущей
            out[-1]["end"] = ch["end"]
            # имя оставляем предыдущее, чтобы не плодить шум
        else:
            out.append(ch)

    # ---- гарантируем старт с 0
    if out[0]["start"] > 0:
        out.insert(0, {"start": 0, "end": out[0]["start"], "name": "Вступление"})

    # ---- «слишком длинный хвост» → распилить равномерно (2–4 части)
    tail_len = T - out[-1]["start"]
    median_len = sorted([(c["end"] - c["start"]) for c in out])[len(out)//2]
    if tail_len > max(2*median_len, 5*min_len):
        parts = 3 if mode == "detailed" else 2
        if tail_len > 5*median_len and mode != "minimal":
            parts = 4
        # заменяем последнюю главу на равные куски
        base_name = out[-1]["name"] or "Завершение"
        start_tail = out[-1]["start"]
        out.pop()
        chunk = tail_len // parts
        for i in range(parts):
            s = start_tail + i*chunk
            e = T if i == parts-1 else start_tail + (i+1)*chunk
            out.append({"start": s, "end": e, "name": f"{base_name} ({i+1}/{parts})"})

    # ---- доводим количество глав к целевому диапазону
    def shrink_to(target):
        # равномерно прорядить
        if len(out) <= target: return
        idxs = [round(i*(len(out)-1)/(target-1)) for i in range(target)]
        keep = sorted(set(idxs))
        pruned = [out[i] for i in keep]
        for i in range(len(pruned)-1):
            pruned[i]["end"] = pruned[i+1]["start"]
        pruned[-1]["end"] = T
        return pruned

    def grow_to(target):
        # аккуратно распилить самые длинные
        while len(out) < target:
            lens = [(i, c["end"]-c["start"]) for i,c in enumerate(out)]
            i, L = max(lens, key=lambda x: x[1])
            if L < 2*min_len: break
            mid = out[i]["start"] + L//2
            name = out[i]["name"]
            a = {"start": out[i]["start"], "end": mid, "name": name + " — часть 1"}
            b = {"start": mid, "end": out[i]["end"], "name": name + " — часть 2"}
            out[i:i+1] = [a, b]

    # подрезаем/наращиваем
    if len(out) > target_max:
        out = shrink_to(target_max) or out
    elif len(out) < target_min:
        grow_to(target_min)

    # финальная нормализация к строкам времени и непрерывности 0..T
    out.sort(key=lambda x: x["start"])
    out[0]["start"] = 0
    for i in range(len(out)-1):
        out[i]["end"] = min(out[i]["end"], out[i+1]["start"])
    out[-1]["end"] = T

    # уберём совсем короткие после всех операций
    out = [c for c in out if (c["end"] - c["start"]) >= max(5, min_len//2)]
    if not out:
        return [{"start": "00:00:00", "end": s2t(T), "name": "Содержание видео"}]

    return [{"start": s2t(c["start"]), "end": s2t(c["end"]), "name": c["name"]} for c in out]

# --------- ОСНОВНАЯ ТОЧКА ВХОДА ---------
def propose_chapters_from_youtube_url(
    url: str,
    work_dir: str,
    video_duration_hhmmss: str,
    prefer_langs: Optional[List[str]] = None
) -> Optional[List[Dict]]:
    """
    Возвращает список глав [{"start","end","name"}, ...] или None.
    """
    GEMINI_KEY = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not GEMINI_KEY:
        _log("GEMINI_API_KEY/GOOGLE_API_KEY не задан в окружении/.env — пропускаю генерацию глав.")
        return None

    if prefer_langs is None:
        prefer_langs = ["ru", "en", "tr", "ar", "de", "auto"]

    # 1) получаем какой-нибудь текст
    text_path = get_autosub_or_text(url, work_dir)
    if not text_path or not os.path.exists(text_path):
        _err("Нет текста — не из чего предлагать главы.")
        return None

    raw_text = _read_text(text_path)
    if len(raw_text) < 30:
        _err("Текст слишком короткий.")
        return None

    # 2) выбираем модель
    model_name = _list_models_and_pick()
    if not model_name:
        return None

    # 3) спросим модель
    chapters = _ask_gemini_for_chapters(model_name, raw_text, video_duration_hhmmss)
    if not chapters:
        # retry с более коротким prompt (на всякий случай)
        short = "\n".join(raw_text.splitlines()[:120])
        chapters = _ask_gemini_for_chapters(model_name, short, video_duration_hhmmss)
        if not chapters:
            return None

    # 4) нормализация
    final = _normalize_and_clip_chapters(chapters, video_duration_hhmmss, mode=os.getenv("CHAPTER_DENSITY", "balanced"))
    if not final:
        _log("Мало глав после нормализации — возможно, стенограмма короткая.")
        # создадим дефолт 2 главы
        T = video_duration_hhmmss
        tsec = _t2s(T)
        split = min(120, max(30, tsec // 2))
        final = [
            {"start": "00:00:00", "end": _s2t(split), "name": "Начало видео"},
            {"start": _s2t(split), "end": _s2t(tsec), "name": "Содержание видео"},
        ]
    return final


# --------- ЛОКАЛЬНЫЙ ТЕСТ ---------
if __name__ == "__main__":
    # Простой ручной тест из консоли
    test_url = input("YouTube URL: ").strip()
    if not test_url:
        print("No URL.")
        raise SystemExit(0)
    # папка для артефактов
    wd = os.path.join(os.getcwd(), "_test_chapters")
    os.makedirs(wd, exist_ok=True)
    # допустим, возьмём длительность 00:15:00 по умолчанию (если не знаем)
    dur = input("Длительность HH:MM:SS (Enter=00:15:00): ").strip() or "00:15:00"
    res = propose_chapters_from_youtube_url(test_url, wd, dur)
    print("\n--- RESULT ---")
    if not res:
        print("None")
    else:
        for i, c in enumerate(res, 1):
            print(f"{i:02d}. {c['start']} - {c['end']}: {c['name']}")