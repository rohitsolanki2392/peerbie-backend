from modeltranslation.translator import translator, TranslationOptions
from geo.models import PublicCategory


class PublicCategoryTranslationOptions(TranslationOptions):
    fields = ("name",)


translator.register(PublicCategory, PublicCategoryTranslationOptions)
