from django.apps import AppConfig


class CollabConfig(AppConfig):
    name = "collab"

    def ready(self):
        from collab import signals  # noqa: F401  (connects the receivers)
