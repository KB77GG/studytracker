"""Synthetic English recordings only, written to the disposable seed directory."""

import hashlib
import subprocess
import tempfile
from datetime import timedelta
from pathlib import Path


def speak(text, target):
    assert text and not target.exists()
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as stage:
        source = Path(stage) / "voice.aiff"
        subprocess.run(
            ["/usr/bin/say", "-v", "Samantha", "-o", source, text],
            timeout=12,
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        subprocess.run(
            [
                "/opt/homebrew/bin/ffmpeg",
                "-v",
                "error",
                "-nostdin",
                "-i",
                source,
                "-map_metadata",
                "-1",
                "-codec:a",
                "libmp3lame",
                "-b:a",
                "96k",
                "-write_xing",
                "0",
                "-id3v2_version",
                "0",
                target,
            ],
            timeout=12,
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    data = target.read_bytes()
    assert len(data) > 5000 and data[0] == 255 and text.encode() not in data
    return hashlib.sha256(data).hexdigest()


def run(app, manifest):
    from api import dictation
    from dictation_numeric import classify_numeric_dictation
    from models import DictationWord, Task, User, db
    from services.vocabulary_autonomous_review import review_summary, utc_naive
    from services.vocabulary_mastery import ensure_mastery, ensure_word_sense

    with app.app_context():
        path = Path(db.engine.url.database)
        assert path.name == "app.sqlite" and "w6-d0-env-" in str(path)
        root = Path(app.config["UPLOAD_FOLDER"])
        assert root.resolve() == path.resolve().parent / "uploads"
        account = manifest["pwa1"]["users"]["b"]
        student = db.session.get(User, account["id"])
        task = db.session.get(Task, manifest["pwa1"]["tasks"]["b"]["vocabulary"]["id"])
        assert task.student_name == account["name"] and task.listening_resource_type == "intensive"
        task.dictation_word_end = 2
        task.vocabulary_goal = "listening"
        task.practice_student_id = account["profile"]
        first, number, _, due = (
            DictationWord.query.filter_by(book_id=task.dictation_book_id)
            .order_by(DictationWord.sequence)
            .all()
        )
        assert (first.word, number.word, due.word) == ("abandon", "benefit", "derive")
        first.audio_us = str(root / "dictation" / "bound.mp3")
        number.word, number.translation = "£12.50", ""
        spoken = dictation._dictation_tts_text(classify_numeric_dictation(number.word)["tts_text"])
        clips = [
            speak("Abandon. Abandon.", Path(first.audio_us)),
            speak(spoken, dictation._dictation_tts_cache_path("dashscope", number.word, spoken)),
            speak("Derive. Derive.", dictation._dictation_tts_cache_path("kokoro", due.word)),
        ]
        assert len(set(clips)) == 3
        mastery = ensure_mastery(student, due, ensure_word_sense(due))
        mastery.audio_form_recall_stage = 0
        mastery.audio_form_recall_last_answered_at = utc_naive() - timedelta(days=3)
        mastery.audio_form_recall_next_due_at = utc_naive() - timedelta(days=2)
        db.session.commit()
        return {
            "due": review_summary(student)["review_due_count"],
            "clips": len(clips),
            "sha256": clips,
            "offlineVoice": "Samantha",
            "muted": True,
        }
