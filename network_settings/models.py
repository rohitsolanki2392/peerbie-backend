from __future__ import unicode_literals

import copy
import json
import math
import uuid
import traceback
import logging

# import pytz
# # from uuid import UUID
# import copy
from collections import OrderedDict

import stripe
from django.contrib.postgres.fields import ArrayField
from datetime import datetime, timedelta

# from uuidfield import UUIDField
from django.utils import translation as translate_locale
from django.utils import translation
from django.utils.translation import ugettext as _
from django.db import models
from django.db.models import Avg
from django.contrib.gis.db import models as gismodels
from django.conf import settings
from django.contrib.auth.models import User
from django.db.models import QuerySet
from django.contrib.contenttypes.models import ContentType
from django.contrib.contenttypes.fields import GenericForeignKey

# from api.interfaces import ISerializable
from stripe.error import InvalidRequestError

from utils.datastructures import CustomEnum, get_date_in_months
from utils.cache.mixins import CacheableMixin

# from contributors.models import Account
from utils.cache.utils import cached

from notifications.models import InAppNotifications

# from utils.models import ListField
# from utils.datastructures import get_date_in_months
# from search.utils.postgresql import generate_tsquery


from django.contrib.postgres.search import SearchVector, SearchQuery
from django.db.models import Q

logger = logging.getLogger("network_settings.models")

