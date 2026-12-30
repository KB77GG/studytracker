"""A second, optional presentation layer on the validated D5.32 projection."""

from copy import deepcopy

from marks.occurrences import MarkedSource
from reader.source import require

from services.reading_study_task_resources import _digest

from .alignment import annotate
from .fixtures import CLOCK, COMPANIONS, GAPS, OMIT


class NotesSource(MarkedSource):
    # An optional host can pin several assigned editions to specific tasks.
    # Earlier labs only accept the original clock story.
    assigned = None

    def __init__(self, db, notes, editions, approved):
        # The previous image must retain its own companion identity when
        # the host constructs a replacement, even after in-place mutations.
        self.approved = approved
        self.companions = {key: self.identity(notes, key) for _, key in approved}
        # Never give the common projector a malformed English object. It
        # checks snapshot_hash even when rendering a Chinese-only draft.
        verified = {
            key: deepcopy(notes[key])
            for key, expected in COMPANIONS.items()
            if self.companions.get(key) == expected
        }
        super().__init__(db, verified, editions)

    @staticmethod
    def identity(notes, version):
        if not isinstance(notes, dict) or "snapshot_hash" in notes:
            return False
        if version not in notes:
            return None
        try:
            return _digest(notes[version])
        except (ValueError, TypeError, RecursionError):
            return False

    def _checked(self, snapshot):
        super()._checked(snapshot)
        key = snapshot["passage_id"], snapshot["snapshot_hash"]
        require(key in self.approved)
        if key[1] == GAPS:
            require(snapshot["payload"]["omitted_notes"] == OMIT)
        return snapshot

    def read(self, grant, now, current_version):
        if grant.task is not None:
            if self.assigned is None:
                require(grant.version == CLOCK)
            else:
                require((grant.account, grant.task, grant.passage, grant.version) in self.assigned)
        if grant.language == "en":
            identity = self.identity(self.notes, grant.version)
            require(identity == self.companions.get(grant.version))
            require(identity is None or identity == COMPANIONS.get(grant.version))
        view = super().read(grant, now, current_version)
        missing = OMIT if grant.version == GAPS else {}
        for row in view["sentences"]:
            annotate(row, missing.get(row["id"], ()))
        # A consistency check for stale/mixed response fields, not a grant.
        # Check identity again with the active ticket before displaying.
        view["notesHash"] = _digest(
            dict(view, passage=grant.passage, version=grant.version, lang=grant.language)
        )
        return view
