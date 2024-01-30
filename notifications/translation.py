from modeltranslation.translator import translator, TranslationOptions
from notifications.models import InAppNotificationType


class InAppNotificationTypeTranslationOptions(TranslationOptions):
    fields = ("name",)


translator.register(InAppNotificationType, InAppNotificationTypeTranslationOptions)
