#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import yt_dlp
import os
import re
import subprocess
import json
import sys
import traceback
import datetime
from pathlib import Path
from dotenv import load_dotenv
load_dotenv()  # подхват .env, если запустили не через run.command
from chapters_from_llm_gemini import propose_chapters_from_youtube_url

def sanitize_filename(filename):
    """Очищает имя файла от недопустимых символов."""
    filename = filename.replace('⧸', '_').replace('/', '_')
    return re.sub(r'[\\*?:"<>|]', "_", filename)

def extract_chapter_number(filename):
    """Извлекает номер главы из названия файла."""
    patterns = [
        r'^(\d+)\s*[-–—]\s*',   # "01 - название"
        r'^(\d+)\.\s*',         # "01. название"
        r'^\[(\d+)\]',          # "[01] название"
        r'Часть\s*(\d+)',       # "Часть 01"
        r'Part\s*(\d+)',        # "Part 01"
        r'#(\d+)',              # "#01"
    ]
    for pattern in patterns:
        m = re.search(pattern, filename, re.IGNORECASE)
        if m:
            return m.group(1).zfill(2) + " - "
    return ""

def clean_filename_from_playlist(filename):
    """Очищает имя файла от префикса плейлиста, оставляя только номер и название."""
    name, ext = os.path.splitext(filename)
    chapter_prefix = extract_chapter_number(name)
    if " - " in name:
        parts = name.split(" - ", 1)
        if len(parts) > 1:
            clean_name = chapter_prefix + parts[1].strip()
        else:
            clean_name = name
    else:
        clean_name = name
    return clean_name + ext

def get_android_download_path():
    """Определяет путь для скачивания на Android с проверкой доступности."""
    possible_paths = [
        "/storage/emulated/0/Download",
        "/storage/emulated/0/Downloads",
        "/sdcard/Download",
        "/sdcard/Downloads",
        os.path.expanduser("~/Downloads"),
        os.getcwd()
    ]
    for path in possible_paths:
        try:
            if os.path.exists(path) and os.access(path, os.W_OK):
                return path
        except Exception:
            continue
    current_dir = os.getcwd()
    download_dir = os.path.join(current_dir, "Downloads")
    try:
        os.makedirs(download_dir, exist_ok=True)
        return download_dir
    except Exception:
        return current_dir

def get_numeric_choice(prompt, options, allow_enter_for_default=False, default_index=0):
    """Отображает нумерованный список опций и запрашивает у пользователя числовой выбор."""
    if prompt:
        print(prompt)
    for i, option in enumerate(options):
        if allow_enter_for_default and i == default_index:
            print(f"  {i}) {option} [DEFAULT] ← по умолчанию")
        else:
            print(f"  {i}) {option}")
    while True:
        try:
            choice_str = input("Ваш выбор (номер): ").strip()
            if allow_enter_for_default and not choice_str:
                return default_index
            choice = int(choice_str)
            if 0 <= choice < len(options):
                return choice
            print(f"Неверный номер. Выберите от 0 до {len(options)-1}.")
        except ValueError:
            print("Пожалуйста, введите число.")
        except KeyboardInterrupt:
            print("\nПрерывание пользователем.")
            sys.exit(0)

