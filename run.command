#!/bin/bash
set -e

cd "$(dirname "$0")"

echo "Активация .venv..."
if [ ! -d ".venv" ]; then
  echo "Создаю .venv..."
  python3 -m venv .venv
fi

# Всегда через source
# shellcheck disable=SC1091
source ".venv/bin/activate"

# Устанавливаем зафиксированные версии, если нужно
if [ -f requirements.txt ]; then
  echo "Установка зависимостей из requirements.txt..."
  python -m pip install --upgrade pip >/dev/null
  pip install -r requirements.txt
fi

echo "Запуск yt.py..."
python3 yt.py
echo "---------------------------------"
echo "Скрипт завершен. Нажмите Enter, чтобы закрыть окно."
read
