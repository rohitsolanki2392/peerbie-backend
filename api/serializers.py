import datetime
import json
import decimal
import uuid


from abc import ABC, abstractmethod
from django.db.models.query import QuerySet

from rest_framework import serializers
from rest_framework.fields import DateTimeField, DateField
from django.contrib.gis.geos import Point
from users.tasks import update_visible_user_count
from utils.loggers import VisitLogger


VISIBLE_COUNT_ENABLED_MODELS = ["Post", "Comment"]


class BaseSerializer(serializers.Serializer):
    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop("network", None)
        self.user = kwargs.pop("user", None)
        self.member = kwargs.pop("member", None)
        super(BaseSerializer, self).__init__(*args, **kwargs)


class JSONEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, (datetime.datetime, datetime.time)):
            return DateTimeField().to_representation(obj)
        elif isinstance(obj, datetime.date):
            return DateField().to_representation(obj)
        elif isinstance(obj, datetime.timedelta):
            return str(obj.total_seconds())
        elif isinstance(obj, decimal.Decimal):
            return float(obj)
        elif isinstance(obj, uuid.UUID):
            return str(obj)
        elif isinstance(obj, QuerySet):
            return tuple(obj)
        elif isinstance(obj, bytes):
            # Best-effort for binary blobs. See #4187.
            return obj.decode()
        elif isinstance(obj, Point):
            return str(obj)
        return super(JSONEncoder, self).default(obj)


encoder = JSONEncoder()


class BaseModelSerializer(ABC):
    """
    :param
    args[0] -> Should be the object for serializing
    network -> network object
    user -> user object
    property -> "summarized" or "simplified"
    :return
    A dict based on property specified

    If you are creating multiple subclasses for a single instance then make sure to
    provide version number for cache

    Eg:


    @cached(version=)
    def _simplified(self):
        pass
    """

    @abstractmethod
    def _simplified(self):
        pass

    @abstractmethod
    def _summarized(self):
        pass

    @staticmethod
    def jsonify(data):
        return json.loads(encoder.encode(data))

    @property
    def data(self):

        if self.instance is None:
            return BaseSerializer().data

        if self.property_type == "simplified":
            if self.many:
                resp = []
                for obj in self.instance:
                    if (
                        self._log
                        and obj.__class__.__name__ in VISIBLE_COUNT_ENABLED_MODELS
                        and self.user
                    ):
                        VisitLogger().visited(
                            {
                                "content_type": obj.__class__.__name__,
                                "content_uid": obj.pk,
                                "username": self.user.id,
                            }
                        )
                        # update_visible_user_count.delay(
                        #     {'content_type': obj.__class__.__name__,
                        #      'content_uid': obj.pk,
                        #      'username': self.user.profile.uid})
                    resp.append(self._simplified(obj))
                return self.jsonify(resp)
            if (
                self._log
                and self.instance.__class__.__name__ in VISIBLE_COUNT_ENABLED_MODELS
                and self.user
            ):
                VisitLogger().visited(
                    {
                        "content_type": self.instance.__class__.__name__,
                        "content_uid": self.instance.pk,
                        "username": self.user.id,
                    }
                )
                # update_visible_user_count.delay(
                #     {'content_type': self.instance.__class__.__name__,
                #      'content_uid': self.instance.pk,
                #      'username': self.user.profile.uid})
            return self.jsonify(self._simplified(self.instance))
        else:
            if self.many:
                resp = []
                for obj in self.instance:
                    if (
                        self._log
                        and obj.__class__.__name__ in VISIBLE_COUNT_ENABLED_MODELS
                        and self.user
                    ):
                        VisitLogger().visited(
                            {
                                "content_type": obj.__class__.__name__,
                                "content_uid": obj.pk,
                                "username": self.user.id,
                            }
                        )
                        # update_visible_user_count.delay(
                        #     {'content_type': obj.__class__.__name__,
                        #      'content_uid': obj.pk,
                        #      'username': self.user.profile.uid})
                    resp.append(self._summarized(obj))
                return self.jsonify(resp)
            if (
                self._log
                and self.instance.__class__.__name__ in VISIBLE_COUNT_ENABLED_MODELS
                and self.user
            ):
                VisitLogger().visited(
                    {
                        "content_type": self.instance.__class__.__name__,
                        "content_uid": self.instance.pk,
                        "username": self.user.id,
                    }
                )
                # update_visible_user_count.delay(
                #     {'content_type': self.instance.__class__.__name__,
                #      'content_uid': self.instance.pk,
                #      'username': self.user.profile.uid})
            return self.jsonify(self._summarized(self.instance))

    def __init__(self, *args: object, **kwargs: object) -> object:
        self.network = kwargs.pop("network", None)
        self.user = kwargs.pop("user", None)
        self.many = kwargs.pop("many", False)
        self.point = kwargs.pop("point", None)
        self.member = kwargs.pop("member", None)
        self._log = kwargs.pop("log", None)

        self.property_type = kwargs.pop("property", "summarized")
        if len(args):
            self.instance = args[0]
        else:
            self.instance = kwargs.pop("instance", None)

        # super(BaseModelSerializer, self).__init__(*args, **kwargs)


