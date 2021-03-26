
import datetime
import json
from abc import ABC, abstractmethod
from rest_framework import serializers
from rest_framework.fields import DateTimeField
from uuid import UUID


class BaseSerializer(serializers.Serializer):

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(BaseSerializer, self).__init__(*args, **kwargs)


class JSONEncoder(json.JSONEncoder):

    def default(self, obj):
        if isinstance(obj, (datetime.datetime, datetime.date, datetime.time)):
            return DateTimeField().to_representation(obj)
        elif isinstance(obj, datetime.timedelta):
            return DateTimeField().to_representation((datetime.datetime.min + obj).time())
        if isinstance(obj, UUID):
            return '{}'.format(obj)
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

        if self.property_type == 'simplified':
            if self.many:
                return self.jsonify([self._simplified(obj) for obj in self.instance])
            return self.jsonify(self._simplified(self.instance))
        else:
            if self.many:
                return self.jsonify([self._summarized(obj) for obj in self.instance])
            return self.jsonify(self._summarized(self.instance))

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        self.many = kwargs.pop('many', False)
        self.property_type = kwargs.pop('property', 'summarized')
        if len(args):
            self.instance = args[0]
        else:
            self.instance = kwargs.pop('instance', None)
        # super(BaseModelSerializer, self).__init__(*args, **kwargs)
