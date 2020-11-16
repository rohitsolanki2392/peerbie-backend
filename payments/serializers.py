from rest_framework import serializers

from networks.serializers import NetworkBaseSerializer
from payments.models import Transaction
from users.serializers import UserSerializer


class TransactionSerializer(serializers.ModelSerializer):
    user = serializers.SerializerMethodField()
    network = serializers.SerializerMethodField()
    state = serializers.CharField(source='get_state_display')

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(TransactionSerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = Transaction
        fields = ('uid', 'amount', 'user', 'state', 'status',
                  'start_date', 'renewable_date', 'number_of_seats', 'network')

    def get_user(self, obj):
        return UserSerializer(instance=obj.user, context={'network': obj.network, 'user': self.user}).data

    def get_network(self, obj):
        if obj.network:
            return NetworkBaseSerializer(instance=obj.network, context={'network': obj.network, 'user': self.user}).data
        return None
