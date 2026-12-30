"""The original eight synthetic drafts, accounts, grants and host controls."""

from marks.lab import ISLAND, PASSAGES, PENDING
from marks.lab import Lab as MarksLab

from .library import ContextShelf
from .search import ContextProgress
from .service import create_app

__all__ = ["Lab", "ISLAND", "PASSAGES", "PENDING"]


class Lab(MarksLab):
    progress_type = ContextProgress
    shelf_type = ContextShelf
    app_factory = staticmethod(create_app)
