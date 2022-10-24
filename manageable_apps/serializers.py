from utils.cache.utils import cached
from api.serializers import BaseModelSerializer
from users.serializers import UserSerializer


class ManagementSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            "uid": obj.uid,
            "user": self.get_user(obj),
            "network": obj.network_id,
            "share_url": obj.share_url,
            "title": obj.title,
            "description": obj.description,
            "custom_privacy": obj.formatted_custom_privacy,
            "content_privacy": obj.content_privacy,
            "created": obj.created,
        }
        return data

    @cached(timeout=600)
    def _simplified(self, obj):
        return self._summarized(obj)

    @cached
    def get_user(self, obj):
        return UserSerializer(obj.user, network=self.network, user=obj.user).data


class AppSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            "uid": obj.uid,
            "user": self.get_user(obj),
            "network": obj.network_id,
            "share_url": obj.share_url,
            "title": obj.title,
            "description": obj.description,
            "columns": obj.columns,
            "created": obj.created,
        }
        return data

    @cached(timeout=600)
    def _simplified(self, obj):
        return self._summarized(obj)

    @cached
    def get_user(self, obj):
        return UserSerializer(obj.user, network=self.network, user=obj.user).data


class TableItemSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            "uid": obj.uid,
            "user": self.get_user(obj),
            "network": obj.network_id,
            "share_url": obj.share_url,
            "title": obj.title,
            "description": obj.description,
            "created": obj.created,
            "data": obj.data
        }
        return data

    @cached(timeout=600)
    def _simplified(self, obj):
        return self._summarized(obj)

    @cached
    def get_user(self, obj):
        return UserSerializer(obj.user, network=self.network, user=obj.user).data
