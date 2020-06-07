from django.contrib.auth.models import User
from rest_framework import serializers

from network_settings.models import MemberRole, Role
from networks.models import Network, Member, Channel, ChannelMember
from uploads.models import Upload
from users.models import Profile
from users.serializers import ProfileSerializer, UserSerializer


class BaseMemberSerializer(serializers.ModelSerializer):

    formattedRole = serializers.CharField(source='formatted_role')
    memberId = serializers.CharField(source='uid')
    primaryRole = serializers.CharField(source='primary_role')

    class Meta:
        model = Member
        fields = ('formattedRole', 'memberId', 'primaryRole')


class NetworkSerializer(serializers.ModelSerializer):

    class Meta:
        model = Network
        fields = "__all__"


class RoleSerializer(serializers.ModelSerializer):

    info = serializers.SerializerMethodField(method_name='get_info')

    def get_info(self, obj):
        # print(self.context)
        import ipdb;ipdb.set_trace()
        return obj.summarized_for_user(self.context.get('user'))

    class Meta:
        model = Role
        fields = ['info']


# class MemberRoleSerializer(serializers.ModelSerializer):
#
#     role = RoleSerializer()
#
#     class Meta:
#         model = MemberRole
#         fields = ['role']


class MemberSerializer(serializers.ModelSerializer):

    # availabilityStatusChoices = serializers.SerializerMethodField(method_name='availability_status_choices')
    user = UserSerializer(read_only=True)
    myTodoListId = serializers.CharField(source='todolist_id')
    member_role = serializers.SerializerMethodField(method_name='get_member_role')
    favorite_id = serializers.CharField(source='folder_id')
    member_type = serializers.CharField(source='get_type_display')

    class Meta:
        model = Member
        fields = ['uid', 'bio_line', 'formatted_role', 'member_role', 'my_relations',
                  'todolist_id', 'state', 'user', 'myTodoListId',
                  'favorite_id', 'member_type'
                  ]

    def get_member_role(self, obj):
        data = obj.member_role.role.summarized_for_user(obj.user, obj)
        data['info'] = obj.role_details
        return data


class ChannelSerializer(serializers.ModelSerializer):
    class Meta:
        model = Channel
        fields = "__all__"


class ChannelMemberSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChannelMember
        fields = "__all__"
