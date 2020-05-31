from rest_framework import serializers
from networks.models import Network, Member, Channel, ChannelMember


class NetworkSerializer(serializers.ModelSerializer):

    class Meta:
        model = Network
        fields = "__all__"


class MemberSerializer(serializers.ModelSerializer):

    class Meta:
        model = Member
        fields = "__all__"


class ChannelSerializer(serializers.ModelSerializer):
    class Meta:
        model = Channel
        fields = "__all__"


class ChannelMemberSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChannelMember
        fields = "__all__"
