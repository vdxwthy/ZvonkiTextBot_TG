import argparse
import logging
import shutil
import sys
from dataclasses import replace
from getpass import getpass
from pathlib import Path

from .config import Settings
from .transcription import Transcriber


def secret(value: str, name: str) -> str:
    if not value and sys.stdin.isatty():
        value = getpass(f"{name}: ").strip()
    if not value:
        raise ValueError(f"Укажи {name} в окружении или введи его при запуске в терминале.")
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description="Бот для расшифровки звонков")
    parser.add_argument("command", nargs="?", choices=("run", "transcribe"), default="run")
    parser.add_argument("audio", nargs="?", type=Path)
    args = parser.parse_args()
    if args.command == "transcribe":
        if args.audio is None or not args.audio.is_file():
            parser.error("Укажи путь к существующему аудиофайлу.")
    elif args.audio is not None:
        parser.error("Аудиофайл можно передать только команде transcribe.")

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    for name in ("httpx", "httpcore", "telegram"):
        logging.getLogger(name).setLevel(logging.CRITICAL)
    try:
        settings = Settings.from_env()
        needs_model = args.command == "transcribe" or bool(settings.chat_ids)
        if args.command == "run":
            settings = replace(
                settings, telegram_token=secret(settings.telegram_token, "TELEGRAM_BOT_TOKEN")
            )
        if needs_model:
            if shutil.which("ffmpeg") is None:
                raise ValueError("Установи ffmpeg и добавь его в PATH.")
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
    except (EOFError, KeyboardInterrupt):
        return 130

    transcriber = Transcriber(settings)
    if needs_model:
        print("Загружаю GigaAM. При первом запуске скачиваются веса.", file=sys.stderr)
        try:
            transcriber.load()
        except Exception as exc:
            print(
                f"GigaAM не загрузилась ({type(exc).__name__}). Проверь сеть "
                "и каталог кэша модели.",
                file=sys.stderr,
            )
            return 1
    if args.command == "transcribe":
        try:
            print(transcriber.transcribe(args.audio))
        except Exception as exc:
            print(f"Не удалось обработать файл ({type(exc).__name__}).", file=sys.stderr)
            return 1
    else:
        from .telegram_app import run_bot

        if settings.chat_ids:
            print("Бот ожидает новые записи в разрешённых чатах.", file=sys.stderr)
        else:
            print(
                "Режим настройки. Отправь боту /id в личном чате или тестовой группе "
                "и укажи TELEGRAM_CHAT_IDS.",
                file=sys.stderr,
            )
        try:
            run_bot(settings, transcriber)
        except Exception as exc:
            print(f"Не удалось запустить Telegram-бота ({type(exc).__name__}).",
                  file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
