"""Rehearse the desk in the existing sample host and its private partitions."""

from taskcare.lab import Lab as CareLab

from .service import create_app


class Lab(CareLab):
    def app_factory(self, library, lang, *, testing):
        return create_app(self, lang, testing=testing)
