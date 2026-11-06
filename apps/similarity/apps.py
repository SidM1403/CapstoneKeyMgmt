from django.apps import AppConfig


class SimilarityConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.similarity"
    verbose_name = "Originality & Code Similarity"

    def ready(self) -> None:
        import apps.similarity.signals  # noqa: F401
