from modeltranslation.translator import translator, TranslationOptions
from manageable_apps.models import AppTemplateDepartment, AppTemplateIndustry



class AppTemplateDepartmentTranslationOptions(TranslationOptions):
    fields = ('name',)


class AppTemplateIndustryTranslationOptions(TranslationOptions):
    fields = ('name',)


translator.register(AppTemplateDepartment, AppTemplateDepartmentTranslationOptions)
translator.register(AppTemplateIndustry, AppTemplateIndustryTranslationOptions)
