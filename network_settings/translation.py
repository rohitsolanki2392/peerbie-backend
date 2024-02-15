from modeltranslation.translator import translator, TranslationOptions
from network_settings.models import (
    Role,
    Service,
    Department,
    AvailabilityChoice,
    LocationCategory,
)


class RoleTranslationOptions(TranslationOptions):
    fields = ("name",)


class ServiceTranslationOptions(TranslationOptions):
    fields = ("name",)


class DepartmentTranslationOptions(TranslationOptions):
    fields = ("name",)


class AvailabilityChoiceTranslationOptions(TranslationOptions):
    fields = ("name",)


class LocationCategoryTranslationOptions(TranslationOptions):
    fields = ("name",)


translator.register(Role, RoleTranslationOptions)
translator.register(Service, ServiceTranslationOptions)
translator.register(Department, DepartmentTranslationOptions)
translator.register(AvailabilityChoice, AvailabilityChoiceTranslationOptions)
translator.register(LocationCategory, LocationCategoryTranslationOptions)
