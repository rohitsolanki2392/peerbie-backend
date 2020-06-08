# from django.contrib.auth.models import User
from rest_framework import serializers

from network_settings.models import Role
from networks.models import Network, Member, Channel, ChannelMember
# from uploads.models import Upload
# from users.models import Profile
from users.serializers import UserSerializer


class NetworkSerializer(serializers.ModelSerializer):

    class Meta:
        model = Network
        fields = "__all__"


class RoleSerializer(serializers.ModelSerializer):

    info = serializers.SerializerMethodField(method_name='get_info')

    def get_info(self, obj):
        # print(self.context)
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


class MemberListSerializer(serializers.ModelSerializer):

    favorite_id = serializers.CharField(source='folder_id')
    role_slug = serializers.CharField(source='member_role.role.slug')
    member_type = serializers.CharField(source='get_type_display')
    role = serializers.CharField(source='member_role.role.name')
    my_todo_list_id = serializers.CharField(source='todolist_id')
    validation_method = serializers.CharField(source='member_role.role.validation_method')
    network = serializers.JSONField(source='get_network_details')

    class Meta:
        model = Member
        fields = ('favorite_id', 'bio_line', 'uid', 'activity_notification_count',
                  'role_slug', 'member_type', 'visibility', 'state', 'role',
                  'my_todo_list_id', 'account_notification_count', 'availability_status',
                  'validation_method', 'network',)


class MemberSerializer(serializers.ModelSerializer):

    # availabilityStatusChoices = serializers.SerializerMethodField(method_name='availability_status_choices')
    user = UserSerializer(read_only=True)
    my_todo_list_id = serializers.CharField(source='todolist_id')
    member_role = serializers.SerializerMethodField(method_name='get_member_role')
    favorite_id = serializers.CharField(source='folder_id')
    member_type = serializers.CharField(source='get_type_display')

    class Meta:
        model = Member
        fields = ['uid', 'bio_line', 'formatted_role', 'member_role', 'my_relations',
                  'todolist_id', 'state', 'user', 'my_todo_list_id',
                  'favorite_id', 'member_type', 'availability_status', 'verification_email',
                  'validated', 'visibility', 'joined', 'posts_last_seen'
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
