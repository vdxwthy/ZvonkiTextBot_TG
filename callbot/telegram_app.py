import asyncio
from html import escape
import logging
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from telegram import LinkPreviewOptions, Message, ReplyParameters, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest, RetryAfter
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

from .config import Settings
from .transcription import Transcriber

logger = logging.getLogger(__name__)
DOWNLOAD_LIMIT = 20 * 1024 * 1024
MESSAGE_LIMIT = 4000  # Leaves room below Telegram's 4096 UTF-16 character limit.
MEDIA_SUFFIXES = {".wav", ".ogg", ".opus", ".oga", ".mp3", ".m4a", ".aac", ".flac"}


def audio_attachment(message: Message):
    if message.audio or message.voice:
        return message.audio or message.voice
    document = message.document
    if document and (
        (document.mime_type or "").lower().startswith("audio/")
        or Path(document.file_name or "").suffix.lower() in MEDIA_SUFFIXES
    ):
        return document
    return None


def split_message(text: str) -> list[str]:
    chunks: list[str] = []
    remaining = text
    while remaining:
        if len(remaining.encode("utf-16-le")) // 2 <= MESSAGE_LIMIT:
            chunk = remaining.strip()
            if chunk:
                chunks.append(chunk)
            break

        size = 0
        cut = 0
        last_space = 0
        for index, character in enumerate(remaining):
            units = 2 if ord(character) > 0xFFFF else 1
            if size + units > MESSAGE_LIMIT:
                break
            size += units
            cut = index + 1
            if character.isspace():
                last_space = cut

        cut = last_space or cut
        chunk = remaining[:cut].strip()
        if chunk:
            chunks.append(chunk)
        remaining = remaining[cut:].lstrip()
    return chunks


async def chat_id(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.message
    if message is None or message.from_user is None or message.from_user.is_bot:
        return
    response = f"ID чата: {message.chat_id}"
    response += (
        "\nЧтобы включить расшифровку здесь, добавь этот ID в TELEGRAM_CHAT_IDS "
        "и перезапусти бота."
    )
    source = message.reply_to_message and message.reply_to_message.from_user
    if source and source.is_bot:
        response += f"\nID бота-отправителя: {source.id}"
    await message.reply_text(response)


def recording_handler(settings: Settings, transcriber: Transcriber):
    async def handle(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        message = update.message
        if message is None or message.chat_id not in settings.chat_ids:
            return
        sender = message.from_user
        if sender and sender.id == context.bot.id:
            return
        if settings.source_bot_id is not None and (
            sender is None or sender.id != settings.source_bot_id
        ):
            return
        recording = audio_attachment(message)
        if recording is None:
            return

        too_large = "Запись больше 20 МБ. Telegram не даст боту скачать такой файл."
        if (recording.file_size or 0) > DOWNLOAD_LIMIT:
            await reply(message, too_large)
            return

        try:
            with TemporaryDirectory(prefix="callbot-") as directory:
                path = Path(directory) / "recording"
                remote = await context.bot.get_file(recording.file_id)
                await remote.download_to_drive(path, read_timeout=60)
                transcript = await asyncio.to_thread(transcriber.transcribe, path)
        except BadRequest as exc:
            if "file is too big" in str(exc).lower():
                await reply(message, too_large)
                return
            logger.warning("Ошибка получения записи: %s", type(exc).__name__)
            await reply(message, "Не удалось скачать запись звонка.")
            return
        except Exception as exc:
            logger.warning("Ошибка обработки записи: %s", type(exc).__name__)
            await reply(message, "Не удалось расшифровать запись звонка.")
            return

        await reply(message, transcript)

    return handle


async def reply(message: Message, text: str) -> None:
    for chunk in split_message(text):
        for attempt in range(3):
            try:
                await message.reply_text(
                    f"<blockquote expandable>{escape(chunk, quote=False)}</blockquote>",
                    parse_mode=ParseMode.HTML,
                    reply_parameters=ReplyParameters(
                        message_id=message.message_id, allow_sending_without_reply=False
                    ),
                    link_preview_options=LinkPreviewOptions(is_disabled=True),
                )
                break
            except RetryAfter as exc:
                if attempt == 2:
                    raise
                delay = exc.retry_after
                seconds = delay.total_seconds() if isinstance(delay, timedelta) else delay
                await asyncio.sleep(seconds + 0.5)


async def report_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.warning("Ошибка Telegram: %s", type(context.error).__name__)


def run_bot(settings: Settings, transcriber: Transcriber) -> None:
    app = Application.builder().token(settings.telegram_token).concurrent_updates(False).build()
    app.add_handler(CommandHandler("id", chat_id))
    if settings.chat_ids:
        app.add_handler(
            MessageHandler(filters.AUDIO | filters.VOICE | filters.Document.ALL,
                           recording_handler(settings, transcriber))
        )
    app.add_error_handler(report_error)
    app.run_polling(allowed_updates=["message"])
