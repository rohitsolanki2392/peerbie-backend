import json
from datetime import datetime, timedelta

from rest_framework import serializers

from networks.serializers import NetworkBaseSerializer
from payments.models import Transaction, NetworkCurrentPlan, RewardTrigger
from users.serializers import UserSerializer
from api.serializers import BaseSerializer, BaseModelSerializer
from utils.cache.utils import cached
# from networks.models import Member


class TransactionSerializer(serializers.ModelSerializer, BaseSerializer):
    user = serializers.SerializerMethodField()
    network = serializers.SerializerMethodField()
    subscription_plan = serializers.SerializerMethodField()
    state = serializers.CharField(source='get_state_display')
    subscription_stripe_data = serializers.SerializerMethodField()
    action = serializers.CharField(source='action_string')

    class Meta:
        model = Transaction
        fields = ('uid', 'amount', 'user', 'state', 'status',
                  'start_date', 'renewable_date', 'number_of_seats', 'network', 'subscription_plan',
                  'subscription_stripe_data', 'action')

    def get_user(self, obj):
        return UserSerializer(instance=obj.user, network=obj.network, context={'network': obj.network}).data

    def get_network(self, obj):
        if obj.network:
            return NetworkBaseSerializer(instance=obj.network).data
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


class CurrentPlanSerializerForNormalUser(serializers.ModelSerializer, BaseSerializer):
    network = serializers.SerializerMethodField()
    subscription_plan = serializers.SerializerMethodField()
    trial_end = serializers.SerializerMethodField()
    cancel_at = serializers.SerializerMethodField()
    purchased_plan = serializers.SerializerMethodField()
    renewable_date = serializers.SerializerMethodField()
    # subscription_stripe_data = serializers.SerializerMethodField()
    status = serializers.SerializerMethodField()

    class Meta:
        model = NetworkCurrentPlan
        fields = ('uid', 'start_date', 'renewable_date', 'network', 'number_of_seats',
                  'subscription_plan', 'trial_end', 'cancel_at', 'purchased_plan',
                  'status', 'source')

    def get_network(self, obj):
        if obj.network_id:
            return NetworkBaseSerializer(instance=obj.network).data
        return None

    def get_cancel_at(self, obj):
        return obj.cancel_at

    def get_subscription_plan(self, obj):
        if obj.subscription_template:
            return obj.subscription_template.summarized
        return None

    def get_trial_end(self, obj):
        if obj.subscription_template and obj.subscription_template.trial_period == 0:
            return 0
        if obj.trial_end:
            if obj.trial_end > datetime.now():
                return (obj.trial_end - datetime.now()).days
        return 0

    def get_purchased_plan(self, obj):
        return obj.subscription_created_date != obj.termination_request_date

    def get_renewable_date(self, obj):
        return obj.get_renewable_date()

    def get_subscription_stripe_data(self, obj):
        return obj.get_subscription_summarized(update=False, use_cached=True)

    def get_status(self, obj):
        if obj.is_appsumo:
            return 'active'
        data = obj.get_subscription_summarized(update=False, use_cached=True) or {}
        return data.get('status')


class CurrentPlanSerializer(serializers.ModelSerializer, BaseSerializer):
    user = serializers.SerializerMethodField()
    network = serializers.SerializerMethodField()
    subscription_plan = serializers.SerializerMethodField()
    trial_end = serializers.SerializerMethodField()
    subscription_stripe_data = serializers.SerializerMethodField()
    invoice = serializers.SerializerMethodField()
    is_cancelled = serializers.SerializerMethodField()
    canceled_at = serializers.SerializerMethodField()
    cancel_at = serializers.SerializerMethodField()
    renewable_date = serializers.SerializerMethodField()
    cancelled = serializers.SerializerMethodField()
    payment_method = serializers.SerializerMethodField()
    purchased_plan = serializers.SerializerMethodField()
    status = serializers.SerializerMethodField()

    # state = serializers.CharField(source='get_state_display')

    class Meta:
        model = NetworkCurrentPlan
        fields = ('uid', 'user', 'start_date', 'renewable_date', 'number_of_seats', 'network', 'source',
                  'subscription_plan', 'trial_end', 'invoice', 'cancelled', 'canceled_at', 'is_cancelled',
                  'payment_method', 'cancel_at', 'subscription_stripe_data', 'purchased_plan', 'status')

    def get_renewable_date(self, obj):
        return obj.get_renewable_date()

    def get_user(self, obj):
        return UserSerializer(instance=obj.user, network=obj.network, context={'network': obj.network}).data

    def get_network(self, obj):
        if obj.network_id:
            return NetworkBaseSerializer(instance=obj.network).data
        return None

    def get_canceled_at(self, obj):
        if obj.subscription_created_date != obj.termination_request_date:
            return obj.termination_request_date

    def get_cancelled(self, obj):
        if obj.subscription_created_date != obj.termination_request_date:
            return obj.cancelled
        return False

    def get_cancel_at(self, obj):
        return obj.cancel_at

    def get_subscription_plan(self, obj):
        if obj.subscription_template:
            return obj.subscription_template.summarized
        return None

    def get_trial_end(self, obj):
        if obj.subscription_template and obj.subscription_template.trial_period == 0:
            return 0
        if obj.trial_end:
            if obj.trial_end > datetime.now():
                return (obj.trial_end - datetime.now()).days
        return 0

    def get_subscription_stripe_data(self, obj):
        return obj.get_subscription_summarized(update=False, use_cached=True)

    def get_invoice(self, obj):
        return obj.get_invoice(subscription=None, use_cached=True)

    def get_is_cancelled(self, obj):
        if obj.subscription_created_date != obj.termination_request_date:
            return obj.termination_date

    def get_payment_method(self, obj):
        return obj.user.profile.get_stripe_payment_method(update=False)

    def get_purchased_plan(self, obj):
        return obj.subscription_created_date != obj.termination_request_date

    def get_status(self, obj):
        if obj.is_appsumo:
            return 'active'
        data = obj.get_subscription_summarized(update=False, use_cached=True) or {}
        return data.get('status')


