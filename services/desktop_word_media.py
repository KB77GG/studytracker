"""Read existing dictionary recordings and speech caches without invoking a provider."""

import os
import stat
from io import BytesIO
from pathlib import Path

from flask import current_app, send_file

from api import dictation

MAX_BYTES = 8 * 1024 * 1024
BOUND_DIRS = {"dictation", "dictation_audio", "tts_cache"}


def _read(root, path):
    # Only dictionary directories under the configured upload root. Never
    # follow a link, block on a pipe, or serve a non-media file as a clip.
    try:
        relative = path.relative_to(root)
        if (
            not relative.parts
            or relative.parts[0] not in BOUND_DIRS
            or ".." in relative.parts
            or path.suffix.lower() not in {".mp3", ".wav"}
            or path.resolve(strict=True) != root.resolve(strict=True) / relative
        ):
            return None
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        with os.fdopen(os.open(path, flags), "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= MAX_BYTES:
                return None
            data = stream.read(MAX_BYTES + 1)
            if len(data) != info.st_size:
                return None
    except (OSError, ValueError, RuntimeError):
        return None
    if path.suffix.lower() == ".wav":
        if data.startswith(b"RIFF") and data[8:12] == b"WAVE" and len(data) > 44:
            return data, "audio/wav"
    elif len(data) >= 4 and (data.startswith(b"ID3") or (data[0] == 255 and data[1] & 224 == 224)):
        return data, "audio/mpeg"
    return None


def recording(word, numeric):
    base = Path(current_app.root_path)
    root = Path(current_app.config.get("UPLOAD_FOLDER", base / "uploads"))
    for name in (word.audio_us, word.audio_uk):
        if name and (clip := _read(root, base / name)):
            return clip

    text, options = dictation.word_speech_request(word, numeric)
    if not text or (numeric and not options.get("spoken_text")):
        return None
    speech = dictation._dictation_tts_text(options.get("spoken_text", text))
    preferred = options["preferred_providers"] or []
    providers = dict.fromkeys(
        [
            *preferred,
            "youdao",
            "kokoro",
            *dictation._dictation_tts_provider_order(),
            *dictation._dictation_tts_generation_provider_order(),
        ]
    )
    fallback = None
    for provider in providers:
        # New numeric snapshots must use the exact reviewed spoken form.
        candidates = dictation._dictation_tts_cache_candidates(
            text,
            speech,
            [provider],
            include_legacy=provider == "kokoro" and not numeric,
            create=False,
        )
        if provider not in (*preferred, "youdao", "kokoro") and fallback:
            return fallback
        for _, path in candidates:
            clip = _read(root, path)
            if not clip:
                continue
            if provider != "youdao" or dictation._is_high_quality_mp3(clip[0]):
                return clip
            fallback = clip
    return fallback


def response(clip):
    data, mime = clip
    # BytesIO keeps the cache filename, dates and path-derived ETag private.
    result = send_file(BytesIO(data), mimetype=mime, conditional=True, etag=False)
    result.headers.update(
        {
            "Accept-Ranges": "bytes",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        }
    )
    return result
