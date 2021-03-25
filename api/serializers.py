
from rest_framework import serializers


class BaseSerializer(serializers.Serializer):

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(BaseSerializer, self).__init__(*args, **kwargs)


class BaseModelSerializer:
    """
    :param
    args[0] -> Should be the object for serializing
    network -> network object
    user -> user object
    property -> "summarized" or "simplified"
    :return
    A dict based on property specified
    """

    @property
    def _simplified(self):
        pass

    @property
    def _summarized(self):
        pass

    @property
    def data(self):
        if not self.instance:
            return BaseSerializer().data
        if self.property_type == 'simplified':
            if self.many:
                return [self._simplified(obj) for obj in self.instance]
            return self._simplified(self.instance)
        else:
            if self.many:
                return [self._summarized(obj) for obj in self.instance]
            return self._summarized(self.instance)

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
