import json
from datetime import datetime

from rest_framework import serializers

from networks.serializers import NetworkBaseSerializer
from payments.models import Transaction, UsersCurrentPlan, Reward, PointTotal
from users.serializers import UserSerializer, ImageSerializer


class TransactionSerializer(serializers.ModelSerializer):
    user = serializers.SerializerMethodField()
    network = serializers.SerializerMethodField()
    subscription_plan = serializers.SerializerMethodField()
    state = serializers.CharField(source='get_state_display')
    subscription_stripe_data = serializers.SerializerMethodField()
    action = serializers.CharField(source='action_string')

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(TransactionSerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = Transaction
        fields = ('uid', 'amount', 'user', 'state', 'status',
                  'start_date', 'renewable_date', 'number_of_seats', 'network', 'subscription_plan',
                  'subscription_stripe_data', 'action')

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

    def get_subscription_stripe_data(self, obj):
        try:
            return json.loads(obj.stripe_response_details)
        except Exception:
            return obj.stripe_response_details


class CurrentPlanSerializerForNormalUser(serializers.ModelSerializer):
    network = serializers.SerializerMethodField()
    subscription_plan = serializers.SerializerMethodField()
    trial_end = serializers.SerializerMethodField()
    cancel_at = serializers.SerializerMethodField()

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(CurrentPlanSerializerForNormalUser, self).__init__(*args, **kwargs)

    class Meta:
        model = UsersCurrentPlan
        fields = ('uid', 'start_date', 'renewable_date', 'network', 'number_of_seats',
                  'subscription_plan', 'trial_end', 'cancel_at')

    def get_network(self, obj):
        if obj.network:
            return NetworkBaseSerializer(instance=obj.network, context={'network': obj.network, 'user': self.user}).data
        return None

    def get_cancel_at(self, obj):
        return obj.termination_date

    def get_subscription_plan(self, obj):
        if obj.subscription_template:
            return obj.subscription_template.summarized
        return None

    def get_trial_end(self, obj):
        if obj.trial_end:
            if obj.trial_end > datetime.now():
                return (obj.trial_end - datetime.now()).days
        return 'Trial Over'


class CurrentPlanSerializer(serializers.ModelSerializer):
    user = serializers.SerializerMethodField()
    network = serializers.SerializerMethodField()
    subscription_plan = serializers.SerializerMethodField()
    trial_end = serializers.SerializerMethodField()
    subscription_stripe_data = serializers.SerializerMethodField()
    invoice = serializers.SerializerMethodField()
    is_cancelled = serializers.SerializerMethodField()
    canceled_at = serializers.SerializerMethodField()
    cancel_at = serializers.SerializerMethodField()
    cancelled = serializers.SerializerMethodField()
    payment_method = serializers.SerializerMethodField()
    purchased_plan = serializers.SerializerMethodField()

    # state = serializers.CharField(source='get_state_display')

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(CurrentPlanSerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = UsersCurrentPlan
        fields = ('uid', 'user', 'start_date', 'renewable_date', 'number_of_seats', 'network',
                  'subscription_plan', 'trial_end', 'invoice', 'cancelled', 'canceled_at', 'is_cancelled',
                  'payment_method', 'cancel_at', 'subscription_stripe_data', 'purchased_plan')

    def get_user(self, obj):
        return UserSerializer(instance=obj.user, context={'network': obj.network, 'user': self.user}).data

    def get_network(self, obj):
        if obj.network:
            return NetworkBaseSerializer(instance=obj.network, context={'network': obj.network, 'user': self.user}).data
        return None

    def get_canceled_at(self, obj):
        if obj.subscription_created_date != obj.termination_request_date:
            return obj.termination_request_date

    def get_cancelled(self, obj):
        if obj.subscription_created_date != obj.termination_request_date:
            return obj.cancelled
        return False

    def get_cancel_at(self, obj):
        if obj.subscription_created_date != obj.termination_request_date:
            return obj.termination_date

    def get_subscription_plan(self, obj):
        if obj.subscription_template:
            return obj.subscription_template.summarized
        return None

    def get_trial_end(self, obj):
        if obj.trial_end:
            if obj.trial_end > datetime.now():
                return (obj.trial_end - datetime.now()).days
        return 'Trial Over'

    def get_subscription_stripe_data(self, obj):
        subscription_id = obj.stripe_subscription_id or obj.cancelled_stripe_subscription_id
        return obj.get_subscription_summarized(update=True, subscription_id=subscription_id)

    def get_invoice(self, obj):
        return obj.get_invoice()

    def get_is_cancelled(self, obj):
        if obj.subscription_created_date != obj.termination_request_date:
            return obj.termination_date

    def get_payment_method(self, obj):
        return obj.user.profile.get_stripe_payment_method()

    def get_purchased_plan(self, obj):
        return obj.subscription_created_date != obj.termination_request_date


class NetworkRewardSerializer(serializers.ModelSerializer):
    points = serializers.SerializerMethodField()
    images = ImageSerializer(source='user.profile.images', many=True, read_only=True)
    username = serializers.CharField(source='user.username')
    first_name = serializers.CharField(source='user.first_name')
    last_name = serializers.CharField(source='user.last_name')
    user_id = serializers.CharField(source='user.id')
    name = serializers.CharField(source='user.profile.get_full_name', read_only=True)
    primary_role = serializers.CharField(source='get_primary_role')
    formatted_role = serializers.CharField(source='get_formatted_role')
    starting_point = serializers.SerializerMethodField()
    current_rank = serializers.SerializerMethodField()
    previous_rank = serializers.SerializerMethodField()

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        request_data = kwargs.pop('request_data', {})
        self.filter_by = request_data.get('filter_by', None)
        self.year = request_data.get('year', None)
        super(NetworkRewardSerializer, self).__init__(*args, **kwargs)

    class Meta:
        from networks.models import Member
        """Defining serializer meta data."""
        model = Member
        fields = ['points', 'username', 'first_name', 'last_name', 'user_id', 'formatted_role',
                  'starting_point', 'name', 'primary_role', 'formatted_role', 'images',
                  'current_rank', 'previous_rank'
                  ]

    def get_points(self, obj):
        starting_point, points = obj.get_points(self.filter_by, self.year)
        return points

    def get_starting_point(self, obj):
        starting_point, points = obj.get_points(self.filter_by, self.year)
        return starting_point

    def get_current_rank(self, obj):
        return obj.get_current_rank(self.filter_by, self.year)

    def get_previous_rank(self, obj):
        return obj.get_previous_rank(self.filter_by, self.year)
