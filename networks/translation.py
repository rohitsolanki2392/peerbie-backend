from modeltranslation.translator import translator, TranslationOptions
from networks.models import Member, Network


class NetworkTranslationOptions(TranslationOptions):
    fields = ("name",)


class MemberTranslationOptions(TranslationOptions):
    fields = (
        "formatted_role",
        "primary_role",
    )


translator.register(Network, NetworkTranslationOptions)
translator.register(Member, MemberTranslationOptions)