class NetworkRewardSerializer(BaseModelSerializer):

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        request_data = kwargs.pop('request_data', {})
        self.filter_by = request_data.get('filter_by', 'Daily')
        self.year = request_data.get('year', None)
        super(NetworkRewardSerializer, self).__init__(*args, **kwargs)

    def _summarized(self, obj):
        data = self._simplified(obj)
        data.update({
            'points': self.get_points(obj),
            'starting_point': self.get_starting_point(obj),
            'current_rank': self.get_current_rank(obj),
            'previous_rank': self.get_previous_rank(obj)
        })
        return data

    @cached(version=4)
    def _simplified(self, obj):
        data = UserSerializer(obj.user, property='simplified').data
        data.update({
            'primary_role': obj.get_primary_role,
            'formatted_role': obj.get_formatted_role,
            'uid': obj.uid
        })
        return data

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


# class NetworkRewardSerializer(serializers.ModelSerializer, BaseSerializer):
#     points = serializers.SerializerMethodField()
#     images = ImageSerializer(source='user.profile.images', many=True, read_only=True)
#     username = serializers.CharField(source='user.username')
#     first_name = serializers.CharField(source='user.first_name')
#     last_name = serializers.CharField(source='user.last_name')
#     user_id = serializers.CharField(source='user.id')
#     name = serializers.CharField(source='user.profile.get_full_name', read_only=True)
#     primary_role = serializers.CharField(source='get_primary_role')
#     formatted_role = serializers.CharField(source='get_formatted_role')
#     starting_point = serializers.SerializerMethodField()
#     current_rank = serializers.SerializerMethodField()
#     previous_rank = serializers.SerializerMethodField()
#
#     def __init__(self, *args, **kwargs):
#         self.network = kwargs.pop('network', None)
#         self.user = kwargs.pop('user', None)
#         request_data = kwargs.pop('request_data', {})
#         self.filter_by = request_data.get('filter_by', 'Daily')
#         self.year = request_data.get('year', None)
#         super(NetworkRewardSerializer, self).__init__(*args, **kwargs)
#
#     class Meta:
#         from networks.models import Member
#         """Defining serializer meta data."""
#         model = Member
#         fields = ['points', 'username', 'first_name', 'last_name', 'user_id', 'formatted_role',
#                   'starting_point', 'name', 'primary_role', 'formatted_role', 'images',
#                   'current_rank', 'previous_rank'
#                   ]
#
#     def get_points(self, obj):
#         starting_point, points = obj.get_points(self.filter_by, self.year)
#         return points
#
#     def get_starting_point(self, obj):
#         starting_point, points = obj.get_points(self.filter_by, self.year)
#         return starting_point
#
#     def get_current_rank(self, obj):
#         return obj.get_current_rank(self.filter_by, self.year)
#
#     def get_previous_rank(self, obj):
#         return obj.get_previous_rank(self.filter_by, self.year)


class RewardTriggerSerializer(serializers.ModelSerializer, BaseSerializer):

    class Meta:
        model = RewardTrigger
        fields = "__all__"


class NetworkMemberRewardSerializer(BaseModelSerializer):

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        request_data = kwargs.pop('request_data', {})
        self.filter_by = request_data.get('filter_by', 'Daily')
        self.year = request_data.get('year', None)
        self.query_set = kwargs.pop('queryset', {})
        try:
            self.query_set = self.query_set.values_list('uid', flat=True)
        except:
            self.query_set = None

        super(NetworkMemberRewardSerializer, self).__init__(*args, **kwargs)

    def _summarized(self, obj):
        data = self._simplified(obj)
        data.update({
            'points': self.get_points(obj),
            'starting_point': self.get_starting_point(obj),
            'current_rank': self.get_current_rank(obj),
            'previous_rank': self.get_previous_rank(obj)
        })
        return data

    @cached(version=4)
    def _simplified(self, obj):
        data = UserSerializer(obj.user, property='simplified').data
        data.update({
            'primary_role': obj.get_primary_role,
            'formatted_role': obj.get_formatted_role,
            'uid': obj.uid
        })
        return data

    def get_points(self, obj):
        starting_point, points = obj.get_points(self.filter_by, self.year)
        return points

    def get_starting_point(self, obj):
        starting_point, points = obj.get_points(self.filter_by, self.year)
        return starting_point

    def get_current_rank(self, obj):
        return obj.get_current_rank(self.filter_by, self.year, self.query_set)

    def get_previous_rank(self, obj):
        return obj.get_previous_rank(self.filter_by, self.year, self.query_set)


class RewardBaseSerializer(BaseModelSerializer):

    def _summarized(self, obj):
        data = self._simplified(obj)
        return data

    def _simplified(self, obj):
        data = {
            'description': obj.description,
            'content_type': obj.content_type.model if obj.content_type else None,
            'content_uid': obj.content_uid,
            'created': obj.created,
            'uid': obj.uid,
            'reward_type': obj.reward_type,
            'reward_value': obj.reward_value
        }
        return data
