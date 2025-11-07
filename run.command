#!/bin/bash
echo "Активация venv..."
source "$(dirname "$0")/.venv/bin/activate"

# <<< ДОБАВЬ ЭТО >>>
export PYTHONPATH="$(dirname "$0")":$PYTHONPATH
# загружаем .env в окружение текущего процесса (одним махом)
if [ -f "$(dirname "$0")/.env" ]; then
  set -a
  source "$(dirname "$0")/.env"
  set +a
fi
echo "Запуск Python-скрипта..."

# 2. Запускаем ваш Python-скрипт
#    ОБЯЗАТЕЛЬНО ЗАМЕНИТЕ 'your_script.py' НА ИМЯ ВАШЕГО ФАЙЛА
python yt.py


# 3. (Опционально) Это не даст терминалу закрыться сразу
echo "---------------------------------"
echo "Скрипт завершен. Нажмите Enter, чтобы закрыть окно."
read