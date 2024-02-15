from modeltranslation.translator import translator, TranslationOptions
from uploads.models import StockImage


class StockImageTranslationOptions(TranslationOptions):
    fields = ("description",)


translator.register(StockImage, StockImageTranslationOptions)
