"""Keep all eight D5.30 fixtures, the assigned editions and the host controls."""

from paragraph.lab import ISLAND, PASSAGES, PENDING
from paragraph.lab import Lab as ParagraphLab

from .library import MarkedShelf
from .occurrences import MarkedProgress, MarkedSource
from .service import create_app

__all__ = ["Lab", "ISLAND", "PASSAGES", "PENDING"]


class Lab(ParagraphLab):
    progress_type = MarkedProgress
    shelf_type = MarkedShelf
    app_factory = staticmethod(create_app)

    def _open_source(self, db):
        return MarkedSource(db, self.notes, self.editions)
