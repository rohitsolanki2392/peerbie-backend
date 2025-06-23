from django.apps import AppConfig


class PersonalAiConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'personal_ai'

    def ready(self):
        import personal_ai.signals
