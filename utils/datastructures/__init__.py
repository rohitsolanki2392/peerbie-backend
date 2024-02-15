from enum import Enum
from django.template.defaultfilters import slugify
import copy
from dateutil import relativedelta
from datetime import datetime
import warnings
import six
from django.utils.translation import ugettext as _
from django.utils.deprecation import RemovedInDjango40Warning

__ALL__ = ["Enum"]


class SortedDict(dict):
    """
    A dictionary that keeps its keys in the order in which they're inserted.
    """

    def __new__(cls, *args, **kwargs):
        instance = super(SortedDict, cls).__new__(cls, *args, **kwargs)
        instance.keyOrder = []
        return instance

    def __init__(self, data=None):
        warnings.warn(
            "SortedDict is deprecated and will be removed in Django 1.9.",
            RemovedInDjango40Warning,
            stacklevel=2,
        )
        if data is None or isinstance(data, dict):
            data = data or []
            super(SortedDict, self).__init__(data)
            self.keyOrder = list(data) if data else []
        else:
            super(SortedDict, self).__init__()
            super_set = super(SortedDict, self).__setitem__
            for key, value in data:
                # Take the ordering from first key
                if key not in self:
                    self.keyOrder.append(key)
                # But override with last value in data (dict() does this)
                super_set(key, value)

    def __deepcopy__(self, memo):
        return self.__class__(
            [(key, copy.deepcopy(value, memo)) for key, value in self.items()]
        )

    def __copy__(self):
        # The Python's default copy implementation will alter the state
        # of self. The reason for this seems complex but is likely related to
        # subclassing dict.
        return self.copy()

    def __setitem__(self, key, value):
        if key not in self:
            self.keyOrder.append(key)
        super(SortedDict, self).__setitem__(key, value)

    def __delitem__(self, key):
        super(SortedDict, self).__delitem__(key)
        self.keyOrder.remove(key)

    def __iter__(self):
        return iter(self.keyOrder)

    def __reversed__(self):
        return reversed(self.keyOrder)

    def pop(self, k, *args):
        result = super(SortedDict, self).pop(k, *args)
        try:
            self.keyOrder.remove(k)
        except ValueError:
            # Key wasn't in the dictionary in the first place. No problem.
            pass
        return result

    def popitem(self):
        result = super(SortedDict, self).popitem()
        self.keyOrder.remove(result[0])
        return result

    def _iteritems(self):
        for key in self.keyOrder:
            yield key, self[key]

    def _iterkeys(self):
        for key in self.keyOrder:
            yield key

    def _itervalues(self):
        for key in self.keyOrder:
            yield self[key]

    if six.PY3:
        items = _iteritems
        keys = _iterkeys
        values = _itervalues
    else:
        iteritems = _iteritems
        iterkeys = _iterkeys
        itervalues = _itervalues

        def items(self):
            return [(k, self[k]) for k in self.keyOrder]

        def keys(self):
            return self.keyOrder[:]

        def values(self):
            return [self[k] for k in self.keyOrder]

    def update(self, dict_):
        for k, v in six.iteritems(dict_):
            self[k] = v

    def setdefault(self, key, default):
        if key not in self:
            self.keyOrder.append(key)
        return super(SortedDict, self).setdefault(key, default)

    def copy(self):
        """Returns a copy of this object."""
        # This way of initializing the copy means it works for subclasses, too.
        return self.__class__(self)

    def __repr__(self):
        """
        Replaces the normal dict.__repr__ with a version that returns the keys
        in their sorted order.
        """
        return "{%s}" % ", ".join("%r: %r" % (k, v) for k, v in six.iteritems(self))

    def clear(self):
        super(SortedDict, self).clear()
        self.keyOrder = []


def formatted_privacy_settings(content):
    from network_settings.models import Role

    if (
        not content.content_privacy
        and not content.custom_privacy
        and not content.channel_id
    ):
        return _("Everyone")
    if not content.network_id:
        return _("Contacts")
    else:
        if content.custom_privacy:
            return _("Shared Privately")
        else:
            if content.content_privacy:
                privacy = content.content_privacy
                if len(privacy.keys()) == 2:
                    role = privacy.pop("role", None)
                    if not role:
                        return "".join(privacy.values())
                    else:
                        return "%s %s" % (list(privacy.values())[0], role.capitalize())
                if len(privacy.keys()) == 1:
                    return list(privacy.keys())[0].capitalize()

                if len(privacy.keys()) == 1 and "role" in privacy:
                    role = privacy["role"]
                    if Role.objects.filter(slug=role).exists():
                        return Role.objects.filter(slug=role).first().name
                    return privacy["role"]
            if content.channel_id:
                return content.channel.name
            if content.network_id:
                return content.network.name


def get_date_in_months(date):
    current_date = datetime.utcnow()
    if date > current_date:
        prefix = "in "
        r = relativedelta.relativedelta(date, current_date)
    else:
        prefix = ""
        r = relativedelta.relativedelta(current_date, date)
    year = r.years
    month = r.months
    if year <= 2:
        if year * 12 > 30:
            if month != 0:
                result = _("%(year)s years and %(month)s months") % {
                    "year": year,
                    "month": month,
                }
            else:
                result = _("%(year)s years") % {"year": year}
        else:
            month = (year * 12) + month
            if month != 0:
                if month == 1:
                    result = _("1 month")
                else:
                    result = _("%(month)s months") % {"month": month}
            else:
                result = _("this month")
    else:
        if month != 0:
            result = _("%(year)s years and %(month)s months") % {
                "year": year,
                "month": month,
            }
        else:
            result = _("%(year)s years") % {"year": year}
    return prefix + result


class CustomEnum(Enum):
    @classmethod
    def as_user_friendly(cls):
        return list((i[1].value, i[0]) for i in cls.__members__.items())

    @classmethod
    def as_slugs(cls):
        return list(slugify(i[1].name) for i in cls.__members__.items())

    @classmethod
    def as_user_friendly_slugs(cls):
        return list((slugify(i[1].name), i[0]) for i in cls.__members__.items())

    @classmethod
    def as_values(cls):
        return list((i[1].value) for i in cls.__members__.items())

    @classmethod
    def from_slug(cls, slug):
        """Returns the value associated with this slug"""
        if slug not in cls.as_slugs():
            raise KeyError
        else:
            return cls.as_values()[cls.as_slugs().index(slug)]

    @classmethod
    def to_slug(cls, value):
        """Returns the slug corresponding to a value"""
        if value not in cls.as_values():
            raise KeyError
        else:
            return cls.as_slugs()[cls.as_values().index(value)]

    # @classmethod
    # def to_slug(cls, value):
    #     """Returns the camelCased constant name for this value"""
    #     if value not in cls.as_values:
    #         raise KeyError
    #     else:
    #         return cls._camel_cased[cls.as_values.index(value)]
