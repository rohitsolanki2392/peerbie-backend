from utils.cache.utils import cached
from api.serializers import BaseModelSerializer


class HashTagSerializer(BaseModelSerializer):

    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            'uid': obj.uid,
            'name': obj.name,
            'network': obj.network_id
        }
        return data

    @cached(timeout=600)
    def _simplified(self, obj):
        return self._summarized(obj)
