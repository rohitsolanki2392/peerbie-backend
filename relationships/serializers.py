from rest_framework import serializers

from relationships.models import Relationship
from users.serializers import UserSerializer


class RelationshipSerializer(serializers.ModelSerializer):

    favorite_id = serializers.SerializerMethodField()
    bio_line = serializers.SerializerMethodField()
    formatted_role = serializers.SerializerMethodField()
    member_role = serializers.SerializerMethodField()
    member_type = serializers.SerializerMethodField()
    role_slug = serializers.SerializerMethodField()
    visibility = serializers.SerializerMethodField()
    state = serializers.SerializerMethodField()
    role = serializers.SerializerMethodField()
    my_todo_list_id = serializers.SerializerMethodField()
    account_notification_count = serializers.SerializerMethodField()
    availability_status = serializers.SerializerMethodField()
    validation_method = serializers.SerializerMethodField()
    network = serializers.SerializerMethodField()
    user = serializers.SerializerMethodField()
    my_relations = serializers.SerializerMethodField()

    class Meta:
        model = Relationship
        fields = ('favorite_id', 'bio_line', 'uid', 'formatted_role', 'member_role',
                  'role_slug', 'member_type', 'visibility', 'state', 'role',
                  'my_todo_list_id', 'account_notification_count', 'availability_status',
                  'validation_method', 'network', 'user',
                  'my_relations'
                  )

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        self.request = kwargs.pop('request', None)
        self.member = None
        self.reverse_user = True if self.request and "/relationships/followers/" in \
            self.request.get_full_path() else False
        self.reverse_user = kwargs.pop('reverse_user', False)

        super(RelationshipSerializer, self).__init__(*args, **kwargs)

    def to_representation(self, instance):
        from networks.models import Member
        if self.reverse_user:
            self.user = instance.from_user
        else:
            self.user = instance.to_user
        if self.network:
            self.member = Member.objects.filter(network_id=self.network, user=self.user).first()

        return super().to_representation(instance)

    def get_my_relations(self, obj):
        from relationships.models import RelationshipStatus
        return {
            'following' : True if obj.follow else False,
            'followed': True if Relationship.objects.filter(status=RelationshipStatus.objects.following(),
                                                            from_user=obj.to_user, to_user=obj.from_user,
                                                            follow=True).exists() else False
                }

    def get_user(self, obj):
        from users.serializers import SimplifiedUserSerializer
        return SimplifiedUserSerializer(instance=self.user).data

    def get_favorite_id(self, obj):
        if self.member:
            return self.member.folder_id

    def get_network(self, obj):
        if self.member:
            return self.member.get_network_details

    def get_bio_line(self, obj):
        if self.member:
            return self.member.bio_line

    def get_formatted_role(self, obj):
        if self.member:
            return self.member.formatted_role

    def get_member_role(self, obj):
        data  = {}
        if self.member:
            if self.member.member_role:
                data = self.member.member_role.role.summarized_for_user(self.member.user, self.member)
            data['info'] = self.member.role_details
        return data

    def get_member_type(self, obj):
        if self.member:
            return self.member.get_type_display()

    def get_visibility(self, obj):
        if self.member:
            return self.member.visibility

    def get_state(self, obj):
        if self.member:
            return self.member.state

    def get_my_todo_list_id(self, obj):
        if self.member:
            return self.member.todolist_id

    def get_account_notification_count(self, obj):
        if self.member:
            return self.member.account_notification_count

    def get_availability_status(self, obj):
        if self.member:
            return self.member.availability_status

    def get_role_slug(self, obj):
        if self.member:
            return self.member.member_role.role.slug if (self.member.member_role and self.member.member_role.role) else None

    def get_role(self, obj):
        if self.member:
            return self.member.role.name if self.member.role else None

    def get_validation_method(self, obj):
        if self.member:
            return self.member.role.validation_method if self.member.role else None

