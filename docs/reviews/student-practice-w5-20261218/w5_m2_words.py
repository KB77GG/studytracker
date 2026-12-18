import os
import subprocess
import sys
import threading
from pathlib import Path

where = Path(sys.argv[1]).resolve()
base = where / "base"
os.chdir(base)
assert not Path(".env").exists() and not Path("app.db").exists() and not Path(".git").exists()
sys.path.insert(0, str(base))
from werkzeug.serving import WSGIRequestHandler, make_server

from models import VocabularyReviewItem, VocabularyReviewSession, VocabularyTaskSettlement
from tests.vocabulary_review_web_e2e_support import VocabularyReviewWebSandbox


class Quiet(WSGIRequestHandler):
    def log(self, *a):
        pass


s = VocabularyReviewWebSandbox()
try:
    s.app.config.update(
        PRACTICE_DESK_ENABLED=True,
        PRACTICE_INSTALL_ENABLED=True,
        PRACTICE_DESK_USER_IDS=str(s.users["student"]),
    )

    original = []
    change = s.set_time

    def advance(value):
        original.append(s.original_vocabulary_snapshot())
        assert VocabularyTaskSettlement.query.count() == 1
        change(value)

    s.set_time = advance
    with make_server("127.0.0.1", 0, s.app, request_handler=Quiet) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            subprocess.run(
                [
                    "node",
                    str(Path(__file__).resolve().with_suffix(".cjs")),
                    str(server.server_port),
                ],
                check=True,
                timeout=70,
            )
        finally:
            server.shutdown()
    assert len(original) == 1 and original[0] == s.original_vocabulary_snapshot()
    print("untouched original data", flush=True)
    with s.app.app_context():
        print(
            "sessions",
            VocabularyReviewSession.query.count(),
            "review items",
            VocabularyReviewItem.query.count(),
            "settlements",
            VocabularyTaskSettlement.query.count(),
        )
        assert (
            VocabularyReviewSession.query.one().status == "settled"
            and VocabularyReviewItem.query.count() == 1
        )
    assert not s.outbound_attempts
    print("PASS no outside")
finally:
    s.close()
