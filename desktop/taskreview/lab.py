"""Use the exact task desk host and device, with a different page."""

from taskdesk.lab import Lab as TaskDesk

from .service import create_app


class Lab(TaskDesk):
    def app_factory(self, library, lang, *, testing):
        return create_app(self, lang, testing=testing)