def load_model_config():
    """Загружает конфигурацию моделей."""
    try:
        script_dir = os.path.dirname(os.path.abspath(__file__))
        config_path = os.path.join(script_dir, "model_config.json")
        if not os.path.exists(config_path):
            return get_default_config()
        with open(config_path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return get_default_config()

def get_default_config():
    """Возвращает конфигурацию по умолчанию."""
    return {
        "arabic": {"default": "openai/whisper-large-v3", "models": ["openai/whisper-large-v3"]},
        "russian": {"default": "openai/whisper-large-v3", "models": ["openai/whisper-large-v3"]},
        "english": {"default": "openai/whisper-large-v3", "models": ["openai/whisper-large-v3"]},
        "turkish": {"default": "openai/whisper-large-v3", "models": ["openai/whisper-large-v3"]},
        "azerbaijani": {"default": "openai/whisper-large-v3", "models": ["openai/whisper-large-v3"]},
    }

def check_dependencies():
    """Проверяет наличие необходимых зависимостей."""
    print("Проверка зависимостей...")
    try:
        import yt_dlp  # noqa: F401
        print("✓ yt-dlp найден")
    except ImportError:
        print("✗ yt-dlp не найден. Установите: pip install yt-dlp")
        return False
    try:
        result = subprocess.run(['ffmpeg', '-version'], capture_output=True, text=True)
        if result.returncode == 0:
            print("✓ ffmpeg найден")
        else:
            print("⚠ ffmpeg найден, но может работать некорректно")
    except FileNotFoundError:
        print("⚠ ffmpeg не найден. Конвертация и разделение не будут работать")
    return True

def detect_url_type(url):
    """Автоматически определяет тип URL (плейлист или видео)."""
    playlist_indicators = ['playlist?list=', '/playlists/', '&list=', '/playlist/']
    for indicator in playlist_indicators:
        if indicator in url.lower():
            return 'playlist'
    return 'video'

def get_media_info(url, is_playlist_hint=False, quiet_mode=True):
    """Получает информацию о медиа."""
    ydl_opts = {
        'quiet': quiet_mode,
        'nocheckcertificate': True,
        'no_warnings': True,
        'writesubtitles': False,
        'writeautomaticsub': False,
        'skip_download': True,
    }
    if is_playlist_hint:
        ydl_opts['extract_flat'] = 'in_playlist'
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            return info
    except Exception as e:
        print(f"Ошибка при получении информации: {e}")
        return None

def get_video_specific_info(video_url, quiet_mode=True):
    """Получает информацию о конкретном видео (форматы и т.п.)."""
    ydl_opts = {
        'quiet': quiet_mode,
        'nocheckcertificate': True,
        'no_warnings': True,
        'skip_download': True,
    }
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(video_url, download=False)
            return info
    except Exception as e:
        print(f"Ошибка при получении информации о видео: {e}")
        return None

def get_quality_format(formats, quality_choice):
    """Возвращает формат на основе выбора качества."""
    if quality_choice == 0:  # Авто (лучшее)
        return 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best', None
    elif quality_choice == 1:  # 1080p
        return 'bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080][ext=mp4]/best[height<=1080]', None
    elif quality_choice == 2:  # 720p
        return 'bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/best[height<=720][ext=mp4]/best[height<=720]', None
    elif quality_choice == 3:  # 360p
        return 'bestvideo[height<=360][ext=mp4]+bestaudio[ext=m4a]/best[height<=360][ext=mp4]/best[height<=360]', None
    elif quality_choice == 4:  # Только аудио
        return 'bestaudio[ext=m4a]/bestaudio', True

def parse_chapters_from_description(description):
    """Парсит таймкоды из описания видео."""
    if not description:
        return []
    chapters = []
    lines = description.split('\n')
    line_counter = 1
    for line in lines:
        result = re.search(r"\(?(\d{1,2}[:]?\d{1,2}[:]\d{2})\)?", line)
        if not result:
            continue
        try:
            time_str = result.group(1)
            try:
                time_count = datetime.datetime.strptime(time_str, '%H:%M:%S')
            except ValueError:
                time_count = datetime.datetime.strptime(time_str, '%M:%S')
            chap_name = line.replace(result.group(0), "").strip(' :\n-–—')
            if not chap_name:
                chap_name = f"Часть {line_counter}"
            chap_pos = datetime.datetime.strftime(time_count, '%H:%M:%S')
            chapters.append((str(line_counter).zfill(2), chap_pos, chap_name))
            line_counter += 1
        except Exception:
            continue
    return chapters

def parse_time_input(time_str):
    """Парсит время из строки в формат HH:MM:SS."""
    time_str = time_str.strip()
    try:
        if time_str.count(':') == 2:
            time_obj = datetime.datetime.strptime(time_str, '%H:%M:%S')
            return datetime.datetime.strftime(time_obj, '%H:%M:%S')
        elif time_str.count(':') == 1:
            time_obj = datetime.datetime.strptime(time_str, '%M:%S')
            return datetime.datetime.strftime(time_obj, '%H:%M:%S')
        else:
            total = int(time_str)
            h, rem = divmod(total, 3600)
            m, s = divmod(rem, 60)
            return f'{h:02d}:{m:02d}:{s:02d}'
    except Exception:
        return None

def manual_timecode_input():
    """Ручной ввод таймкодов для разделения."""
    print("\n=== Ручной ввод таймкодов ===")
    print("Формат: ЧЧ:ММ:СС или ММ:СС")
    print("Примеры:\n  Одна точка: 5:30\n  Несколько: 0:00, 5:30, 10:45\n  Диапазон: 5:30-10:45")
    while True:
        try:
            input_str = input("\nВведите таймкоды: ").strip()
            if not input_str:
                return []
            segments = []
            if '-' in input_str and ',' not in input_str:
                parts = input_str.split('-')
                if len(parts) == 2:
                    start = parse_time_input(parts[0])
                    end = parse_time_input(parts[1])
                    if start and end:
                        segments.append({'start': start, 'end': end, 'name': f'Отрезок {start}-{end}'})
                        return segments
            points = [p.strip() for p in input_str.split(',')]
            parsed_points = [p for p in (parse_time_input(p) for p in points) if p]
            if not parsed_points:
                print("Не удалось распарсить таймкоды. Попробуйте снова.")
                continue
            for i, start_time in enumerate(parsed_points):
                segments.append({'start': start_time, 'end': None, 'name': f'Часть {i+1:02d}'})
            return segments
        except KeyboardInterrupt:
            print("\nОтмена ввода")
            return []
        except Exception as e:
            print(f"Ошибка: {e}\nПопробуйте снова.")

def parse_chapter_selection(input_str, total_chapters):
    """Парсит выбор глав (например: 3-5 или 9 или 1,3,5)."""
    selected = set()
    try:
        parts = input_str.split(',')
        for part in parts:
            part = part.strip()
            if '-' in part:
                start, end = part.split('-')
                start, end = int(start.strip()), int(end.strip())
                if 1 <= start <= total_chapters and 1 <= end <= total_chapters and start <= end:
                    selected.update(range(start, end + 1))
            else:
                num = int(part)
                if 1 <= num <= total_chapters:
                    selected.add(num)
        return sorted(selected)
    except Exception:
        return []

def get_video_duration(video_path):
    """Получает длительность видео с помощью ffprobe."""
    try:
        result = subprocess.run(
            ['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
             '-of', 'default=noprint_wrappers=1:nokey=1', video_path],
            capture_output=True, text=True, encoding='utf-8'
        )
        if result.returncode == 0 and result.stdout.strip():
            duration_seconds = float(result.stdout.strip())
            m, s = divmod(duration_seconds, 60)
            h, m = divmod(m, 60)
            return f"{int(h):02d}:{int(m):02d}:{int(s):02d}"
        result2 = subprocess.run(
            ['ffprobe', '-i', video_path, '-show_entries', 'format=duration', '-v', 'quiet'],
            capture_output=True, text=True, encoding='utf-8'
        )
        duration_match = re.search(r'duration=(\d+\.?\d*)', result2.stdout)
        if duration_match:
            duration_seconds = float(duration_match.group(1))
            m, s = divmod(duration_seconds, 60)
            h, m = divmod(m, 60)
            return f"{int(h):02d}:{int(m):02d}:{int(s):02d}"
        return None
    except Exception as e:
        print(f"Ошибка при получении длительности видео: {e}")
        return None

def split_video_by_segments(video_path, segments, output_dir):
    """Разделяет видео по сегментам."""
    if not segments:
        print("Нет сегментов для разделения")
        return False
    video_name = sanitize_filename(os.path.splitext(os.path.basename(video_path))[0])
    print(f"\nОпределение длительности видео: {os.path.basename(video_path)}")
    current_duration = get_video_duration(video_path)
    if not current_duration:
        print("Не удалось определить длительность видео. Использую последний таймкод как конец...")
        current_duration = "99:59:59"
    else:
        print(f"Длительность: {current_duration}")
    print(f"\nРазделение видео на {len(segments)} частей...")
    successful = 0
    num_width = max(2, len(str(len(segments))))
    for idx, segment in enumerate(segments, 1):
        try:
            start_time = segment['start']
            end_time = segment.get('end', current_duration)
            name = segment.get('name', f'Часть {idx:02d}')
            segment_name = sanitize_filename(name)
            num = f"{idx:0{num_width}d}"          # 01, 02, 03, ...
            output_name = f'{num} - {segment_name}.mp4'
            output_path = os.path.join(output_dir, output_name)
            print(f"\nОбработка {idx}/{len(segments)}: {segment_name}")
            print(f"  Время: {start_time} → {end_time}")
            if end_time and end_time != "99:59:59":
                cmd = ["ffmpeg", "-y", "-ss", start_time, "-to", end_time, "-i", video_path, "-c", "copy",
                       "-avoid_negative_ts", "1", output_path]
            else:
                cmd = ["ffmpeg", "-y", "-ss", start_time, "-i", video_path, "-c", "copy",
                       "-avoid_negative_ts", "1", output_path]
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode == 0 and os.path.exists(output_path):
                file_size = os.path.getsize(output_path) / (1024 * 1024)
                successful += 1
                print(f"  ✓ Создан: {output_name} ({file_size:.1f} MB)")
            else:
                print(f"  ✗ Ошибка при создании: {output_name}")
                if result.stderr:
                    error_lines = result.stderr.split('\n')
                    relevant_errors = [line for line in error_lines if 'error' in line.lower() or 'failed' in line.lower()]
                    if relevant_errors:
                        print(f"  Детали: {relevant_errors[-1][:200]}")
        except Exception as e:
            print(f"  ✗ Ошибка обработки сегмента {idx}: {e}")
    print(f"\n{'='*50}\nРазделение завершено: {successful}/{len(segments)} успешно\n{'='*50}")
    return successful > 0

def finalize_segments_for_split(segments, downloaded_video_file, min_gap_sec=1):
    """Гарантирует, что у каждого сегмента есть end, сегменты монотонны и не пустые."""
    def t2s(hms: str) -> int:
        h, m, s = [int(x) for x in hms.split(":")]
        return h*3600 + m*60 + s

    video_duration = get_video_duration(downloaded_video_file) or "99:59:59"
    segs = [dict(s) for s in segments]

    # заполним end, если отсутствует
    for i, seg in enumerate(segs):
        if not seg.get("end"):
            seg["end"] = segs[i+1]["start"] if i+1 < len(segs) else video_duration

    # фильтрация пустых/обратных и склейка слишком близких
    out = []
    last_end = -10**9
    for seg in segs:
        if not seg.get("start") or not seg.get("end"):
            continue
        if t2s(seg["end"]) <= t2s(seg["start"]):
            continue
        if out and (t2s(seg["start"]) - last_end) < min_gap_sec:
            # Слишком близко к предыдущему — расширим прошлый
            out[-1]["end"] = seg["end"]
        else:
            out.append(seg)
        last_end = t2s(out[-1]["end"])
    return out

def select_mp3_quality(source_abr=None, auto_best=False):
    """Выбирает качество MP3."""
    qualities = [320, 256, 192, 128, 96, 64, 32, 16]
    if auto_best:
        if source_abr and source_abr > 0:
            for q_val in qualities:
                if source_abr >= q_val:
                    print(f"Автоматический выбор качества MP3: {q_val} kbps")
                    return str(q_val)
            return str(qualities[-1])
        else:
            return str(qualities[0])
    print("\nВыберите качество MP3:")
    if source_abr and source_abr > 0:
        print(f"(Исходный битрейт: {source_abr} kbps)")
    for i, q_val in enumerate(qualities):
        print(f"  {i}) {q_val} kbps")
    while True:
        try:
            choice = int(input("Выберите номер качества MP3: "))
            if 0 <= choice < len(qualities):
                return str(qualities[choice])
            print("Неверный номер. Попробуйте снова.")
        except ValueError:
            print("Пожалуйста, введите число.")
        except KeyboardInterrupt:
            print("\nПрерывание пользователем.")
            sys.exit(0)

def run_transcription(mp3_path, language="arabic", model_name="default"):
    """Запускает транскрипцию."""
    try:
        print(f"\nЗапуск транскрипции: {os.path.basename(mp3_path)}")
        script_dir = os.path.dirname(os.path.abspath(__file__))
        transcribe_script_path = os.path.join(script_dir, "transcribe.py")
        if not os.path.exists(transcribe_script_path):
            print(f"Скрипт транскрипции не найден: {transcribe_script_path}")
            return False
        command = [sys.executable, transcribe_script_path, mp3_path, language]
        if model_name != "default":
            command.append(model_name)
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=3600, encoding='utf-8', errors='replace'
        )
        if result.returncode == 0:
            print("Транскрипция завершена успешно")
            if result.stdout:
                print("Вывод:", result.stdout)
            return True
        else:
            print(f"Ошибка транскрипции (код: {result.returncode})")
            if result.stderr:
                print("Ошибка:", result.stderr)
            return False
    except subprocess.TimeoutExpired:
        print("Транскрипция прервана по таймауту")
        return False
    except Exception as e:
        print(f"Ошибка при запуске транскрипции: {e}")
        return False