DS_MEMBER_ID = "000001"
FIELD_NAME_MAP = {
    "department_name": {
        "model": "Department",
        "name": "name",
        "field": "name",
        "related_field": "department",
        "level": 1,
    },
    "volunteer_network_name": {
        "model": "Member",
        "name": "volunteer_network",
        "field": "volunteer_network",
        "related_field": "volunteer_network_id",
        "level": 1,
    },
    "current_city": {
        "model": "UserAddress",
        "name": "city",
        "field": "address",
        "related_field": "current_location",
        "level": 3,
    },
    "address_city": {
        "model": "Address",
        "name": "name",
        "field": "city",
        "related_field": "address",
        "level": 2,
    },
    "current_city_start": {
        "model": "UserAddress",
        "name": "start",
        "field": "start",
        "related_field": "current_location",
        "level": 2,
    },
    "location_name": {
        "model": "City",
        "name": "name",
        "field": "name",
        "related_field": "location",
        "level": 1,
    },
    "home_city": {
        "model": "UserAddress",
        "name": "city",
        "field": "address",
        "related_field": "hometown_location",
        "level": 3,
    },
    "contact_work_email": {
        "model": "ContactInformation",
        "name": "work_email",
        "field": "work_email",
        "related_field": "contact",
        "level": 2,
    },
    "address_building_number": {
        "model": "UserAddress",
        "name": "building_number",
        "field": "address",
        "related_field": "current_location",
        "level": 3,
    },
    "address_unit": {
        "model": "UserAddress",
        "name": "unit",
        "field": "address",
        "related_field": "current_location",
        "level": 2,
    },
    "current_street": {
        "model": "UserAddress",
        "name": "street1",
        "field": "address",
        "related_field": "current_location",
        "level": 3,
    },
}
GROUP_ROLES = {
    "graduate": OrderedDict(
        [
            (
                "department",
                {
                    "model": "Education",
                    "name": _("Department"),
                    "field": "department_name",
                    "key": "department",
                    "type": "department",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "year_start",
                {
                    "model": "Education",
                    "name": _("Start Date"),
                    "field": "start",
                    "key": "start",
                    "type": "date",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "year_end",
                {
                    "model": "Education",
                    "name": _("End Date"),
                    "field": "end",
                    "key": "end",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "type": "date",
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "email",
                {
                    "model": "Member",
                    "name": _("Email"),
                    "field": "contact_work_email",
                    "key": "email",
                    "type": "email",
                    "filterable": False,
                    "visible": True,
                    "mandatory": False,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
        ]
    ),
    "student": OrderedDict(
        [
            (
                "department",
                {
                    "model": "Education",
                    "name": _("Department"),
                    "field": "department_name",
                    "key": "department",
                    "type": "department",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "year_start",
                {
                    "model": "Education",
                    "name": _("Entry Date"),
                    "field": "start",
                    "key": "start",
                    "type": "year",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "year_end",
                {
                    "model": "Education",
                    "name": _("Graduation Date"),
                    "field": "end",
                    "key": "end",
                    "type": "year",
                    "filterable": False,
                    "visible": True,
                    "mandatory": False,
                    "value": None,
                    "simple": True,
                    "CP": False,
                    "valueLabel": None,
                },
            ),
            (
                "email",
                {
                    "model": "Member",
                    "name": _("Email"),
                    "field": "contact_work_email",
                    "key": "email",
                    "type": "email",
                    "filterable": False,
                    "visible": False,
                    "mandatory": False,
                    "value": None,
                    "simple": True,
                    "CP": False,
                    "valueLabel": None,
                },
            ),
            (
                "classmates",
                {
                    "name": _("My Classmates"),
                    "key": "classmates",
                    "value": None,
                    "simple": False,
                    "CP": True,
                    "valueLabel": None,
                    "filterable": True,
                    "related_fields": "start, department",
                },
            ),
        ]
    ),
    "alumni": OrderedDict(
        [
            (
                "profession",
                {
                    "model": "Member",
                    "name": _("Occupation"),
                    "field": "profession",
                    "key": "profession",
                    "type": "text",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": False,
                    "valueLabel": None,
                },
            ),
            (
                "location",
                {
                    "model": "Member",
                    "name": _("City"),
                    "field": "current_city",
                    "key": "location",
                    "type": "city",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "department",
                {
                    "model": "Education",
                    "name": _("Department"),
                    "field": "department_name",
                    "key": "department",
                    "type": "department",
                    "value": None,
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "year_start",
                {
                    "model": "Education",
                    "name": _("Entry Date"),
                    "field": "start",
                    "key": "start",
                    "type": "year",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "year_end",
                {
                    "model": "Education",
                    "name": _("Graduation Date"),
                    "field": "end",
                    "key": "end",
                    "type": "year",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": False,
                    "valueLabel": None,
                },
            ),
            (
                "classmates",
                {
                    "name": _("My Classmates"),
                    "key": "classmates",
                    "value": None,
                    "simple": False,
                    "CP": True,
                    "valueLabel": None,
                    "filterable": True,
                    "related_fields": "start, department",
                },
            ),
        ]
    ),
    "high_school_student": OrderedDict(
        [
            (
                "year_start",
                {
                    "model": "Education",
                    "name": _("Entry Date"),
                    "field": "start",
                    "key": "start",
                    "type": "year",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "year_end",
                {
                    "model": "Education",
                    "name": _("Graduation Date"),
                    "field": "end",
                    "key": "end",
                    "type": "year",
                    "filterable": False,
                    "visible": True,
                    "mandatory": False,
                    "value": None,
                    "simple": True,
                    "CP": False,
                    "valueLabel": None,
                },
            ),
            (
                "department",
                {
                    "model": "Education",
                    "name": _("Class"),
                    "field": "department_name",
                    "key": "department",
                    "type": "department",
                    "value": None,
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "simple": True,
                    "CP": False,
                    "valueLabel": None,
                },
            ),
            (
                "classmates",
                {
                    "name": _("My Classmates"),
                    "key": "classmates",
                    "value": None,
                    "simple": False,
                    "CP": True,
                    "valueLabel": None,
                    "filterable": True,
                    "related_fields": "start, department",
                },
            ),
        ]
    ),
    "high_school_alumni": OrderedDict(
        [
            (
                "profession",
                {
                    "model": "Member",
                    "name": _("Occupation"),
                    "field": "profession",
                    "key": "profession",
                    "type": "text",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": False,
                    "valueLabel": None,
                },
            ),
            (
                "location",
                {
                    "model": "Member",
                    "name": _("City"),
                    "field": "current_city",
                    "key": "location",
                    "type": "city",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "year_start",
                {
                    "model": "Education",
                    "name": _("Entry Date"),
                    "field": "start",
                    "key": "start",
                    "type": "year",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "year_end",
                {
                    "model": "Education",
                    "name": _("Graduation Date"),
                    "field": "end",
                    "key": "end",
                    "type": "year",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": False,
                    "valueLabel": None,
                },
            ),
            (
                "department",
                {
                    "model": "Education",
                    "name": _("Class"),
                    "field": "department_name",
                    "key": "department",
                    "type": "department",
                    "value": None,
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "simple": True,
                    "CP": False,
                    "valueLabel": None,
                },
            ),
            (
                "classmates",
                {
                    "name": _("My Classmates"),
                    "key": "classmates",
                    "value": None,
                    "simple": False,
                    "CP": True,
                    "valueLabel": None,
                    "filterable": True,
                    "related_fields": "start, department",
                },
            ),
        ]
    ),
    "faculty": OrderedDict(
        [
            (
                "department",
                {
                    "model": "Work",
                    "name": _("Department"),
                    "field": "department_name",
                    "key": "department",
                    "type": "department",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "year_start",
                {
                    "model": "Work",
                    "name": _("Start Date"),
                    "field": "start",
                    "key": "start",
                    "type": "year",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "title",
                {
                    "model": "Work",
                    "name": _("Title"),
                    "field": "title",
                    "key": "title",
                    "type": "text",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "email",
                {
                    "model": "Member",
                    "name": _("Email"),
                    "field": "contact_work_email",
                    "key": "email",
                    "type": "email",
                    "filterable": False,
                    "visible": True,
                    "mandatory": False,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
        ]
    ),
    # 'parent': OrderedDict([
    #     ('family_name', {
    #         'model': 'Family',
    #         'name': _('Name'),
    #         'field': 'name',
    #         'key': 'name',
    #         'type': 'text',
    #         'filterable': False,
    #         'visible': True,
    #         'mandatory': True,
    #         'value': None,
    #         'simple': True,
    #         'CP': False,
    #         'valueLabel': None
    #     }),
    #     ('sex', {
    #         'model': 'Family',
    #         'name': _('Gender'),
    #         'field': 'gender',
    #         'key': 'gender',
    #         'type': 'gender',
    #         'filterable': False,
    #         'visible': True,
    #         'mandatory': True,
    #         'value': None,
    #         'simple': True,
    #         'CP': True,
    #         'valueLabel': None
    #     }),
    #     ('dob', {
    #         'model': 'Family',
    #         'name': _('Dob'),
    #         'field': 'dob',
    #         'key': 'dob',
    #         'type': 'text',
    #         'filterable': False,
    #         'visible': True,
    #         'mandatory': True,
    #         'value': None,
    #         'simple': True,
    #         'CP': True,
    #         'valueLabel': None
    #     })
    # ]),
    "club-member": OrderedDict(
        [
            (
                "location",
                {
                    "model": "Member",
                    "name": _("City"),
                    "field": "current_city",
                    "key": "location",
                    "type": "city",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "member_level",
                {
                    "model": "Club",
                    "name": _("Level"),
                    "field": "level",
                    "key": "level",
                    "type": "text",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
        ]
    ),
    "account": OrderedDict(
        [
            (
                "location",
                {
                    "model": "Account",
                    "name": _("City"),
                    "field": "address_city",
                    "key": "city",
                    "type": "city",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            )
        ]
    ),
    "resident": OrderedDict(
        [
            (
                "street_name",
                {
                    "model": "Member",
                    "name": _("Street Name"),
                    "field": "current_street",
                    "key": "street",
                    "type": "text",
                    "filterable": False,
                    "visible": False,
                    "mandatory": False,
                    "value": None,
                    "simple": True,
                    "CP": False,
                    "valueLabel": None,
                },
            ),
            (
                "building_number",
                {
                    "model": "Member",
                    "name": _("Building Number"),
                    "field": "address_building_number",
                    "key": "building_number",
                    "type": "text",
                    "filterable": False,
                    "visible": False,
                    "mandatory": False,
                    "value": None,
                    "simple": True,
                    "CP": False,
                    "valueLabel": None,
                },
            ),
            (
                "unit",
                {
                    "model": "Member",
                    "name": _("Unit"),
                    "field": "address_unit",
                    "key": "unit",
                    "type": "text",
                    "filterable": False,
                    "visible": False,
                    "mandatory": False,
                    "value": None,
                    "simple": True,
                    "CP": False,
                    "valueLabel": None,
                },
            ),
            (
                "move_in",
                {
                    "model": "Member",
                    "name": _("Move In Date"),
                    "field": "current_city_start",
                    "key": "move",
                    "type": "year",
                    "filterable": True,
                    "visible": True,
                    "mandatory": False,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "profession",
                {
                    "model": "Member",
                    "name": _("Occupation"),
                    "field": "profession",
                    "key": "profession",
                    "type": "text",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": False,
                    "valueLabel": None,
                },
            ),
            (
                "neighbourhood",
                {
                    "model": "Member",
                    "name": _("Neighbourhood"),
                    "field": "current_city",
                    "key": "neighbourhood",
                    "type": "neighbourhood",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
        ]
    ),
    "business": OrderedDict(
        [
            (
                "location",
                {
                    "model": "Account",
                    "name": _("City"),
                    "field": "address_city",
                    "key": "address",
                    "type": "city",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "admin",
                {
                    "model": "Account",
                    "name": _("Account"),
                    "field": "name",
                    "key": "account",
                    "type": "text",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
        ]
    ),
    "visitor": OrderedDict(
        [
            (
                "location",
                {
                    "model": "Member",
                    "name": _("City"),
                    "field": "current_city",
                    "key": "location",
                    "type": "city",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            )
        ]
    ),
    "employee": OrderedDict(
        [
            (
                "department",
                {
                    "model": "Work",
                    "name": _("Department"),
                    "field": "department_name",
                    "key": "department",
                    "type": "department",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "year_start",
                {
                    "model": "Work",
                    "name": _("Entry Date"),
                    "field": "start",
                    "key": "start",
                    "type": "year",
                    "filterable": False,
                    "visible": True,
                    "mandatory": False,
                    "value": None,
                    "simple": True,
                    "CP": False,
                    "valueLabel": None,
                },
            ),
            (
                "title",
                {
                    "model": "Work",
                    "name": _("Title"),
                    "field": "title",
                    "key": "title",
                    "type": "text",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": False,
                    "valueLabel": None,
                },
            ),
            (
                "location",
                {
                    "model": "Work",
                    "name": _("Location"),
                    "field": "location_name",
                    "key": "location",
                    "type": "city",
                    "filterable": True,
                    "visible": True,
                    "mandatory": False,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "email",
                {
                    "model": "Member",
                    "name": _("Email"),
                    "field": "contact_work_email",
                    "key": "email",
                    "type": "email",
                    "filterable": False,
                    "visible": True,
                    "mandatory": False,
                    "value": None,
                    "simple": True,
                    "CP": False,
                    "valueLabel": None,
                },
            ),
            (
                "manager",
                {
                    "model": "Member",
                    "name": _("Manager"),
                    "field": "manager_id",
                    "key": "manager",
                    "type": "member",
                    "filterable": True,
                    "visible": True,
                    "mandatory": False,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "hourly_cost",
                {
                    "model": "Member",
                    "name": _("Hourly Cost"),
                    "field": "hourly_cost",
                    "key": "hourly_cost",
                    "type": "text",
                    "filterable": True,
                    "visible": True,
                    "mandatory": False,
                    "value": None,
                    "simple": True,
                    "CP": False,
                    "valueLabel": None,
                },
            ),
        ]
    ),
    "community-member": OrderedDict(
        [
            (
                "location",
                {
                    "model": "Member",
                    "name": _("City"),
                    "field": "current_city",
                    "key": "location",
                    "type": "city",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "profession",
                {
                    "model": "Member",
                    "name": _("Occupation"),
                    "field": "profession",
                    "key": "profession",
                    "type": "text",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "grew_location",
                {
                    "model": "Member",
                    "name": _("City"),
                    "key": "grewLocation",
                    "field": "home_city",
                    "type": "city",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "year_start",
                {
                    "model": "UserAddress",
                    "name": _("Start Date"),
                    "key": "start",
                    "field": "current_city_start",
                    "type": "date",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
        ]
    ),
    "non-profit-organization": OrderedDict(
        [
            (
                "location",
                {
                    "model": "Account",
                    "name": _("City"),
                    "key": "city",
                    "field": "address_city",
                    "type": "city",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "admin",
                {
                    "model": "Account",
                    "name": _("Account"),
                    "field": "name",
                    "key": "account",
                    "type": "text",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
        ]
    ),
    "parenting": OrderedDict(
        [
            (
                "kid_sex",
                {
                    "model": "Family",
                    "name": _("Child Gender"),
                    "field": "gender",
                    "key": "kidSex",
                    "type": "gender",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "kid_age",
                {
                    "model": "Family",
                    "name": _("Kid DOB"),
                    "field": "dob",
                    "key": "kidAge",
                    "type": "month_year",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "location",
                {
                    "model": "Member",
                    "name": _("City"),
                    "key": "location",
                    "field": "current_city",
                    "type": "city",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
        ]
    ),
    "guest": OrderedDict(
        [
            (
                "kid_sex",
                {
                    "model": "Family",
                    "name": _("Child Gender"),
                    "field": "gender",
                    "key": "kidSex",
                    "type": "gender",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "kid_age",
                {
                    "model": "Family",
                    "name": _("Kid DOB"),
                    "field": "dob",
                    "key": "kidAge",
                    "type": "month_year",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "location",
                {
                    "model": "Member",
                    "name": _("City"),
                    "key": "location",
                    "field": "current_city",
                    "type": "city",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
        ]
    ),
    "immigrant": OrderedDict(
        [
            (
                "home_town",
                {
                    "model": "Member",
                    "name": _("HomeTown"),
                    "key": "home_town",
                    "field": "home_city",
                    "type": "city",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "move_in",
                {
                    "model": "Member",
                    "name": _("Move In Date"),
                    "field": "current_city_start",
                    "key": "move",
                    "type": "year",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "profession",
                {
                    "model": "Member",
                    "name": _("Occupation"),
                    "field": "profession",
                    "key": "profession",
                    "type": "text",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": False,
                    "valueLabel": None,
                },
            ),
            (
                "location",
                {
                    "model": "Member",
                    "name": _("City"),
                    "key": "location",
                    "field": "current_city",
                    "type": "city",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
        ]
    ),
    "trainee": OrderedDict(
        [
            (
                "class_name",
                {
                    "model": "Work",
                    "name": _("Class"),
                    "field": "class_name",
                    "key": "class_name",
                    "type": "text",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "location",
                {
                    "model": "Work",
                    "name": _("Location"),
                    "field": "location_name",
                    "key": "location",
                    "type": "city",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "profession",
                {
                    "model": "Member",
                    "name": _("Occupation"),
                    "field": "profession",
                    "key": "profession",
                    "type": "text",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "company",
                {
                    "model": "Work",
                    "name": _("Company"),
                    "field": "company",
                    "key": "company",
                    "type": "text",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
        ]
    ),
    "sme": OrderedDict(
        [
            (
                "field_of_expertise",
                {
                    "model": "Work",
                    "name": _("Field of expertise"),
                    "field": "field_of_expertise",
                    "key": "field_of_expertise",
                    "type": "text",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "profession",
                {
                    "model": "Member",
                    "name": _("Occupation"),
                    "field": "profession",
                    "key": "profession",
                    "type": "text",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "company",
                {
                    "model": "Work",
                    "name": _("Company"),
                    "field": "company",
                    "key": "company",
                    "type": "text",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "location",
                {
                    "model": "Work",
                    "name": _("Location"),
                    "field": "location_name",
                    "key": "location",
                    "type": "city",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
        ]
    ),
    "official": OrderedDict(
        [
            (
                "company",
                {
                    "model": "Work",
                    "name": _("Company"),
                    "field": "company",
                    "key": "company",
                    "type": "text",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "title",
                {
                    "model": "Work",
                    "name": _("Title"),
                    "field": "title",
                    "key": "title",
                    "type": "text",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
        ]
    ),
    "volunteer": OrderedDict(
        [
            (
                "location",
                {
                    "model": "Member",
                    "name": _("City"),
                    "field": "current_city",
                    "key": "location",
                    "type": "city",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "profession",
                {
                    "model": "Member",
                    "name": _("Occupation"),
                    "field": "profession",
                    "key": "profession",
                    "type": "text",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "responsibility",
                {
                    "model": "Member",
                    "name": _("Responsibility"),
                    "field": "responsibility",
                    "key": "responsibility",
                    "type": "text",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
        ]
    ),
    "school_faculty": OrderedDict(
        [
            (
                "year_start",
                {
                    "model": "Work",
                    "name": _("Entry Date"),
                    "field": "start",
                    "key": "start",
                    "type": "year",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "title",
                {
                    "model": "Work",
                    "name": _("Title"),
                    "field": "title",
                    "key": "title",
                    "type": "text",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
        ]
    ),
    "candidate": OrderedDict(
        [
            (
                "location",
                {
                    "model": "Member",
                    "name": _("City"),
                    "field": "current_city",
                    "key": "location",
                    "type": "city",
                    "filterable": True,
                    "visible": True,
                    "mandatory": False,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "school",
                {
                    "model": "Education",
                    "name": _("High School Name"),
                    "field": "high_school_name",
                    "key": "high_school_name",
                    "type": "text",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "year_end",
                {
                    "model": "Education",
                    "name": _("End Date"),
                    "field": "end",
                    "key": "end",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "type": "year",
                    "value": None,
                    "simple": True,
                    "CP": False,
                    "valueLabel": None,
                },
            ),
        ]
    ),
    "business": OrderedDict(
        [
            (
                "location",
                {
                    "model": "Member",
                    "name": _("City"),
                    "field": "current_city",
                    "key": "location",
                    "type": "city",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "industry",
                {
                    "model": "Work",
                    "name": _("Company"),
                    "field": "industry",
                    "key": "industry",
                    "type": "text",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
        ]
    ),
    "external": OrderedDict(
        [
            (
                "company",
                {
                    "model": "Work",
                    "name": _("Organisation"),
                    "field": "company",
                    "key": "company",
                    "type": "text",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "title",
                {
                    "model": "Work",
                    "name": _("Title"),
                    "field": "title",
                    "key": "title",
                    "type": "text",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
        ]
    ),
    "university_volunteer": OrderedDict(
        [
            (
                "university",
                {
                    "model": "Member",
                    "name": _("University"),
                    "field": "volunteer_network_id",
                    "key": "volunteer_network",
                    "type": "network",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "year_start",
                {
                    "model": "Work",
                    "name": _("Entry Date"),
                    "field": "start",
                    "key": "start",
                    "type": "year",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "department",
                {
                    "model": "Work",
                    "name": _("Department"),
                    "field": "department_name",
                    "key": "department",
                    "type": "department",
                    "filterable": True,
                    "visible": True,
                    "mandatory": False,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "location",
                {
                    "model": "Member",
                    "name": _("City"),
                    "field": "current_city",
                    "key": "location",
                    "type": "city",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
        ]
    ),
    "participant": OrderedDict(
        [
            # ('location', {
            #     'model': 'Member',
            #     'name': _('City'),
            #     'field': 'current_city',
            #     'key': 'location',
            #     'type': 'city',
            #     'filterable': True,
            #     'visible': True,
            #     'mandatory': True,
            #     'value': None,
            #     'simple': True,
            #     'CP': True,
            #     'valueLabel': None
            # }),
            (
                "company",
                {
                    "model": "Work",
                    "name": _("Organisation Name"),
                    "field": "company",
                    "key": "company",
                    "type": "text",
                    "filterable": True,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
            (
                "title",
                {
                    "model": "Work",
                    "name": _("Title"),
                    "field": "title",
                    "key": "title",
                    "type": "text",
                    "filterable": False,
                    "visible": True,
                    "mandatory": True,
                    "value": None,
                    "simple": True,
                    "CP": True,
                    "valueLabel": None,
                },
            ),
        ]
    ),
}


def filterable_roles():
    keys = []
    for i in GROUP_ROLES:
        for k in GROUP_ROLES[i]:
            if GROUP_ROLES[i][k]["filterable"] is True:
                if GROUP_ROLES[i][k]["key"] not in keys:
                    keys.append(GROUP_ROLES[i][k]["key"])
    return keys


class BaseManager(models.Manager):
    def manager_only_method(self):
        return


class ContributorQueryset(QuerySet):

    # def fulltext(self, string):
    #     """Add SQL to do a full-text lookup on the tsvector fields"""
    #     # If the string is empty, then do nothing
    #     if not string:
    #         return self

    #     bits = generate_tsquery(string)

    #     return self.extra(
    #         tables=['"auth_user" AS "atu"', '"contributors_account" AS "account"'],
    #         where=[
    #             'networks_contributor.contributor_id = account.uid',
    #             'atu.id =account.admin_id',
    #             "(UPPER(networks_contributor.member_id) = %s OR \
    #             UPPER(networks_contributor.member_level)= %s OR\
    #             account.name_tsv @@ to_tsquery('simple', %s) OR\
    #             UPPER(account.name) = %s OR\
    #             UPPER(atu.username) LIKE %s OR\
    #             UPPER(atu.first_name) LIKE %s OR\
    #             UPPER(atu.last_name) LIKE %s OR\
    #             UPPER(atu.email) LIKE %s)"
    #         ],
    #         params=[string.upper(), string.upper(), bits, string.upper(),
    #                 '%' + string.upper() + '%', '%' + string.upper() + '%',
    #                 '%' + string.upper() + '%', '%' + string.upper() + '%']
    #     )

    def textsearch(self, string):
        """Add SQL to do a full-text lookup on the tsvector fields"""
        # If the string is empty, then do nothing
        if not string:
            return self

        # bits = generate_tsquery(string)
        return self.extra(
            tables=["networks_network"],
            where=[
                "networks_network.uid = networks_contributor.network_id",
                "((UPPER(networks_contributor.member_id) = %s OR \
                UPPER(networks_contributor.member_level) = %s OR\
                UPPER(networks_network.name) LIKE %s OR\
                UPPER(networks_network.about) LIKE %s OR\
                UPPER(networks_network.mission_statement) LIKE %s ))",
            ],
            params=[
                string.upper(),
                "%" + string.upper() + "%",
                "%" + string.upper() + "%",
                "%" + string.upper() + "%",
                "%" + string.upper() + "%",
            ],
        )


class Contributor(models.Model):

    objects = BaseManager.from_queryset(ContributorQueryset)()

    class States(CustomEnum):
        Pending = 0
        Active = 1
        Denied = 2

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    network = models.ForeignKey(
        "networks.Network",
        related_name="contributor_network",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )
    contributor = models.ForeignKey(
        "Account",
        related_name="contributor",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )
    state = models.IntegerField(default=0, choices=States.as_user_friendly())
    joined = models.DateTimeField(default=datetime.utcnow)
    expires = models.DateTimeField(null=True, blank=True)
    referred_by_content_type = models.ForeignKey(
        ContentType, blank=True, null=True, on_delete=models.CASCADE
    )
    referred_by_id = models.CharField(max_length=32, null=True, blank=True)
    referred_object = GenericForeignKey("referred_by_content_type", "referred_by_id")
    referred_by_member = models.CharField(max_length=32, null=True, blank=True)
    member_level = models.CharField(max_length=32, null=True, blank=True)
    member_id = models.CharField(max_length=32, null=True, blank=True)
    membership_details = models.TextField(null=True, blank=True)
    member_info = models.TextField(null=True, blank=True)
    denied_reason = models.TextField(null=True, blank=True)
    weekly_email = models.BooleanField(default=True)
    industry = models.CharField(max_length=250, null=True, blank=True)

    def __str__(self):
        return self.industry

    # def activate(self):
    #     self.state = self.States.Active
    #     self.joined = datetime.utcnow()
    #     self.save()

    # def deactivate(self):
    #     self.state = self.States.Denied
    #     self.save()

    # @property
    # # @cached
    # def simplified(self):
    #     # from offers.models import Offer
    #     # from events.models import Event
    #     """Creates a simplified version of the Account we can
    #     easily push to the search index, etc.
    #     """
    #     simple = {
    #         'uid': self.uid,
    #         'state': self.state,
    #         'joined': self.joined,
    #         'expires': self.expires,
    #         'SubscriptionTemplate': self.member_level,
    #         'membershipId': self.member_id,
    #         'weeklyEmail': self.weekly_email
    #     }

    #     account_info = self.contributor.summarized
    #     account_info['images'] = [image.simplified for image in self.contributor.images.all()]
    #     # account_info['publicEventCount'] = self.contributor.active_event_count
    #     # account_info['publicDealCount'] = self.contributor.active_offer_count
    #     simple['contributor'] = account_info

    #     return simple

    # @property
    # def summarized(self):
    #     summarized = self.simplified
    #     summarized['memberInfo'] = self.member_info
    #     # summarized['deniedReason'] = self.denied_reason
    #     network_contact_messages = InAppNotifications.objects.filter(account=self.contributor,
    #                                                                 inappnotification_type__slug="network-contact",
    #                                                                 network=self.network)
    #     summarized['messageCount'] = network_contact_messages.count()
    #     summarized['lastMessageDate'] = network_contact_messages.order_by('-created')[0].created \
    #         if network_contact_messages else None
    #     return summarized

    # def simplified_for_contributor(self, user):
    #     annotated = {'uid': self.uid}
    #     return annotated

    # @property
    # # @cached
    # def simplified_for_network(self):
    #     """Creates a simplified version of the Member we can
    #     easily push to the search index, etc.
    #     """
    #     simple = {
    #         'uid': self.uid,
    #         'expires': self.expires,
    #         'membershipId': self.member_id,
    #         'SubscriptionTemplate': self.member_level,
    #         'joined': self.joined,
    #         'state': self.state
    #     }
    #     return simple

    # def get_cache_associated_values(self):
    #     return [self.state, self.joined]

    def create_inappnotifications(
        self, inappnotification_type, account=None, send_notification_flag=False
    ):
        msg = InAppNotifications(
            inappnotification_type=inappnotification_type,
            content=self,
            account=account,
            network=self.network,
        )
        msg.save()

    # def save(self, *args, **kwargs):
    #     for field in [i.name for i in self._meta.get_fields() if (isinstance(i, models.DateTimeField) and
    #                   getattr(self, i.name))]:
    #         try:
    #             value = getattr(self, field).astimezone(pytz.utc)
    #         except:
    #             value = getattr(self, field)
    #         setattr(self, field, value)
    #     super(Contributor, self).save(*args, **kwargs)
    #     self.delete_from_cache()

    # def delete(self, *args, **kwargs):
    #     InAppNotifications.objects.filter(content_type=ContentType.objects.get_for_model(self),
    #                                       content_uid=self.pk).delete()
    #     super(Contributor, self).delete(*args, **kwargs)


class Department(models.Model):

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100)
    abbreviation = models.CharField(max_length=10)
    network_type = ArrayField(models.CharField(max_length=20), null=True, blank=True)

    def __str__(self):
        return self.name

    @property
    def serialized_data(self):
        from network_settings.serializers import DepartmentSerializer

        return DepartmentSerializer(instance=self).data

    # @property
    # # @cached
    # def simplified(self):
    #     simple = {
    #         'uid': self.uid,
    #         'name': self.name,
    #         'abbreviation': self.abbreviation}
    #     return simple

    # @property
    # def summarized(self):
    #     return self.simplified


# class NetworkDepartment(models.Model):

#     network = models.ForeignKey('networks.Network', related_name='networks_department')
#     department = models.ForeignKey(Department, related_name='department')

#     class Meta:
#         db_table = 'networks_network_department'

# def __str__(self):
#     return "%s for %s" % (self.department.name, self.network.formatted_name)

# @property
# # @cached
# def simplified(self):
#     simple = {
#         'network': self.network.formatted_name,
#         'department': self.department.simplified}
#     return simple

# @property
# def summarized(self):
#     return self.simplified


# class PostCategory(models.Model, CacheableMixin):

#     network = models.ForeignKey('networks.Circle', related_name='network')
#     category = models.ForeignKey('posts.Category', related_name='posts_category')

#     class Meta:
#         db_table = 'networks_network_post_category'
#         verbose_name_plural = 'Post Categories'

#     def __str__(self):
#         return "%s for %s" % (self.category.name, self.network.formatted_name)

#     @property
#     # @cached
#     def simplified(self):
#         simple = {
#             'network': self.network.formatted_name,
#             'category': self.category.simplified}
#         return simple

#     @property
#     def summarized(self):
#         return self.simplified


class Role(models.Model, CacheableMixin):
    class RoleTypes(CustomEnum):
        MEMBER = 0
        CONTRIBUTOR = 1
        ADMIN = 2

    class ValidationMethods(CustomEnum):
        NONE = 0
        EMAIL = 1
        EMAIL_DOMAIN = 2
        PHONE = 3
        CONFIRM = 4

    class RestrictionTypes(CustomEnum):
        NONE = 0
        ROLE = 1
        FULL = 2

    name = models.CharField(max_length=50)
    slug = models.SlugField(max_length=50)
    type = models.IntegerField(default=0, choices=RoleTypes.as_user_friendly())
    validation_method = models.IntegerField(
        default=0, choices=ValidationMethods.as_user_friendly()
    )
    role_restriction = models.IntegerField(
        default=0, choices=RestrictionTypes.as_user_friendly()
    )
    network_type = models.IntegerField(
        default=0,
        choices=[
            (settings.CONFIGURATIONS[i]["value"], i.title())
            for i in settings.CONFIGURATIONS.keys()
        ],
    )
    network_id = models.CharField(max_length=32, blank=True, null=True)
    primary_role = models.CharField(max_length=100, blank=True, null=True)
    default_content_privacy = models.CharField(max_length=100, blank=True, null=True)

    default_role = models.BooleanField(default=False)

    def __str__(self):
        return "%s - %s" % (self.slug, self.RoleTypes.to_slug(self.type))

    class Meta:
        ordering = ("name", "type")

    # @property
    # def simplified(self):
    #     return {
    #         'name': self.name,
    #         'slug': self.slug,
    #         'primaryRole': self.primary_role,
    #         'defaultContentPrivacy': self.default_content_privacy
    #     }

    # @property
    # def summarized(self):
    #     simplified = self.simplified
    #     return simplified

    def summarized_for_user(self, user=None, member=None, lang=None):
        if lang:
            translate_locale.activate(lang)
        result = copy.deepcopy(GROUP_ROLES.get(self.slug, {}))
        response = []
        modified_date = {}
        composite_field_key = None
        composite_fields = []
        composite_values = []
        composite_value_labels = []
        formated_role = self.name
        primary_role = self.primary_role

        if self.primary_role in result.keys():
            primary_role = None
        for item in result:
            if not result[item]["simple"]:
                val = result[item].copy()
                val.pop("simple")
                if "name" in val:
                    val["name"] = translation.gettext(val["name"])
                response.append(val)
                composite_fields = result[item]["related_fields"].split(", ")
                composite_field_key = result[item]["key"]
                continue
        for item in result:
            if not result[item]["simple"]:
                continue
            if user and member:
                if result[item]["model"] == "Member":
                    content = [member]
                else:
                    content_type = ContentType.objects.get(
                        model=result[item]["model"].lower()
                    )
                    if result[item]["model"] in ["Work", "Education"]:
                        content = content_type.get_all_objects_for_this_type(
                            user=user, current=True, network=member.network
                        )
                    elif result[item]["model"] == "Account":
                        content = content_type.get_all_objects_for_this_type(
                            admin=user, network=member.network
                        )
                    else:
                        content = content_type.get_all_objects_for_this_type(
                            user=user, network=member.network
                        )
                if content:
                    content = content[0]
                    if "_id" in result[item]["field"]:
                        f_name = result[item]["field"].replace("_id", "_name")
                        val = getattr(content, f_name)
                    else:
                        val = getattr(content, result[item]["field"])

                    if callable(val):
                        val = val()
                    if (
                        result[item]["field"] in ["start", "end", "move"]
                        and result[item]["type"] == "year"
                    ):
                        if isinstance(val, datetime):
                            formated_date = get_date_in_months(val)
                            val = val.year
                            modified_date[str(val)] = formated_date

                    elif result[item]["type"] == "date":
                        if isinstance(val, datetime):
                            formated_date = get_date_in_months(val)
                            val = val.date()
                            modified_date[str(val)] = formated_date
                    elif result[item]["type"] == "month_year":
                        if isinstance(val, datetime):
                            formated_date = get_date_in_months(val)
                            val_month = val.month
                            if val_month == 1:
                                val_month = _("January")
                            elif val_month == 2:
                                val_month = _("February")
                            elif val_month == 3:
                                val_month = _("March")
                            elif val_month == 4:
                                val_month = _("April")
                            elif val_month == 5:
                                val_month = _("May")
                            elif val_month == 6:
                                val_month = _("June")
                            elif val_month == 7:
                                val_month = _("July")
                            elif val_month == 8:
                                val_month = _("August")
                            elif val_month == 9:
                                val_month = _("September")
                            elif val_month == 10:
                                val_month = _("October")
                            elif val_month == 11:
                                val_month = _("November")
                            elif val_month == 12:
                                val_month = _("December")
                            val = "%s-%s" % (val_month, val.year)
                            modified_date[str(val)] = formated_date

                    result[item]["valueLabel"] = val
                    if result[item]["field"] in FIELD_NAME_MAP:
                        field_name = (
                            FIELD_NAME_MAP[result[item]["field"]]["related_field"]
                            + "_id"
                        )
                    else:
                        field_name = result[item]["field"]
                    if (
                        result[item]["field"] in ["start", "end"]
                        and result[item]["type"] == "year"
                    ):
                        attr = getattr(content, field_name)
                        result[item]["value"] = (
                            attr.year if isinstance(attr, datetime) else attr
                        )
                    elif result[item]["type"] == "date":
                        attr = getattr(content, field_name)
                        result[item]["value"] = (
                            attr.date() if isinstance(attr, datetime) else attr
                        )
                    elif result[item]["field"] == "contact_work_email":
                        result[item]["value"] = val
                    elif result[item]["field"] == "gender":
                        result[item]["valueLabel"] = result[item]["value"] = (
                            _("Male") if val.upper() == "M" else _("Female")
                        )
                    else:
                        result[item]["value"] = getattr(content, field_name)

                    if item == self.primary_role:
                        primary_role = result[item]["valueLabel"]

                    if result[item]["key"] in composite_fields:
                        composite_value_labels.insert(
                            composite_fields.index(result[item]["key"]),
                            result[item]["valueLabel"],
                        )
                        composite_values.insert(
                            composite_fields.index(result[item]["key"]),
                            result[item]["value"],
                        )

            val = result[item].copy()
            if result[item]["valueLabel"] and result[item]["visible"]:
                try:
                    formatted_val = str(result[item]["valueLabel"])
                except:
                    formatted_val = result[item]["valueLabel"]
                if (
                    self.slug in ["parenting", "resident", "employee"]
                    and formatted_val in modified_date
                ):
                    formatted_val = modified_date[formatted_val]
                formated_role += "-" + str(formatted_val)
            val.pop("field")
            val.pop("model")
            val.pop("simple")
            if "name" in val:
                val["name"] = translation.gettext(val["name"])
            response.append(val)
            if primary_role == self.slug:
                primary_role = self.name
        if composite_field_key:
            item = next(item for item in response if item["key"] == composite_field_key)
            item["valueLabel"] = ", ".join(map(str, composite_value_labels))
            item["value"] = "-".join(map(str, composite_values))
        return {
            "fields": response,
            "formattedRole": formated_role,
            "primaryRole": primary_role,
            "defaultContentPrivacy": self.default_content_privacy,
            "role": {
                "name": self.name,
                "slug": self.slug,
                "primaryRole": self.primary_role,
            },
        }


class MemberRole(models.Model):

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    role = models.ForeignKey(Role, related_name="member_role", on_delete=models.CASCADE)
    content_type = models.ForeignKey(
        ContentType, blank=True, null=True, on_delete=models.CASCADE
    )
    content_uid = models.CharField(
        db_index=True, editable=False, null=True, blank=True, max_length=40
    )
    content = GenericForeignKey("content_type", "content_uid")

    def __str__(self):
        return self.role.name

    # @property
    # def simplified(self):
    #     from networks.models import Member
    #     annotated = {
    #         'role': self.role.summarized
    #     }
    #     if Member.objects.filter(member_role=self).exists():
    #         role_details = Member.objects.filter(member_role=self)[0].role_details
    #         if role_details:
    #             role_details = json.loads(role_details)
    #             if 'role' in role_details and Role.objects.filter(slug=role_details['role']).exists():
    #                 role_details['role'] = Role.objects.filter(slug=role_details['role']).first().name
    #         annotated['info'] = role_details
    #     else:
    #         annotated['info'] = None
    #     return annotated

    @property
    def member(self):
        from networks.models import Member

        return Member.objects.filter(member_role=self).first()

    # @property
    # def summarized(self):
    #     return self.simplified


class Service(models.Model):
    class Types(CustomEnum):
        Normal = 0
        Admin = 1

    name = models.CharField(max_length=50)
    slug = models.SlugField(max_length=50)
    posts = models.BooleanField(default=True)

    anyone = models.BooleanField(default=False)
    my_self = models.BooleanField(default=False)
    public = models.BooleanField(default=False)
    network = models.BooleanField(default=False)
    contributor = models.BooleanField(default=False)
    exclusive = models.BooleanField(default=False)
    paid = models.BooleanField(default=False)
    contributor_type = ArrayField(models.IntegerField(), null=True, blank=True)
    network_type = ArrayField(models.IntegerField(), null=True, blank=True)
    exclusive_id = models.CharField(max_length=32, null=True, blank=True)
    exclusive_type = models.CharField(max_length=50, null=True, blank=True)
    developer_uid = models.CharField(max_length=32, null=True, blank=True)
    paid_fee = models.DecimalField(
        max_digits=10, decimal_places=2, default=0, null=True, blank=True
    )
    paid_commission = models.DecimalField(
        max_digits=10, decimal_places=2, default=0, null=True, blank=True
    )
    type = models.IntegerField(default=0, choices=Types.as_user_friendly())

    def __str__(self):
        return self.slug

    class Meta:
        ordering = ("slug",)

    # @property
    # def simplified(self):
    #     return {
    #         'name': self.name,
    #         'slug': self.slug,
    #     }

    # @property
    # def summarized(self):
    #     return self.simplified


class NetworkRole(models.Model):

    network = models.ForeignKey("networks.Network", on_delete=models.CASCADE)
    role = models.ForeignKey(Role, on_delete=models.CASCADE)
    service = models.ManyToManyField("Service", blank=True)


class TargetModelBase(models.Model):
    class States(CustomEnum):
        Draft = 0
        Active = 1
        Denied = 2

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100, null=True, blank=True)
    user = models.ForeignKey(User, null=True, blank=True, on_delete=models.CASCADE)
    state = models.IntegerField(default=0, choices=States.as_user_friendly())
    verified = models.BooleanField(default=False)
    website = models.URLField(max_length=255, blank=True, null=True)
    country = models.ForeignKey("geo.Country", on_delete=models.CASCADE)
    image = models.ForeignKey(
        "uploads.Upload", null=True, blank=True, on_delete=models.CASCADE
    )

    def __str__(self):
        return "%s - %s" % (self.name, self.website)

    class Meta:
        abstract = True


class School(TargetModelBase):

    pass


class Domain(TargetModelBase):

    pass


class Company(TargetModelBase):
    class Meta:
        verbose_name_plural = "Companies"


class University(TargetModelBase):
    class Meta:
        verbose_name_plural = "Universities"


class Club(TargetModelBase):

    pass


class GeoObject(gismodels.Model):
    point = gismodels.PointField(null=True, blank=True)
    objects = models.Manager()

    class Meta:
        abstract = True


class LocationQueryset(QuerySet):
    def fulltext(self, string):
        if not string:
            return self

        return self.annotate(search=SearchVector("name", "description")).filter(
            Q(search=SearchQuery(string))
            | Q(name__icontains=string)
            | Q(description__icontains=string)
        )


#         """Add SQL to do a full-text lookup on the tsvector fields"""
#         # If the string is empty, then do nothing
#         if not string:
#             return self

#         bits = generate_tsquery(string)

#         rbits = generate_tsquery(string)
#         string = '%' + string + '%'
#         return self.extra(
#             tables=['networks_location'],
#             where=[
#                 "(networks_location.name_tsv @@ to_tsquery('simple', %s) OR\
#                   networks_location.description_tsv @@ to_tsquery('simple', %s) OR\
#                   networks_location.description ilike %s OR\
#                   networks_location.name ilike %s)"
#             ],
#             params=[bits, bits, string, string]
#         )


class Location(GeoObject, CacheableMixin):

    objects = BaseManager.from_queryset(LocationQueryset)()

    class Sources(CustomEnum):
        FOURSQUARE = 0
        MANUAL = 1
        BUCEP = 2

    class OwnershipStatus(CustomEnum):
        UNCLAIMED = 0
        PENDING = 1
        CLAIMED = 2

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created = models.DateTimeField(auto_now_add=True)
    venue_id = models.CharField(max_length=100, null=True, blank=True)
    bucep_id = models.CharField(max_length=100, null=True, blank=True)
    source = models.IntegerField(default=0, choices=Sources.as_user_friendly())
    # old_category = models.CharField(max_length=50, null=True)
    category = models.ForeignKey(
        "LocationCategory", null=True, blank=True, on_delete=models.CASCADE
    )
    name = models.CharField(max_length=200)
    address = models.ForeignKey(
        "geo.Address", null=True, blank=True, on_delete=models.CASCADE
    )
    image = models.ForeignKey(
        "uploads.Upload", null=True, blank=True, on_delete=models.CASCADE
    )
    rating = models.DecimalField(max_digits=10, decimal_places=1, null=True)
    website = models.URLField(max_length=255, blank=True, null=True)
    phone = models.CharField(max_length=20, blank=True, null=True)
    image_urls = ArrayField(models.CharField(max_length=500), null=True, blank=True)
    is_promoted = models.BooleanField(default=False)
    owner = models.BooleanField(default=False)
    ownership_status = models.IntegerField(
        default=0, choices=OwnershipStatus.as_user_friendly()
    )
    menu_link = models.URLField(max_length=500, null=True, blank=True)
    owner_member = models.ForeignKey(
            "networks.Member", null=True, blank=True, on_delete=models.CASCADE, related_name="owned_locations"
    )


    def __str__(self):
        return self.name

    @property
    @cached
    def serialized_data(self):
        return {
            "point": {
                "latitude": self.point.y if self.point else None,
                "longitude": self.point.x if self.point else None,
            },
            "reviews": [],
            "distance": None,
            "category": self.category.name if self.category else None,
            "image": self.image.serialized_data if self.image else None,
            "checkin_count": Checkin.summary_count_for_user(
                location=self, network=None, user=None
            ),
            "uid": str(self.uid),
            "created": str(self.created),
            "venue_id": self.venue_id,
            "bucep_id": self.bucep_id,
            "source": self.source,
            "name": self.name,
            "rating": str(self.rating),
            "website": self.website,
            "phone": self.phone,
            "average_rating": str(self.average_rating),
            "user_ratings_count": str(self.user_ratings_count),
            "address": {
                "uid": str(self.address_id),
                "building_number": self.address.building_number,
                "city_uid": str(self.address.city_id),
                "state": self.address.city.state.name if self.address.city else None,
                "city": self.address.city.name,
                "point": None,
                "source_uid": self.address.source_uid,
                "unit": self.address.unit,
                "street1": self.address.street1,
                "street2": self.address.street2,
                "postcode": self.address.postcode,
                "contact_number": self.address.contact_number,
                "email": self.address.email,
                "source": self.address.source_id,
            }
            if self.address
            else None,
        }

    # @models.permalink
    # def get_api_uri(self):
    #     return ('location-detail', (), {'location_uid': self.uid})

    @property
    def average_rating(self):
        avg_rating = list(
            Checkin.objects.filter(location=self).aggregate(Avg("rating")).values()
        )[0]
        return round(avg_rating, 2) if avg_rating else 0

    # def last_review(self, user=None):
    #     from network_settings.serializers import CheckinSerializer
    #     if user:
    #         network_uids = user.network_member.all().values_list('network_id', flat=True)
    #         last_checkin = Checkin.objects.filter(
    #             location=self, network_id__in=network_uids).order_by('-created').first()
    #     else:
    #         last_checkin = Checkin.objects.filter(location=self).order_by('-created').first()
    #     return CheckinSerializer(instance=last_checkin).data if last_checkin else None

    @property
    def user_ratings_count(self):
        from posts.models import PostAttachment

        count = PostAttachment.objects.filter(
            type=PostAttachment.AttachmentTypes.LOCATION.value, location=self
        ).count()
        count += Checkin.objects.filter(location=self).count()
        return count

    # @property
    # def summarized(self):
    #     return {
    #         'uid': self.uid,
    #         'venueId': self.venue_id,
    #         'source': self.source,
    #         'category': {'name': self.category.name,
    #                      'categoryId': self.category.category_id} if self.category else None,
    #         'name': self.name,
    #         'address': self.address.summarized if self.address else None,
    #         'image': self.image.simplified if self.image else None,
    #         'latitude': self.point.y if self.point else None,
    #         'longitude': self.point.x if self.point else None,
    #         'averageRating': self.average_rating,
    #         'lastReview': self.last_review(),
    #         'website': self.website,
    #         'phone': self.phone,
    #         'userRatingsCount': self.user_ratings_count,
    #         'checkinCount': Checkin.summary_count_for_user(location=self)
    #     }

    # def summarized_for_user(self, user):
    #     annotated = self.summarized
    #     network_uids = user.network_member.all().values_list('network_id', flat=True)
    #     annotated['lastReview'] = self.last_review(user)
    #     annotated['checkinCount'] = Checkin.summary_count_for_user(location=self, network=network_uids, user=user)
    #     annotated['reviews'] = [checkin.summarized for checkin in
    #                             Checkin.objects.filter(location=self).order_by('-created')]
    #     return annotated

    # def summarized_for_detail(self, user):
    #     from posts.models import PostAttachment
    #     annotated = self.summarized_for_user(user)
    #     network_uids = user.network_member.all().values_list('network_id', flat=True)
    #     annotated['reviews'] = [checkin.summarized for checkin in
    #                             Checkin.objects.filter(
    # location=self, network_id__in=network_uids).order_by('-created')]
    #     annotated['posts'] = [{'title': i.post.title, 'uid': i.post.uid} for i in
    #                           PostAttachment.objects.filter(
    # type=PostAttachment.AttachmentTypes.LOCATION,
    #                                                   location_id=self.uid) if i.post.network_id in network_uids]
    #     return annotated

    # def summarized_for_network(self, network, user=None, point=None):
    #     annotated = self.summarized
    #     annotated['state'] = self.address.city.state.name if (self.address and self.address.city) else None
    #     annotated['country'] = self.address.city.country.name if (self.address and self.address.city) else None
    #     annotated['lastReview'] = self.last_review(user)
    #     if point and self.point:
    #         from geo.geo_utils import find_distance_between_points
    #         annotated['distance'] = find_distance_between_points(self.point.y, self.point.x, point.y, point.x)
    #     else:
    #         annotated['distance'] = network.get_distance_of_network(self.point)
    #     annotated['reviews'] = [checkin.summarized for checkin in
    #                             Checkin.objects.filter(location=self, network=network).order_by('-created')]
    #     annotated['checkinCount'] = Checkin.summary_count_for_user(location=self, network=network, user=user)
    #     return annotated

    def create_inappnotifications(self, inappnotification_type, user=None):
        msg = InAppNotifications(
            inappnotification_type=inappnotification_type, content=self, user=user
        )
        msg.save()

        return msg

    # def delete(self, *args, **kwargs):
    #     InAppNotifications.objects.filter(content_type=ContentType.objects.get_for_model(self),
    #                                       content_uid=self.pk).delete()
    #     super(Location, self).delete(*args, **kwargs)


class Checkin(models.Model):
    class States(CustomEnum):
        Draft = 0
        Active = 1
        Denied = 2

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created = models.DateTimeField(auto_now_add=True)
    user = models.ForeignKey(User, null=True, blank=True, on_delete=models.CASCADE)
    location = models.ForeignKey(Location, on_delete=models.CASCADE)
    rating = models.IntegerField(default=0, blank=True, null=True)
    body = models.CharField(max_length=250, null=True, blank=True)
    checkin_date = models.DateTimeField(null=True, blank=True)
    checkout_date = models.DateTimeField(null=True, blank=True)
    network = models.ForeignKey(
        "networks.Network", null=True, blank=True, on_delete=models.CASCADE
    )

    def __str__(self):
        return "%s - %s" % (self.location.name, self.checkin_date)

    # @property
    # def summarized(self):
    #     from networks.models import Member
    #     author_info = self.user.profile.summarized_with_image_list_view
    #     if self.network:
    #         member = Member.objects.filter(user=self.user, network=self.network).values(
    #             'uid', 'primary_role', 'formatted_role')
    #         if member:
    #             author_info['formattedRole'] = member[0]['formatted_role']
    #             author_info['memberId'] = member[0]['uid']
    #             author_info['primaryRole'] = member[0]['primary_role']

    #     return {
    #         'uid': self.uid,
    #         'location': {'name': self.location.name, 'uid': self.location.uid, 'venueId': self.location.venue_id},
    #         'user': author_info,
    #         'rating': self.rating,
    #         'body': self.body,
    #         'checkInDate': self.checkin_date,
    #         'checkOutDate': self.checkout_date
    #     }

    # def summarized_for_user(self, user):
    #     from networks.models import Member
    #     annotated = self.summarized
    #     if self.network and Member.objects.filter(user=user, network=self.network).exists():
    #         annotated['memberId'] = Member.objects.filter(user=user, network=self.network).first().uid
    #     return annotated

    # @property
    # def create_rewards(self):
    #     from payments.models import Reward, RewardTrigger
    #     reward_trigger = RewardTrigger.objects.filter(trigger='check-in').first()
    #     if reward_trigger:
    #         Reward.assign_to_user(user=self.user, reward_trigger=reward_trigger,
    #                               context=reward_trigger.context, condition_table=self)

    def create_inappnotifications(
        self, inappnotification_type, user=None, send_notification_flag=False
    ):
        msg = InAppNotifications(
            inappnotification_type=inappnotification_type,
            content=self,
            user=user,
            network=self.network,
        )
        msg.save()

    # def save(self, *args, **kwargs):
    #     self.create_rewards
    #     super(Checkin, self).save(*args, **kwargs)

    # def delete(self, *args, **kwargs):
    #     InAppNotifications.objects.filter(content_type=ContentType.objects.get_for_model(self),
    #                                       content_uid=self.pk).delete()
    #     super(Checkin, self).delete(*args, **kwargs)

    @classmethod
    def summary_count_for_user(cls, location, user=None, network=None):
        checkins = cls.objects.filter(location=location).order_by("-created")
        if network:
            if isinstance(network, QuerySet) or isinstance(network, list):
                checkins = checkins.filter(network_id__in=network)
            else:
                checkins = checkins.filter(network=network)
        resp = checkins.count()

        if not checkins.count():
            return resp

        if user:
            if checkins.filter(user=user).exists():
                if checkins.count() == 1:
                    return _("You have checked in here")
                elif checkins.count() == 2:
                    if checkins.exclude(user=user):
                        return _("You and %(user)s checked in here") % {
                            "user": checkins.exclude(user=user)
                            .first()
                            .user.profile.get_full_name
                        }
                    else:
                        return _("You have checked in here")
                elif checkins.count() > 2:
                    if checkins.exclude(user=user):
                        return _(
                            "You, %(user)s and %(count)s others checked in here"
                        ) % {
                            "user": checkins.first().user.profile.get_full_name,
                            "count": checkins.count() - 2,
                        }
                    else:
                        return _("You have checked in here")
            else:
                if checkins.count() == 1:
                    username = (
                        checkins.first().user.profile.get_full_name
                        if user and user.profile
                        else "Unknown"
                    )
                    return _("%(user)s checked in here") % {"user": username}
                else:
                    username = (
                        checkins.first().user.profile.get_full_name
                        if user and user.profile
                        else "Unknown"
                    )
                    return _("%(user)s and %(count)s others checked in here") % {
                        "user": username,
                        "count": checkins.count() - 1,
                    }
        else:
            user = checkins.first().user
            if checkins.count() == 1:
                username = (
                    checkins.first().user.profile.get_full_name
                    if user and user.profile
                    else "Unknown"
                )
                return _("%(user)s checked in here") % {"user": username}
            else:
                username = (
                    checkins.first().user.profile.get_full_name
                    if user and user.profile
                    else "Unknown"
                )
                return _("%(user)s and %(count)s others checked in here") % {
                    "user": username,
                    "count": checkins.count() - 1,
                }
        return resp


class SavedLocation(models.Model):
    """
    Saved Locations
    """

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User, related_name="saved_location", on_delete=models.CASCADE
    )
    location = models.ForeignKey(Location, on_delete=models.CASCADE)
    network = models.ForeignKey(
        "networks.Network", null=True, blank=True, on_delete=models.CASCADE
    )
    created = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.location.name

    class Meta:
        verbose_name_plural = "SavedLocations"
        ordering = ("created",)

    # def serialize_user(self, user):
    #     """Utility method to serialized broken users"""
    #     from django.core.urlresolvers import reverse
    #     return {
    #         'username': user.username,
    #         'name': user.profile.get_full_name,
    #         'resourceUri': reverse('users-detail', args=(), kwargs={'username': user.username})
    #     }

    # @property
    # def simplified(self):
    #     return {
    #         'uid': self.uid,
    #         'user': self.serialize_user(self.user),
    #         'created': self.created,
    #         'location': self.location.summarized,

    #     }

    # @property
    # def summarized(self):
    #     return {
    #         'uid': self.uid,
    #         'user': self.serialize_user(self.user),
    #         'created': self.created,
    #     }

    # def simplified_for_user(self, user):
    #     annotated = self.summarized
    #     annotated['location'] = self.location.summarized_for_user(user)
    #     return annotated

    def create_inappnotifications(self, user=None, inappnotification_type=None):
        msg = InAppNotifications(
            inappnotification_type=inappnotification_type,
            content=self,
            user=user,
            network=self.network,
        )
        msg.save()

    # def delete(self, *args, **kwargs):
    #     InAppNotifications.objects.filter(content_type=ContentType.objects.get_for_model(self),
    #                                       content_uid=self.pk).delete()
    #     super(SavedLocation, self).delete(*args, **kwargs)


class LocationCategory(models.Model):

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created = models.DateTimeField(auto_now_add=True)
    category_id = models.CharField(max_length=32, null=True)
    name = models.CharField(max_length=100)

    def __str__(self):
        return self.name

    # @property
    # def summarized(self):
    #     return {
    #         'uid': self.uid,
    #         'name': self.name,
    #         'categoryId': self.category_id,
    #     }

    # def summarized_for_user(self, user):
    #     return self.summarized

    class Meta:
        verbose_name_plural = "Location Categories"
        ordering = ("created",)


class SubscriptionTemplate(models.Model):
    class RenewalFreequencies(CustomEnum):
        NULL = 0
        MONTHLY = 2
        YEARLY = 6
        LIFETIME = 12

    class FeeTypes(CustomEnum):
        PER_SEAT = 0
        FIXED = 1

    class SubscriptionTypes(CustomEnum):
        INDIVIDUAL = 0
        EXTERNAL = 1
        BUSINESS = 2

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=200)
    fee = models.CharField(max_length=100, null=True, blank=True)
    cp_enabled = models.BooleanField(default=False)
    filter_enabled = models.BooleanField(default=False)
    renewal_freequency = models.IntegerField(
        default=0, choices=RenewalFreequencies.as_user_friendly()
    )
    role = models.ForeignKey("Role", on_delete=models.CASCADE)
    trial_period = models.IntegerField(default=0)
    hierarchy = models.IntegerField(default=0)
    fee_type = models.IntegerField(default=0, choices=FeeTypes.as_user_friendly())
    support = models.BooleanField(default=False)
    support_fee = models.FloatField(default=20)
    network_type = models.IntegerField(
        default=0,
        choices=[
            (settings.CONFIGURATIONS[i]["value"], i.title())
            for i in settings.CONFIGURATIONS.keys()
        ],
        verbose_name="Network Types",
    )
    network_sub_type = models.DecimalField(
        max_digits=10, decimal_places=1, null=True, verbose_name="Network Sub Types"
    )
    subscription_type = models.IntegerField(
        default=0, choices=SubscriptionTypes.as_user_friendly()
    )
    network = models.ForeignKey(
        "networks.Network",
        null=True,
        blank=True,
        verbose_name="Network",
        on_delete=models.CASCADE,
    )
    external_purchase_link = models.URLField(max_length=255, blank=True, null=True)
    stripe_price_id = models.CharField(max_length=240, null=True, blank=True)

    points_ladder = models.BooleanField(default=False)
    reports = models.BooleanField(default=False)
    customer_management = models.BooleanField(default=False)
    admin_panel = models.BooleanField(default=False)
    enabled_services = models.ManyToManyField(
        "network_settings.Service",
        blank=True,
        related_name="subscription_template_service",
    )
    number_of_todos = models.IntegerField(default=0)
    data_history_days = models.IntegerField(default=0)
    file_size = models.CharField(max_length=100, null=True, blank=True)
    number_of_projects = models.IntegerField(default=0)
    number_of_products = models.IntegerField(default=0)
    number_of_admins = models.IntegerField(default=0)
    number_of_custom_flows = models.IntegerField(default=0)
    number_of_customers = models.IntegerField(default=0)
    number_of_lucy = models.IntegerField(default=0)
    is_add_on = models.BooleanField(default=False)

    def __str__(self):
        return self.name

    @property
    def plan_quotas(self):
        return {
            "number_of_customers": self.number_of_customers,
            "number_of_custom_flows": self.number_of_custom_flows,
            "number_of_admins": self.number_of_admins,
            "number_of_products": self.number_of_products,
            "number_of_projects": self.number_of_projects,
            "file_size": self.file_size if self.file_size else 0,
            "data_history_days": self.data_history_days,
            "number_of_todos": self.number_of_todos,
            "number_of_lucy": self.number_of_lucy,
        }

    @property
    def get_network_sub_type(self):
        network_sub_type = None
        if self.network_sub_type:
            network_type = settings.CONFIGURATIONS[
                [
                    i
                    for i in settings.CONFIGURATIONS
                    if settings.CONFIGURATIONS[i]["value"] == self.network_type
                ][0]
            ]
            if network_type.get("sub_type"):
                network_sub_type = [
                    i
                    for i in network_type["sub_type"]
                    if "sub_type" in network_type
                    and network_type["sub_type"][i]["value"]
                    == str(self.network_sub_type)
                ][0]
        return network_sub_type

    @property
    def get_network_type(self):
        return [
            i
            for i in settings.CONFIGURATIONS
            if settings.CONFIGURATIONS[i]["value"] == self.network_type
        ][0]

    @property
    def summarized(self):
        return {
            "uid": str(self.uid),
            "name": self.name,
            "fee": self.fee,
            "renewal_frequency": self.RenewalFreequencies.to_slug(
                self.renewal_freequency
            ),
            "fee_type": self.FeeTypes.to_slug(self.fee_type),
            "cpEnabled": self.cp_enabled,
            "filterEnabled": self.filter_enabled,
            "stripePriceId": self.stripe_price_id,
            "trial_period": self.trial_period,
            "subscription_type": self.get_subscription_type_display(),
            "network": str(self.network_id),
            "network_sub_type": self.get_network_sub_type,
            "network_type": self.get_network_type,
            "add_on": self.is_add_on,
        }

    # def summarized_for_user(self, user):
    #     return self.summarized

    class Meta:
        ordering = ("name",)

    @property
    def annual_fee(self):
        if self.renewal_freequency == self.RenewalFreequencies.MONTHLY.value:
            try:
                fees = int(self.fee)
            except ValueError:
                fees = 0
            discounted_fee = int(math.ceil(fees * 0.8))
            return discounted_fee * 12
        try:
            return int(self.fee)
        except:
            return 0

    @property
    def monthly_fee(self):
        if self.renewal_freequency == self.RenewalFreequencies.MONTHLY.value:
            return self.fee
        return "NA"

    @property
    def is_monthly(self):
        """Check if subscription template is monthly"""
        return self.renewal_freequency == self.RenewalFreequencies.MONTHLY.value

    @property
    def per_seat(self):
        """Check if subscription template is charged per seat."""
        return self.fee_type == self.FeeTypes.PER_SEAT.value

    @property
    def yearly_renewal(self):
        return self.RenewalFreequencies.YEARLY.value

    @property
    def monthly_renewal(self):
        return self.RenewalFreequencies.MONTHLY.value

    @staticmethod
    def get_free_plan(role_id=6):
        """Get or create a free subscription"""
        subscription = SubscriptionTemplate.objects.filter(
            stripe_price_id__isnull=True, fee=0
        ).first()
        if not subscription:
            subscription = SubscriptionTemplate.objects.create(
                name="Free",
                fee=0,
                role_id=role_id,
                renewal_freequency=SubscriptionTemplate.RenewalFreequencies.LIFETIME.value,
            )
        return subscription

    @staticmethod
    def get_plan_if_multiple(subscription):
        plan = {
            "billing_cycle_anchor": subscription.get("billing_cycle_anchor", 0),
            "current_period_start": subscription.get("current_period_start", 0),
            "current_period_end": subscription.get("current_period_end", 0),
            "created": subscription.get("created", 0),
            "ended_at": subscription.get("ended_at", 0),
            "start_date": subscription.get("start_date", 0),
            "latest_invoice": subscription.get("latest_invoice"),
            "quantity": subscription.get("quantity"),
            "trial_end": subscription.get("trial_end", 0),
            "trial_start": subscription.get("trial_start", 0),
            "status": subscription.get("status"),
        }

        if subscription.get("canceled_at"):
            plan.update(
                {
                    "canceled_at": subscription.get("canceled_at", 0),
                    "cancel_at": subscription.get("cancel_at", 0),
                    "cancel_at_period_end": subscription.get(
                        "cancel_at_period_end", False
                    ),
                }
            )
        if subscription.get("items"):
            for item in subscription.get("items"):
                plan_amount = plan.get("price", {}).get("unit_amount", 0)
                if plan_amount < item.get("price", {}).get("unit_amount", 0):
                    plan.update(
                        {
                            "price": item.get("price", {}),
                            "active": item.get("plan", {}).get("active"),
                            "currency": item.get("plan", {}).get("currency"),
                            "interval": item.get("plan", {}).get("interval"),
                            "quantity": item.get("quantity"),
                        }
                    )
        elif subscription.get("plan"):
            plan.update(
                {
                    "latest_invoice": subscription.get("latest_invoice"),
                    "active": subscription.get("plan", {}).get("active"),
                    "interval": subscription.get("plan", {}).get("interval"),
                    "amount": subscription.get("plan", {}).get("amount"),
                }
            )
        return plan

    def purchase_free_plan(self, member, seats_count=1):
        if self.stripe_price_id:
            return False
        from payments.models import Transaction, NetworkCurrentPlan, Currency

        currency = Currency.objects.all().first()
        state = Transaction.States.OK.value
        status = Transaction.MembershipStatus.Active.value
        transaction = Transaction.objects.create(
            stripe_charge_id=None,
            stripe_subscription_id=None,
            member=member,
            status=status,
            amount=0,
            currency=currency,
            processed=datetime.now(),
            number_of_seats=seats_count,
            user=member.user,
            state=state,
            subscription_template=self,
            network=member.network,
            start_date=datetime.now(),
            renewable_date=None,
            stripe_response_details=None,
        )

        # update to user's current plan table

        user_current_plan = NetworkCurrentPlan.objects.filter(
            network=transaction.network
        ).first()
        created = False
        if not user_current_plan:
            user_current_plan, created = NetworkCurrentPlan.objects.get_or_create(
                network=transaction.network, user=transaction.user
            )
        if transaction not in user_current_plan.transactions.all():
            user_current_plan.number_of_seats = (
                user_current_plan.number_of_seats + transaction.number_of_seats
            )
            user_current_plan.subscription_template = self
            user_current_plan.transactions.add(transaction)
            if created:
                user_current_plan.start_date = transaction.start_date
                user_current_plan.termination_request_date = (
                    transaction.termination_request_date
                )
            user_current_plan.save()

        return {
            "subscription": None,
            "start_date": datetime.now(),
            "amount": 0,
            "seats": seats_count,
            "trial_end": self.trial_period or 0,
            "trial_start": datetime.now(),
        }

    def purchase_subscription(
        self,
        member,
        customer_id,
        payment_method_id,
        currency,
        interval,
        seats_count=1,
        is_trial=False,
        coupon_code=None,
    ):
        """Pay to subscription."""

        from payments.models import Transaction, NetworkCurrentPlan

        stripe.api_key = settings.STRIPE_SECRET_KEY
        if isinstance(seats_count, str):
            seats_count = int(seats_count)

        logger.info(
            f"Creating a subscription {member, customer_id, payment_method_id, currency, interval, seats_count, is_trial, coupon_code}"
        )
        end = datetime.now() + timedelta(minutes=1)
        if self.trial_period != 0:
            end = datetime.now() + timedelta(days=int(self.trial_period or 0))
        quantity = 1
        if self.fee_type == self.FeeTypes.PER_SEAT.value:
            quantity = seats_count or quantity
        try:
            # Attach the payment method to the customer
            if payment_method_id:
                stripe.PaymentMethod.attach(
                    payment_method_id,
                    customer=customer_id,
                )
                # Set the default payment method on the customer
                stripe.Customer.modify(
                    customer_id,
                    invoice_settings={
                        "default_payment_method": payment_method_id,
                    },
                )

        except Exception as e:
            traceback.print_exc()
            return {
                "error": {"message": str(e), "info": "attaching payment method failed"}
            }
        try:
            items = []
            if self.support:
                prices = self.get_all_prices()
                for price in prices.get("year", []):
                    items.append({"price": price, "quantity": 1})
            else:
                items = [{"price": self.get_price_id(interval), "quantity": quantity}]
            # Create the subscription
            logger.info("Fetched items for subscription")
            if not coupon_code:
                coupon_code = self.get_coupon(interval)
            if is_trial:
                subscription = stripe.Subscription.create(
                    customer=customer_id,
                    items=items,
                    expand=["latest_invoice.payment_intent"],
                    trial_end=end,
                    coupon=coupon_code,
                    cancel_at_period_end=is_trial,
                )

                logger.info("Trial subscription")
            else:
                subscription = stripe.Subscription.create(
                    customer=customer_id,
                    items=items,
                    expand=["latest_invoice.payment_intent"],
                    # trial_end=end,
                    coupon=coupon_code,
                    # cancel_at_period_end=is_trial
                )
                stripe_subscription_id = subscription.get("id")

                logger.info(f"Created Subscription {stripe_subscription_id}")
                # trial_days = end - datetime.now()
                # if subscription.get('billing_cycle_anchor') and (trial_days > timedelta(days=0)):
                #     updated_billing_anchor = datetime.fromtimestamp(subscription.get('billing_cycle_anchor')) + trial_days
                #     stripe.Subscription.modify(stripe_subscription_id, billing_cycle_anchor=updated_billing_anchor)

            # Create a transaction ends
            stripe_subscription_id = subscription.get("id")
            status = Transaction.MembershipStatus.Pending.value
            state = Transaction.States.PROCESSING.value
            amount = 0
            subscription_currency = None
            parsed_subscription = self.get_plan_if_multiple(subscription)
            if parsed_subscription:
                if parsed_subscription.get("active"):
                    status = Transaction.MembershipStatus.Active.value
                    state = Transaction.States.OK.value
                amount = parsed_subscription.get("amount", 0)
                subscription_currency = parsed_subscription.get("currency")
            currency = subscription_currency if subscription_currency else currency
            start_date = parsed_subscription.get("current_period_start")
            renewable_date = parsed_subscription.get("current_period_end")

            from payments.models import Currency

            quantity = parsed_subscription.get("quantity")
            amount = amount * quantity
            logger.info(
                f"Created Subscription currency: {currency} start_date: {start_date} renewable_date: {renewable_date} amount: {amount} quantity {quantity}"
            )
            action_string = "plan: {0} seats:{1} interval: {2}".format(
                self.name, seats_count, interval
            )
            transaction = Transaction.objects.create(
                stripe_charge_id=stripe_subscription_id,
                stripe_subscription_id=stripe_subscription_id,
                member=member,
                status=status,
                amount=amount,
                currency=Currency.objects.filter(symbol__iexact=currency).first(),
                processed=datetime.now(),
                number_of_seats=quantity,
                user=member.user,
                state=state,
                subscription_template=self,
                network=member.network,
                start_date=datetime.fromtimestamp(start_date),
                renewable_date=datetime.fromtimestamp(renewable_date),
                stripe_response_details=json.dumps(subscription),
                stripe_payment_method_id=payment_method_id,
                action=Transaction.Action.CREATESUBSCRIPTION.value,
                action_string=action_string,
            )

            logger.info(f"Created Transaction Entry {transaction.pk}")
            number_of_seats = 0
            if state == Transaction.States.OK.value:

                # update to user's current plan table
                user_current_plan = NetworkCurrentPlan.objects.filter(
                    network=transaction.network
                ).first()
                created = False
                if not user_current_plan:
                    (
                        user_current_plan,
                        created,
                    ) = NetworkCurrentPlan.objects.get_or_create(
                        network=transaction.network, user=transaction.user
                    )
                user_current_plan.number_of_seats = seats_count
                if transaction not in user_current_plan.transactions.all():
                    transaction_seats = (
                        int(transaction.number_of_seats)
                        if isinstance(transaction.number_of_seats, str)
                        else transaction.number_of_seats
                    )
                    curr_plan_seats = (
                        int(user_current_plan.number_of_seats)
                        if isinstance(user_current_plan.number_of_seats, str)
                        else user_current_plan.number_of_seats
                    )
                    user_current_plan.number_of_seats = (
                        transaction_seats + transaction.number_of_seats
                    )
                    if (
                        user_current_plan.renewable_date
                        and user_current_plan.renewable_date
                        < transaction.renewable_date
                    ):
                        user_current_plan.renewable_date = transaction.renewable_date
                    user_current_plan.subscription_template = (
                        transaction.subscription_template
                    )
                    if created:
                        user_current_plan.start_date = transaction.start_date
                        user_current_plan.termination_request_date = (
                            transaction.termination_request_date
                        )
                if parsed_subscription.get("trial_end", 0):
                    user_current_plan.trial_end = datetime.fromtimestamp(
                        parsed_subscription.get("trial_end", 0)
                    )
                if not user_current_plan.subscription_template:
                    user_current_plan.subscription_template = self
                user_current_plan.stripe_subscription_id = stripe_subscription_id
                user_current_plan.save()
                # Apply trial if possible
                if not is_trial:
                    user_current_plan.handle_trial(subscription)
                # Apply trial if possible
                user_current_plan.save()
                transaction.stripe_response_details = json.dumps(
                    user_current_plan.get_subscription_summarized(
                        payment_method_id=payment_method_id
                    )
                )
                transaction.save()
                user_current_plan.transactions.add(transaction)
                number_of_seats = user_current_plan.number_of_seats

            return {
                "subscription": subscription,
                "start_date": datetime.fromtimestamp(start_date),
                "amount": amount,
                "seats": number_of_seats,
                "transaction_id": transaction.uid,
                "trial_end": (
                    datetime.fromtimestamp(
                        parsed_subscription.get("trial_end")
                        or datetime.today().toordinal()
                    )
                    - datetime.now()
                ).days,
                "trial_start": datetime.fromtimestamp(
                    parsed_subscription.get("trial_start") or 0
                ),
            }
        except Exception as e:
            traceback.print_exc()
            return {
                "error": {
                    "message": str(e),
                    "info": "error while creating subscription",
                }
            }

    # def purchase_individual_subscription(self, member, customer_id, payment_method_id, currency, interval,
    #                                      is_trial=False):
    #     """Pay to subscription."""
    #     if self.subscription_type != self.SubscriptionTypes.INDIVIDUAL.value:
    #         return False
    #     from payments.models import Transaction, UserSubscriptionPlan
    #     stripe.api_key = settings.STRIPE_SECRET_KEY
    #     end = datetime.now() + timedelta(minutes=1)
    #     if self.trial_period != 0:
    #         end = datetime.now() + timedelta(days=int(self.trial_period or 0))
    #     quantity = 1
    #     try:
    #         # Attach the payment method to the customer
    #         if payment_method_id:
    #             stripe.PaymentMethod.attach(
    #                 payment_method_id,
    #                 customer=customer_id,
    #             )
    #             # Set the default payment method on the customer
    #             stripe.Customer.modify(
    #                 customer_id,
    #                 invoice_settings={
    #                     'default_payment_method': payment_method_id,
    #                 },
    #             )

    #     except Exception as e:
    #         return {'error': {'message': str(e), 'info': 'attaching payment method failed'}}
    #     try:
    #         items = []
    #         if self.support:
    #             prices = self.get_all_prices()
    #             for price in prices.get('year', []):
    #                 items.append({
    #                     'price': price,
    #                     'quantity': 1
    #                 })
    #         else:
    #             items = [{'price': self.get_price_id(interval), 'quantity': quantity}]
    #         # Create the subscription
    #         subscription = stripe.Subscription.create(
    #             customer=customer_id,
    #             items=items,
    #             expand=['latest_invoice.payment_intent'],
    #             trial_end=end,
    #             coupon=self.get_coupon(interval),
    #             cancel_at_period_end=is_trial
    #         )
    #         # Create a transaction ends
    #         stripe_subscription_id = subscription.get('id')
    #         status = Transaction.MembershipStatus.Pending.value
    #         state = Transaction.States.PROCESSING.value
    #         amount = 0
    #         subscription_currency = None
    #         parsed_subscription = self.get_plan_if_multiple(subscription)
    #         if parsed_subscription:
    #             if parsed_subscription.get('active'):
    #                 status = Transaction.MembershipStatus.Active.value
    #                 state = Transaction.States.OK.value
    #             amount = parsed_subscription.get('amount', 0)
    #             subscription_currency = parsed_subscription.get('currency')
    #         currency = subscription_currency if subscription_currency else currency
    #         start_date = parsed_subscription.get('current_period_start')
    #         renewable_date = parsed_subscription.get('current_period_end')
    #         from payments.models import Currency
    #         quantity = parsed_subscription.get('quantity')
    #         amount = amount * quantity
    #         action_string = "plan: {0} seats:1 interval: {1}".format(self.name, interval)
    #         transaction = Transaction.objects.create(stripe_charge_id=stripe_subscription_id,
    #                                                  stripe_subscription_id=stripe_subscription_id,
    #                                                  member=member, status=status,
    #                                                  amount=amount,
    #                                                  currency=Currency.objects.filter(symbol__iexact=currency).first(),
    #                                                  processed=datetime.now(), number_of_seats=quantity,
    #                                                  user=member.user,
    #                                                  state=state,
    #                                                  subscription_template=self,
    #                                                  network=member.network,
    #                                                  start_date=datetime.fromtimestamp(start_date),
    #                                                  renewable_date=datetime.fromtimestamp(renewable_date),
    #                                                  stripe_response_details=json.dumps(subscription),
    #                                                  stripe_payment_method_id=payment_method_id,
    #                                                  action=Transaction.Action.CREATESUBSCRIPTION.value,
    #                                                  action_string=action_string
    #                                                  )
    #         number_of_seats = 1
    #         if state == Transaction.States.OK.value:

    #             # update to user's current plan table
    #             user_current_plan = UserSubscriptionPlan.objects.filter(network=transaction.network).first()
    #             created = False
    #             if not user_current_plan:
    #                 user_current_plan, created = UserSubscriptionPlan.objects.get_or_create(
    #                     network=transaction.network, user=transaction.user)
    #             if transaction not in user_current_plan.transactions.all():
    #                 if user_current_plan.renewable_date and \
    #                         user_current_plan.renewable_date < transaction.renewable_date:
    #                     user_current_plan.renewable_date = transaction.renewable_date
    #                 user_current_plan.subscription_template = transaction.subscription_template
    #                 if created:
    #                     user_current_plan.start_date = transaction.start_date
    #                     user_current_plan.termination_request_date = transaction.termination_request_date

    #                 if parsed_subscription.get('trial_end', 0):
    #                     user_current_plan.trial_end = datetime.fromtimestamp(parsed_subscription.get('trial_end', 0))
    #                 user_current_plan.stripe_subscription_id = stripe_subscription_id
    #                 user_current_plan.save()
    #                 transaction.stripe_response_details = json.dumps(user_current_plan.get_subscription_summarized(
    #                     payment_method_id=payment_method_id))
    #                 transaction.save()
    #                 user_current_plan.transactions.add(transaction)
    #                 number_of_seats = 1

    #         return {
    #             'subscription': subscription,
    #             'start_date': datetime.fromtimestamp(start_date),
    #             'amount': amount,
    #             'seats': number_of_seats,
    #             'transaction_id': transaction.uid,
    #             'trial_end': (datetime.fromtimestamp(parsed_subscription.get(
    #                 'trial_end', datetime.today().toordinal())) - datetime.now()).days,
    #             'trial_start': datetime.fromtimestamp(parsed_subscription.get('trial_start', 0))
    #         }
    #     except Exception as e:
    #         return {'error': {'message': str(e), 'info': 'error while creating subscription'}}

    def get_prices(self):
        product_id = self.stripe_price_id
        stripe.api_key = settings.STRIPE_SECRET_KEY
        data = {}
        try:
            prices = stripe.Plan.list(product=product_id, active=True)
            for item in prices.get("data", []):
                data[item.get("interval")] = {
                    "id": item.get("id"),
                    "amount": item.get("amount"),
                }
        except InvalidRequestError:
            pass
        return data

    def get_yearly_price_id(self):
        data = self.get_prices()
        if data.get("year"):
            return data.get("year").get("id")

    def get_yearly_price_amount(self):
        data = self.get_prices()
        if data.get("year"):
            return data.get("year").get("amount")

    def get_monthly_price_id(self):
        data = self.get_prices()
        if data.get("month"):
            return data.get("month").get("id")

    def get_monthly_price_amount(self):
        data = self.get_prices()
        if data.get("month"):
            return data.get("month").get("amount")

    def get_all_prices(self):
        product_id = self.stripe_price_id
        stripe.api_key = settings.STRIPE_SECRET_KEY
        prices = stripe.Plan.list(product=product_id, active=True)
        data = {}
        for item in prices.get("data", []):
            price_list = data.get(item.get("interval"), [])
            price_list.append(item.get("id"))
            data[item.get("interval")] = price_list
        return data

    def get_price_id(self, subscription_period):
        if (
            self.RenewalFreequencies.from_slug(subscription_period)
            == self.RenewalFreequencies.YEARLY.value
        ):
            return self.get_yearly_price_id()
        elif (
            self.RenewalFreequencies.from_slug(subscription_period)
            == self.RenewalFreequencies.MONTHLY.value
        ):
            return self.get_monthly_price_id()

    def get_coupon(self, subscription_period):
        # if self.RenewalFreequencies.from_slug(subscription_period) == \
        #         self.RenewalFreequencies.YEARLY.value:
        #     coupon_id = 'yearly-discount'
        #     try:
        #         stripe.Coupon.retrieve('yearly-discount')
        #     except InvalidRequestError:
        #         stripe.Coupon.create(
        #             duration='forever',
        #             id=coupon_id,
        #             percent_off=20,
        #         )
        #     return coupon_id
        return ""

    @staticmethod
    def get_interval_slug(renewal_frequency):
        for item in SubscriptionTemplate.RenewalFreequencies.YEARLY.as_user_friendly():
            if item[0] == renewal_frequency:
                return item[1]

    def get_amount(self, subscription_period):
        if (
            self.RenewalFreequencies.from_slug(subscription_period)
            == self.RenewalFreequencies.YEARLY.value
        ):
            return int(self.fee or "0") * 12
        elif (
            self.RenewalFreequencies.from_slug(subscription_period)
            == self.RenewalFreequencies.MONTHLY.value
        ):
            return int(self.fee or "0")


class AvailabilityChoice(models.Model):

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=200)

    def __str__(self):
        return self.name

    class Meta:
        ordering = ("name",)


class Account(models.Model):
    """The profile information for a account, contact information
    etc.
    """

    class Types(CustomEnum):
        DEFAULT = 0
        CORPORATE = 1
        NON_PROFIT = 2
        MOBILE = 3

    MONTHS = [(x, str(x)) for x in range(1, 12 + 1)]

    # system
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)
    admin = models.ForeignKey(User, related_name="accounts", on_delete=models.CASCADE)
    network = models.ForeignKey(
        "networks.Network",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="network_account",
    )
    # staff = models.ForeignKey(User, related_name='managed_accounts', null=True, blank=True)
    # parent = models.ForeignKey('contributors.Account', related_name='children', null=True, blank=True)
    # type = models.PositiveSmallIntegerField(default=Types.DEFAULT, choices=Types.as_user_friendly())
    # aggregate = models.BooleanField(default=False)

    # profile
    name = models.CharField(max_length=120)
    phone_number = models.CharField(max_length=15, blank=True, null=True)
    # mission_statement = models.TextField(blank=True)
    images = models.ManyToManyField(
        "uploads.Upload", related_name="account", blank=True, through="AccountImage"
    )
    website = models.URLField(max_length=200, blank=True, null=True)
    yelp = models.URLField(max_length=200, blank=True, null=True)

    # metadata
    # categories = models.ManyToManyField(Category, related_name='accounts')
    # tags = TaggableManager(through=TaggedAccounts, blank=True)

    # subscription
    plan_level = models.IntegerField(default=0)
    plan_period = models.IntegerField(default=1)
    plan_stores = models.IntegerField(default=1)
    plan_bought = models.DateTimeField(null=True, blank=True)
    plan_expires = models.DateTimeField(null=True, blank=True)
    plan_last_change = models.DateTimeField(blank=True, null=True)
    plan_price = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    plan_trial = models.BooleanField(default=False)
    plan_had_trial = models.BooleanField(default=True)
    referral_code = models.CharField(max_length=32, null=True, blank=True)
    months_redeemed = models.IntegerField(default=0)
    send_weekly_report = models.BooleanField(default=True)
    send_monthly_newsletter = models.BooleanField(default=True)

    # Additional fields for billing purposes
    first_name = models.CharField(max_length=120, null=True, blank=True)
    last_name = models.CharField(max_length=120, null=True, blank=True)
    address = models.ForeignKey(
        "geo.Address",
        related_name="accounts",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )
    setup_purchased = models.BooleanField(default=False)
    request_sent = models.BooleanField(default=False)

    #
    # Exceptions
    #
    class PlanExpired(Exception):
        """
        Thrown when a account tries to perform an action but his plan is expired.
        """

        message = _("No active plan")

    class AccountNotPresent(ValueError):
        """
        Thrown when Account operation (activation) is performed on
        an object lacking an associated account.
        """

        message = _("No account associated ")

    class PlanDoesNotExist(Exception):
        """
        The plan specified in the Account doesn't exist.
        """

        message = _("The specified plan does not exist")

    class PlanOutOfActivations(Exception):
        """
        The user doesn't have any activations left.
        """

        def __init__(self, account):
            if account:
                self.message = [
                    _(
                        "Insufficient activation credits for %(account)s account. Contact %(name)s"
                    )
                    % {
                        "account": account.name,
                        "name": account.admin.get_full_name() or "account holder",
                    }
                ]
            else:
                self.message = [
                    _("Insufficient activation credits. Upgrade your plan.")
                ]

    #
    # Properties
    #

    # def save(self, *args, **kwargs):
    #     for field in [i.name for i in self._meta.get_fields()
    # if (isinstance(i, models.DateTimeField) and getattr(self, i.name))]:
    #         try:
    #             value = getattr(self, field).astimezone(pytz.utc)
    #         except:
    #             value = getattr(self, field)
    #         setattr(self, field, value)
    #     super(Account, self).save(*args, **kwargs)

    # @property
    # def address_city(self):
    #     try:
    #         city = self.address.city
    #     except:
    #         city = None
    #     return city

    # @property
    # def is_active(self):
    #     if (self.plan_level > 0) and self.plan_expires and (self.plan_expires > datetime.utcnow()):
    #         return True
    #     return False

    # @property
    # def offer_count(self):
    #     return self.offers.count()

    # @property
    # def active_offer_count(self):
    #     return self.offers.count()

    # @property
    # def expires_in_days(self):
    #     expires_in = self.plan_expires - datetime.utcnow()
    #     return expires_in.days

    # @property
    # def vouchers(self):
    #     from generic.models import Voucher
    #     from offers.models import Offer
    #     qs = Voucher.for_model(Offer).filter(content_uid__in=self.all_offers)
    #     qs = qs.exclude(state=Voucher.States.REFUNDED)
    #     return qs

    # @property
    # def all_vouchers(self):
    #     from generic.models import Voucher
    #     from offers.models import Offer
    #     qs = Voucher.for_model(Offer).filter(content_uid__in=self.all_offers)
    #     return qs

    # @property
    # def purchases(self):
    #     from generic.models import Purchase
    #     from offers.models import Offer
    #     return Purchase.for_model(Offer).filter(content_uid__in=self.all_offers)

    # @property
    # def all_offers(self):
    #     from offers.models import Offer
    #     return Offer.objects.for_account_minus_child(self)

    # @property
    # def vouchers_plus_child(self):
    #     from generic.models import Voucher
    #     from offers.models import Offer
    #     qs = Voucher.for_model(Offer).filter(content_uid__in=self.all_offers_plus_child)
    #     qs = qs.exclude(state=Voucher.States.REFUNDED)
    #     return qs

    # @property
    # def non_credit_vouchers_plus_child(self):
    #     from generic.models import Voucher
    #     from offers.models import Offer
    #     qs = Voucher.for_model(Offer).filter(content_uid__in=self.all_offers_plus_child.exclude(
    # type=Offer.Types.CREDIT))
    #     qs = qs.exclude(state=Voucher.States.REFUNDED)
    #     return qs

    # @property
    # def credit_used_vouchers_plus_child(self):
    #     from generic.models import Voucher
    #     from offers.models import Offer
    #     qs = Voucher.for_model(Offer).filter(Q(
    #         content_uid__in=self.all_offers_plus_child.exclude(type=Offer.Types.CREDIT)) | Q(Q(
    #             content_uid__in=self.all_offers_plus_child.filter(type=Offer.Types.CREDIT)) & Q(used__isnull=False)))
    #     qs = qs.exclude(state=Voucher.States.REFUNDED)
    #     return qs

    # @property
    # def purchases_plus_child(self):
    #     from generic.models import Purchase
    #     from offers.models import Offer
    #     return Purchase.for_model(Offer).filter(content_uid__in=self.all_offers_plus_child)

    # @property
    # def all_offers_plus_child(self):
    #     from offers.models import Offer
    #     return Offer.objects.for_account_plus_child(self)

    # @property
    # def network_enabled(self):
    #     if self.admin.network_admin.exists():
    #         return True
    #     return False

    # @property
    # def network(self):
    #     return self.admin.network_admin.all()[0] if self.network_enabled else None

    # @property
    # # @cached
    # def simplified(self):
    #     simplified = self.summarized

    #     simplified.update({
    #         'tags': [t.name for t in self.tags.all()],
    #         'created': self.created,
    #         'offerCount': self.offer_count,
    #         # 'activeOfferCount': self.active_offer_count,
    #         # Voucher metrics including children
    #         'soldVoucherCount': self.vouchers_plus_child.count(),
    #         'usedVoucherCount': self.vouchers_plus_child.used().count(),
    #         'expiredVoucherCount': self.vouchers_plus_child.expired().count(),
    #         'totalVoucherValue': self.non_credit_vouchers_plus_child.sum_values(),
    #         'totalVoucherRevenue': self.credit_used_vouchers_plus_child.sum_revenue(),

    #         # Purchase/redemptions metrics including children
    #         'redemptionCount': self.purchases_plus_child.redemptions().count(),
    #         'totalRedemptionRevenue': self.purchases_plus_child.redemptions().sum_revenue(),
    #         'totalRedemptionValue': self.purchases_plus_child.redemptions().sum_redemption_amount(),
    #         'images': [i.simplified for i in self.images.all()],
    #         # 'parent': self.parent.summarized if self.parent else None,
    #         # 'type': self.Types.to_slug(self.type),

    #         # standalone metrics
    #         'accountRedemptionRevenue': self.purchases.redemptions().sum_revenue(),
    #         'accountRedemptionValue': self.purchases.redemptions().sum_redemption_amount(),
    #         'accountVoucherRevenue': self.vouchers.sum_revenue(),
    #         'accountVoucherValue': self.vouchers.sum_values(),
    #         'creditVouchers': self.credit_vouchers,
    #     })
    #     return simplified

    # @property
    # # @cached
    # def summarized(self):
    #     summary = {
    #         'uid': self.uid,
    #         'name': self.name,
    #         'resourceUri': self.get_api_uri(),
    #         'categories': [c.slug for c in self.categories.all()],
    #         # 'missionStatement': self.mission_statement,
    #         'active': self.is_active,
    #     }
    #     try:
    #         profile = Profile.objects.get(user=self.admin)
    #         author_info = profile.summarized
    #         if self.network:
    #             member = self.admin.network_member.filter(network=self.network).first()
    #             if member:
    #                 author_info['formattedRole'] = member.formatted_role
    #                 author_info['memberId'] = member.uid
    #                 author_info['primaryRole'] = member.primary_role
    #     except:
    #         author_info = None

    #     summary['author'] = author_info

    #     return summary

    # @models.permalink
    # def get_api_uri(self):
    #     return ('accounts-detail', (), {
    #         'account_uid': self.uid,
    #     })

    # def __str__(self):
    #     return self.name

    #
    # Methods
    #
    # @staticmethod
    # def month_dates():
    #     """
    #     Returns a tuple (now, first_date_of_month, first_day_of_next_month)
    #     """
    #     from calendar import monthrange
    #     now = datetime.utcnow()
    #     first_day, month_length = monthrange(now.year, now.month)

    #     month_start = datetime(now.year, now.month, 1)
    #     next_month = month_start + timedelta(month_length)

    #     return (now, month_start, next_month)

    # @property
    # def current_activations(self):
    #     """
    #     Returns a queryset containing all activations for the current month.
    #     """
    #     from offers.models import Offer, Activation

    #     now, month_first, next_month_first = self.month_dates()

    #     # Find all offers associated to this account
    #     current = Activation.objects.filter(user=self.admin).\
    #         filter(Q(offer__type=Offer.Types.FLASH_DEAL) | Q(offer__type=Offer.Types.DEAL))
    #     current = current.filter(created__range=(month_first, next_month_first))

    #     return current

    # @property
    # def get_membership_count(self):
    #     from network_settings.models import Contributor
    #     count = self.contributor.filter(Q(expires__isnull=True) | Q(
    #         expires__gt=datetime.utcnow()), Q(state=Contributor.States.Active)).count()
    #     return {'membershipCount': count}


# @receiver(pre_delete, sender=Account)
# def _mymodel_delete(sender, instance, **kwargs):
#     from django.db import connection
#     cursor = connection.cursor()
#     cursor.execute("DELETE FROM payments_cancellation WHERE merchant_id='" + str(instance.uid) + "'")


class AccountImage(models.Model):
    """Holds extra information about the relationship between an offer and its
    attachments.
    """

    account = models.ForeignKey(Account, on_delete=models.CASCADE)
    upload = models.ForeignKey("uploads.Upload", on_delete=models.CASCADE)
    info = models.CharField(max_length=128, null=True)

    # class Meta:
    #     db_table = 'contributors_account_images'

    # def save(self, *args, **kwargs):
    #     return super(AccountImage, self).save(*args, **kwargs)

    # @property
    # def simplified(self):
    #     # Make sure not to fail if there's an error
    #     if not self.upload:
    #         return None

    #     simple = self.upload.simplified
    #     simple.update({'tag': self.info})
    #     return simple


class LocationPhoto(models.Model):

    """Photos for locations"""
    location = models.ForeignKey(
        "Location",
        related_name="photos",
        on_delete=models.CASCADE
    )
    upload = models.ForeignKey(
        "uploads.Upload",
        related_name="location_photos",
        on_delete=models.CASCADE
    )
    member = models.ForeignKey(  
        "networks.Member",
        related_name="photos",
        on_delete=models.CASCADE,
        null=True, blank=True
    )
    pinned = models.BooleanField(default=False)
    is_owner_uploaded = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class Promotion(models.Model):

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)
    member = models.ForeignKey(
        "networks.Member",
        related_name="member_promotions",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
    )
    location = models.ForeignKey(
        Location,
        related_name="location_promotions",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=150)                
    description = models.TextField(blank=True, null=True)  
    fine_print = models.TextField(blank=True, null=True) 
    # image = models.ForeignKey(
    #     "uploads.Upload",
    #     related_name="promotion_images",
    #     null=True,
    #     blank=True,
    #     on_delete=models.CASCADE,
    # )
    images = models.ManyToManyField(
        "uploads.Upload",
        related_name="promotion_images",
        blank=True
    )
    allow_comments = models.BooleanField(default=True)   

    content_privacy = models.JSONField(null=True, blank=True)
    custom_privacy = ArrayField(models.IntegerField(), null=True, blank=True)

    channel = models.ForeignKey(
        "networks.Channel",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )

    def __str__(self):
        return self.name
    

class ClaimRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    uid = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    location = models.ForeignKey(Location, on_delete=models.CASCADE, related_name="claim_requests")
    member = models.ForeignKey("networks.Member", on_delete=models.CASCADE, related_name="claim_requests")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("location", "member") 
