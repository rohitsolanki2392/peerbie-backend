from rest_framework import serializers

from networks.serializers import NetworkBaseSerializer
from payments.models import Transaction, UsersCurrentPlan
from users.serializers import UserSerializer


class TransactionSerializer(serializers.ModelSerializer):
    user = serializers.SerializerMethodField()
    network = serializers.SerializerMethodField()
    subscription_plan = serializers.SerializerMethodField()
    state = serializers.CharField(source='get_state_display')

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(TransactionSerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = Transaction
        fields = ('uid', 'amount', 'user', 'state', 'status',
                  'start_date', 'renewable_date', 'number_of_seats', 'network', 'subscription_plan')

    def get_user(self, obj):
        return UserSerializer(instance=obj.user, context={'network': obj.network, 'user': self.user}).data

    def get_network(self, obj):
        if obj.network:
            return NetworkBaseSerializer(instance=obj.network, context={'network': obj.network, 'user': self.user}).data
        return None

    def get_subscription_plan(self, obj):
        if obj.subscription_template:
            return obj.subscription_template.summarized
        return None


class CurrentPlanSerializer(serializers.ModelSerializer):
    user = serializers.SerializerMethodField()
    network = serializers.SerializerMethodField()
    subscription_plan = serializers.SerializerMethodField()
    # state = serializers.CharField(source='get_state_display')

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(CurrentPlanSerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = UsersCurrentPlan
        fields = ('uid', 'user', 'start_date', 'renewable_date', 'number_of_seats', 'network', 'subscription_plan')

    def get_user(self, obj):
        return UserSerializer(instance=obj.user, context={'network': obj.network, 'user': self.user}).data

    def get_network(self, obj):
        if obj.network:
            return NetworkBaseSerializer(instance=obj.network, context={'network': obj.network, 'user': self.user}).data
        return None

    def get_subscription_plan(self, obj):
        if obj.subscription_template:
            return obj.subscription_template.summarized
        return None