def main():
    """Основная функция."""
    print("=== YouTube Downloader для Android ===")
    if not check_dependencies():
        print("Необходимые зависимости не найдены. Завершение.")
        return
    try:
        model_configurations = load_model_config()
        url = input("\nВведите ссылку: ").strip()
        if not url:
            print("Ссылка не может быть пустой.")
            return

        # Определение типа
        auto_detected_type = detect_url_type(url)
        print(f"Определен тип: {'Плейлист' if auto_detected_type == 'playlist' else 'Одиночное видео'}")
        confirm_choice = get_numeric_choice(
            "Правильно?",
            ["Да", "Нет, это плейлист", "Нет, это одиночное видео"],
            allow_enter_for_default=True,
            default_index=0
        )
        if confirm_choice == 1:
            url_type = 'playlist'
        elif confirm_choice == 2:
            url_type = 'video'
        else:
            url_type = auto_detected_type

        playlist_info = None
        video_info_for_formats = None
        download_title = "YT_Download"
        is_playlist_download = (url_type == 'playlist')
        total_items = 1

        if is_playlist_download:
            print("\nПолучение информации о плейлисте...")
            playlist_info = get_media_info(url, is_playlist_hint=True, quiet_mode=False)
            if not playlist_info or 'entries' not in playlist_info:
                print("Не удалось получить информацию о плейлисте.")
                return
            entries = [e for e in playlist_info['entries'] if e is not None]
            if not entries:
                print("Плейлист пуст.")
                return
            download_title = sanitize_filename(playlist_info.get('title', 'YT_Playlist'))
            total_items = len(entries)
            print(f"Плейлист: {download_title}\nВсего видео: {total_items}")
            first_video_entry = entries[0]
            first_video_url = first_video_entry.get('url') or first_video_entry.get('webpage_url') or first_video_entry.get('id')
            if not first_video_url:
                print("Не удалось получить URL первого видео.")
                return
            print("Получение форматов...")
            video_info_for_formats = get_video_specific_info(first_video_url, quiet_mode=False)
        else:
            print("\nПолучение информации о видео...")
            video_info_for_formats = get_media_info(url, quiet_mode=False)
            if not video_info_for_formats:
                print("Не удалось получить информацию о видео.")
                return
            download_title = sanitize_filename(video_info_for_formats.get('title', 'YT_Video'))
            print(f"Видео: {download_title}")

        if not video_info_for_formats or 'formats' not in video_info_for_formats:
            print("Не удалось получить форматы.")
            return
        all_formats = video_info_for_formats.get('formats', [])
        if not all_formats:
            print("Форматы не найдены.")
            return

        # Выбор качества
        print("\nВыбери качество:")
        quality_choice = get_numeric_choice(
            "",
            [
                "Авто (лучшее видео)",
                "Видео ≤ 1080p",
                "Видео ≤ 720p",
                "Видео ≤ 360п",
                "Только аудио (лучшее)"
            ],
            allow_enter_for_default=True,
            default_index=0
        )
        selected_format, is_audio_only = get_quality_format(all_formats, quality_choice)
        postprocessors_opts = []
        transcription_mode = False
        split_mode = False
        selected_language = "arabic"
        selected_model = "default"

        if is_audio_only:
            extra_choice = get_numeric_choice(
                "\nЧто делать с аудио?",
                ["Просто скачать", "Конвертировать в MP3", "MP3 + Транскрипция"],
                allow_enter_for_default=True,
                default_index=0
            )
            if extra_choice >= 1:
                mp3_quality = select_mp3_quality(auto_best=(extra_choice == 2))
                postprocessors_opts = [{
                    'key': 'FFmpegExtractAudio',
                    'preferredcodec': 'mp3',
                    'preferredquality': mp3_quality
                }]
                if extra_choice == 2:
                    transcription_mode = True
                    lang_map = {
                        "Арабский": "arabic",
                        "Русский": "russian",
                        "Английский": "english",
                        "Турецкий": "turkish",
                        "Азербайджанский": "azerbaijani"
                    }
                    lang_names = list(lang_map.keys())
                    lang_choice = get_numeric_choice(
                        "\nЯзык транскрипции:",
                        lang_names,
                        allow_enter_for_default=True,
                        default_index=0
                    )
                    selected_language = lang_map[lang_names[lang_choice]]
                    lang_config = model_configurations.get(selected_language, {})
                    available_models = lang_config.get("models", ["openai/whisper-large-v3"])
                    if len(available_models) == 1:
                        selected_model = available_models[0]
                        print(f"Модель: {selected_model}")
                    else:
                        default_model = lang_config.get("default", available_models[0])
                        default_index = available_models.index(default_model) if default_model in available_models else 0
                        model_choice = get_numeric_choice(
                            "\nМодель:",
                            available_models,
                            allow_enter_for_default=True,
                            default_index=default_index
                        )
                        selected_model = available_models[model_choice]
        else:
            if not is_playlist_download:
                split_choice = get_numeric_choice(
                    "\nРазделить видео по таймкодам?",
                    ["Нет", "Да, автоматически найти главы", "Да, ввести таймкоды вручную"],
                    allow_enter_for_default=True,
                    default_index=0
                )
                if split_choice > 0:
                    split_mode = True

        # Диапазон плейлиста
        start_index = 0
        end_index = None
        if is_playlist_download:
            print(f"\nВсего видео в плейлисте: {total_items}")
            range_input = input("Скачать диапазон (например: 1-5 или 3,7,9 или Enter=все): ").strip()
            if range_input:
                selected_indices = parse_chapter_selection(range_input, total_items)
                if selected_indices:
                    start_index = selected_indices[0] - 1
                    end_index = selected_indices[-1]
                    print(f"Будут скачаны видео с {selected_indices[0]} по {selected_indices[-1]}")
                else:
                    print("Неверный формат. Будут скачаны все видео.")

        # Путь сохранения
        save_dir_base = get_android_download_path()
        save_dir = os.path.join(save_dir_base, download_title)
        try:
            os.makedirs(save_dir, exist_ok=True)
            print(f"\nПуть сохранения: {save_dir}")
        except Exception as e:
            print(f"Ошибка создания директории: {e}")
            save_dir = save_dir_base
            print(f"Использую базовый путь: {save_dir}")

        # Шаблон имени
        output_template_base = '%(title)s'
        if is_playlist_download:
            num_digits = len(str(total_items))
            output_template_base = f'%(playlist_index)0{num_digits}d - %(title)s'

        # Опции yt-dlp
        ydl_opts = {
            'format': selected_format,
            'outtmpl': os.path.join(save_dir, output_template_base + '.%(ext)s'),
            'retries': 10,
            'fragment_retries': 20,
            'continuedl': True,
            'concurrent_fragment_downloads': 3,
            'nopart': True,
            'postprocessors': postprocessors_opts,
            'nocheckcertificate': True,
            'no_warnings': True,
        }
        if is_playlist_download:
            ydl_opts['playliststart'] = start_index + 1
            if end_index:
                ydl_opts['playlistend'] = end_index
            ydl_opts['noplaylist'] = False
        else:
            ydl_opts['noplaylist'] = True
        if quality_choice < 4 and not postprocessors_opts:
            ydl_opts['merge_output_format'] = 'mp4'

        # Хуки
        downloaded_mp3_files = []
        downloaded_video_file = None
        downloaded_video_files = []  # для плейлистов

        def download_hook(d):
            nonlocal downloaded_video_file, downloaded_video_files, downloaded_mp3_files
            try:
                if d['status'] == 'finished':
                    filepath = d.get('filepath') or d.get('filename')
                    if not filepath:
                        return
                    base = os.path.basename(filepath)
                    # временные сегменты (не финальные файлы)
                    is_temp_file = bool(re.search(r'\.f\d+\.(mp4|m4a|webm)$', base))

                    # Если был сконфигурирован MP3-экстрактор — проверим mp3
                    if postprocessors_opts and any(p.get('preferredcodec') == 'mp3' for p in postprocessors_opts):
                        base_noext, _ = os.path.splitext(filepath)
                        mp3_filepath = base_noext + ".mp3"
                        if os.path.exists(mp3_filepath):
                            clean_name = clean_filename_from_playlist(os.path.basename(mp3_filepath))
                            clean_path = os.path.join(os.path.dirname(mp3_filepath), clean_name)
                            if mp3_filepath != clean_path:
                                try:
                                    os.rename(mp3_filepath, clean_path)
                                    downloaded_mp3_files.append(clean_path)
                                    print(f"Завершено: {clean_name}")
                                except Exception:
                                    downloaded_mp3_files.append(mp3_filepath)
                                    print(f"Завершено: {os.path.basename(mp3_filepath)}")
                            else:
                                downloaded_mp3_files.append(mp3_filepath)
                                print(f"Завершено: {os.path.basename(mp3_filepath)}")
                        else:
                            if not is_temp_file:
                                print(f"Завершено: {os.path.basename(filepath)}")
                        return  # для аудио дальше ничего не делаем

                    # Видео: пропускаем временные фрагменты
                    if is_temp_file:
                        print(f"Загружен фрагмент: {os.path.basename(filepath)}")
                        return

                    # Переименуем финальный файл при необходимости
                    if ('⧸' in base) or ('/' in base):
                        clean_name = base.replace('⧸', '_').replace('/', '_')
                        clean_path = os.path.join(os.path.dirname(filepath), clean_name)
                        try:
                            import time
                            time.sleep(0.5)
                            if os.path.exists(filepath):
                                os.rename(filepath, clean_path)
                                filepath = clean_path
                                print(f"Завершено и переименовано: {clean_name}")
                        except Exception:
                            print(f"Завершено: {os.path.basename(filepath)}")
                    else:
                        print(f"Завершено: {os.path.basename(filepath)}")

                    if is_playlist_download:
                        clean_name = clean_filename_from_playlist(os.path.basename(filepath))
                        clean_path = os.path.join(os.path.dirname(filepath), clean_name)
                        if filepath != clean_path:
                            try:
                                os.rename(filepath, clean_path)
                                filepath = clean_path
                            except Exception:
                                pass
                        downloaded_video_files.append(filepath)
                        downloaded_video_file = filepath
                    else:
                        downloaded_video_file = filepath

                elif d['status'] == 'downloading':
                    percent = d.get('_percent_str', 'N/A')
                    if percent != 'N/A':
                        print(f"\rСкачивание: {percent}", end='', flush=True)
            except Exception as e:
                print(f"Ошибка в хуке: {e}")

        ydl_opts['progress_hooks'] = [download_hook]

        def postprocessor_hook(d):
            nonlocal downloaded_video_file
            try:
                if d['status'] == 'finished':
                    filepath = d.get('info_dict', {}).get('filepath') or d.get('filepath')
                    if filepath and os.path.exists(filepath):
                        if '⧸' in os.path.basename(filepath):
                            clean_name = os.path.basename(filepath).replace('⧸', '_').replace('/', '_')
                            clean_path = os.path.join(os.path.dirname(filepath), clean_name)
                            try:
                                os.rename(filepath, clean_path)
                                downloaded_video_file = clean_path
                                print(f"\nФинальный файл: {clean_name}")
                            except Exception:
                                downloaded_video_file = filepath
                                print(f"\nФинальный файл: {os.path.basename(filepath)}")
                        else:
                            downloaded_video_file = filepath
            except Exception:
                pass

        ydl_opts['postprocessor_hooks'] = [postprocessor_hook]

        print("\nНачинаю скачивание...")
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])
        print("\n\nСкачивание завершено!")

        # Поиск финального файла, если split включён, а путь не поймали хуком
        if split_mode and not downloaded_video_file:
            print("\nПоиск скачанного видео...")
            for item in os.listdir(save_dir):
                if item.endswith(".mp4") and not item.startswith('.'):
                    potential_file = os.path.join(save_dir, item)
                    if os.path.isfile(potential_file):
                        if '⧸' in item or '/' in item:
                            clean_name = item.replace('⧸', '_').replace('/', '_')
                            clean_path = os.path.join(save_dir, clean_name)
                            try:
                                print(f"Переименование файла...\n  Было: {item}\n  Стало: {clean_name}")
                                os.rename(potential_file, clean_path)
                                downloaded_video_file = clean_path
                            except Exception as e:
                                print(f"Не удалось переименовать: {e}")
                                downloaded_video_file = potential_file
                        else:
                            downloaded_video_file = potential_file
                        print(f"Найдено: {os.path.basename(downloaded_video_file)}")
                        break

        # Обработка разделения по таймкодам
        if split_mode and downloaded_video_file:
            print("\n" + "="*50)
            print("=== Разделение видео по таймкодам ===")
            print("="*50)

            segments = []

            # 1) Главы из метаданных YouTube (если есть)
            if video_info_for_formats and 'chapters' in video_info_for_formats:
                yt_chapters = video_info_for_formats.get('chapters', [])
                if yt_chapters:
                    print(f"\nНайдено {len(yt_chapters)} глав в метаданных видео:")
                    for idx, ch in enumerate(yt_chapters, 1):
                        start_time = ch.get('start_time', 0)
                        h, remainder = divmod(start_time, 3600)
                        m, s = divmod(remainder, 60)
                        time_str = f"{int(h):02d}:{int(m):02d}:{int(s):02d}"
                        title = ch.get('title', f'Глава {idx}')
                        print(f"  {idx}. {time_str} - {title}")
                        segments.append({'start': time_str, 'end': None, 'name': title})

            # 2) Если глав нет — парсим из описания
            if not segments and video_info_for_formats:
                description = video_info_for_formats.get('description', '')
                parsed = parse_chapters_from_description(description)
                if parsed:
                    print(f"\nНайдено {len(parsed)} глав в описании видео:")
                    for idx, (num, t, name) in enumerate(parsed, 1):
                        print(f"  {idx}. {t} - {name}")
                        segments.append({'start': t, 'end': None, 'name': name})

            # 3) Если всё ещё пусто — ручной ввод / Gemini / пропуск
            if not segments:
                choice = get_numeric_choice(
                    "Главы не найдены. Что сделать?",
                    ["Ввести таймкоды вручную", "Сгенерировать главы из автосабов YouTube (Gemini)", "Пропустить"],
                    allow_enter_for_default=True,
                    default_index=1
                )

                if choice == 0:
                    manual_segments = manual_timecode_input()
                    if manual_segments:
                        segments = manual_segments

                elif choice == 1:
                    vd = get_video_duration(downloaded_video_file) or "99:59:59"
                    ai_segments = propose_chapters_from_youtube_url(
                        url,
                        work_dir=save_dir,              # куда положить .srt
                        video_duration_hhmmss=vd
                    )
                    if ai_segments:
                        print(f"Gemini предложил {len(ai_segments)} глав:")
                        for i, seg in enumerate(ai_segments, 1):
                            print(f"  {i}. {seg['start']} - {seg['end']}: {seg['name']}")
                        segments = ai_segments
                    else:
                        print("Не удалось получить главы из Gemini/автосабов.")

                else:
                    print("Разделение пропущено.")

            # 4) Если сегменты появились — дожмём и режем
            if segments:
                # === ВЫБОР ПЛОТНОСТИ ГЛАВ + НОРМАЛИЗАЦИЯ ===
                density_choice = get_numeric_choice(
                    "\nСтепень детализации глав?",
                    ["Минимум (3–5)", "Сбалансировано (6–10)", "Детально (до 15)"],
                    allow_enter_for_default=True,
                    default_index=1
                )
                density_map = {0: "minimal", 1: "balanced", 2: "detailed"}
                density_mode = density_map[density_choice]

                # ребалансируем через нормализатор из модуля
                from chapters_from_llm_gemini import _normalize_and_clip_chapters
                video_duration = get_video_duration(downloaded_video_file) or "99:59:59"
                segments = _normalize_and_clip_chapters(segments, video_duration, mode=density_mode)

                # быстрый инлайн-хелпер
                def _t2s(hms: str) -> int:
                    h, m, s = [int(x) for x in hms.split(":")]
                    return h*3600 + m*60 + s

                video_duration = get_video_duration(downloaded_video_file) or "99:59:59"
                segs = []
                for i, seg in enumerate(segments):
                    st = seg.get("start")
                    en = seg.get("end") or (segments[i+1]["start"] if i+1 < len(segments) else video_duration)
                    name = seg.get("name") or f"Часть {i+1:02d}"
                    if st and en and _t2s(en) > _t2s(st):
                        segs.append({"start": st, "end": en, "name": name})

                # добавим префиксы "01 - " (имя файла формируется из seg['name'])
                num_width = max(2, len(str(len(segs))))
                for i, seg in enumerate(segs, 1):
                    base = seg["name"]
                    seg["name"] = f"{i:0{num_width}d} - {base}"

                # предпросмотр
                print(f"\nВсего сегментов к нарезке: {len(segs)}")
                for idx, seg in enumerate(segs, 1):
                    print(f"  {idx}. {seg['start']} - {seg['end']}: {seg['name']}")

                confirm_choice = get_numeric_choice(
                    "\nНачать разделение по этим главам?",
                    ["Да", "Нет"],
                    allow_enter_for_default=True,
                    default_index=0
                )
                if confirm_choice == 0:
                    chapters_dir = os.path.join(save_dir, "chapters")
                    try:
                        os.makedirs(chapters_dir, exist_ok=True)
                    except Exception as e:
                        print(f"Не удалось создать папку для сегментов: {e}")
                        chapters_dir = save_dir

                    # ← нарезаем
                    split_video_by_segments(downloaded_video_file, segs, chapters_dir)
                else:
                    print("Разделение отменено.")

        # Транскрипция
        if transcription_mode:
            print("\n" + "="*50)
            print("=== Транскрипция аудио ===")
            print("="*50)
            if not downloaded_mp3_files:
                print("\nПоиск MP3 файлов...")
                for item in sorted(os.listdir(save_dir)):
                    if item.endswith(".mp3") and not item.endswith(".mp3.txt"):
                        downloaded_mp3_files.append(os.path.join(save_dir, item))
            if not downloaded_mp3_files:
                print("MP3 файлы не найдены.")
            else:
                print(f"Найдено файлов: {len(downloaded_mp3_files)}")
                successful = 0
                for mp3_path in downloaded_mp3_files:
                    if run_transcription(mp3_path, selected_language, selected_model):
                        successful += 1
                print(f"\nТранскрипция завершена: {successful}/{len(downloaded_mp3_files)}")

        print("\n" + "="*50)
        print("Все операции завершены!")
        print("="*50)

    except KeyboardInterrupt:
        print("\n\nПрерывание пользователем.")
    except Exception as e:
        print(f"\nОшибка: {e}")
        print("Подробности ошибки:")
        traceback.print_exc()

if __name__ == "__main__":
    main()