class BaseModelSerializerExtended(serializers.ModelSerializer):

    """
    :param
    args[0] -> Should be the object for serializing
    network -> network object
    user -> user object
    property -> "summarized" or "simplified"
    :return
    A dict based on property specified

    If you are creating multiple subclasses for a single instance then make sure to
    provide version number for cache

    Eg:


    @cached(version=)
    def _simplified(self):
        pass
    """

    @abstractmethod
    def _simplified(self):
        pass

    @abstractmethod
    def _summarized(self):
        pass

    @staticmethod
    def jsonify(data):
        return json.loads(encoder.encode(data))

    @property
    def data(self):

        if self.instance is None:
            return BaseSerializer().data

        if self.property_type == "simplified":
            if self.many:
                resp = []
                for obj in self.instance:
                    if (
                        obj.__class__.__name__ in VISIBLE_COUNT_ENABLED_MODELS
                        and self.user
                    ):
                        update_visible_user_count.delay(
                            {
                                "content_type": obj.__class__.__name__,
                                "content_uid": obj.pk,
                                "username": self.user.profile.uid,
                            }
                        )
                    resp.append(self._simplified(obj))
                return self.jsonify(resp)
            if (
                self.instance.__class__.__name__ in VISIBLE_COUNT_ENABLED_MODELS
                and self.user
            ):
                update_visible_user_count.delay(
                    {
                        "content_type": self.instance.__class__.__name__,
                        "content_uid": self.instance.pk,
                        "username": self.user.profile.uid,
                    }
                )
            return self.jsonify(self._simplified(self.instance))
        else:
            if self.many:
                resp = []
                for obj in self.instance:
                    if (
                        obj.__class__.__name__ in VISIBLE_COUNT_ENABLED_MODELS
                        and self.user
                    ):
                        update_visible_user_count.delay(
                            {
                                "content_type": obj.__class__.__name__,
                                "content_uid": obj.pk,
                                "username": self.user.profile.uid,
                            }
                        )
                    resp.append(self._summarized(obj))
                return self.jsonify(resp)
            if (
                self.instance.__class__.__name__ in VISIBLE_COUNT_ENABLED_MODELS
                and self.user
            ):
                update_visible_user_count.delay(
                    {
                        "content_type": self.instance.__class__.__name__,
                        "content_uid": self.instance.pk,
                        "username": self.user.profile.uid,
                    }
                )
            return self.jsonify(self._summarized(self.instance))

    def __init__(self, *args: object, **kwargs: object) -> object:
        self.network = kwargs.pop("network", None)
        self.user = kwargs.pop("user", None)
        self.many = kwargs.pop("many", False)
        self.point = kwargs.pop("point", None)
        self.member = kwargs.pop("member", None)

        self.property_type = kwargs.pop("property", "summarized")
        if len(args):
            self.instance = args[0]
        else:
            self.instance = kwargs.pop("instance", None)

        # super(BaseModelSerializer, self).__init__(*args, **kwargs)
