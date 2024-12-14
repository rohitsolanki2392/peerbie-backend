from relationships.models import Relationship
from utils.cache.utils import cached
from api.serializers import BaseModelSerializer
from networks.serializers import MemberListSerializer
from users.serializers import UserSerializer


class RelationshipSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        user = obj.to_user
        if self.reverse_user:
            user = obj.from_user
        data = {
            "uid": obj.uid,
            "to_user": UserSerializer(
                user, network=obj.network, user=user
            ).data,
        }
        if self.member:
            data = MemberListSerializer(instance=self.member, user=self.user).data
            data["my_relations"] = self.get_my_relations(obj)
        return data

    @cached(timeout=600)
    def _simplified(self, obj):
        return self._summarized(obj)

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop("network", None)
        self.user = kwargs.pop("user", None)
        self.request = kwargs.pop("request", None)
        self.member = None
        self.reverse_user = (
            True
            if self.request
            and "/relationships/followers/" in self.request.get_full_path()
            else False
        )
        super(RelationshipSerializer, self).__init__(*args, **kwargs)

    def to_representation(self, instance):
        from networks.models import Member

        if self.reverse_user:
            self.user = instance.from_user
        else:
            self.user = instance.to_user
        if self.network:
            self.member = Member.objects.filter(
                network_id=self.network, user=self.user
            ).first()

        return super().to_representation(instance)

    def get_my_relations(self, obj):
        from relationships.models import RelationshipStatus

        return {
            "following": True if obj.follow else False,
            "followed": True
            if Relationship.objects.filter(
                status=RelationshipStatus.objects.following(),
                from_user=obj.to_user,
                to_user=obj.from_user,
                follow=True,
            ).exists()
            else False,
        }
