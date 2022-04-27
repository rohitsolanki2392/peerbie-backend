# from rest_framework import serializers
# from django.db.models import Q
# from folders.models import Folder
# from issues.models import Issue

# from users.serializers import UserSerializer
# from networks.serializers import ChannelSerializer
from api.serializers import BaseModelSerializer

# from notifications.models import UserContentNotification
# from django.contrib.contenttypes.models import ContentType
# from networks.models import UserActivityLog
from utils.cache.utils import cached


class FolderSerializer(BaseModelSerializer):

    def _summarized(self, obj):
        data = self._simplified(obj)
        data.update({
            'issue_status': obj.issue_status,
            'closed_todos': obj.closed_todos,
            'total_count': obj.total_count,
            'open_todos': obj.open_todos,
            'muted': obj.muted,
            'archived': obj.archived

        })
        return data

    @cached(timeout=600)
    def _simplified(self, obj):
        return {'uid': obj.uid,
                'post_count': obj.post_count(self.user, self.member),
                'issue_status': obj.issue_status,
                'closed_todos': obj.closed_todos,
                'total_count': obj.total_count,
                'open_todos': obj.open_todos,
                'muted': obj.muted,
                'archived': obj.archived,
                'last_image': obj.last_content_image,
                'one_off': obj.get_one_off,
                'user': obj.get_user,
                'custom_privacy': obj.formatted_custom_privacy,
                'content_privacy': obj.content_privacy,
                'repeat_cycle': obj.get_repeat_cycle,
                'post_uid': obj.post_uid,
                'privacy': obj.privacy,
                'description': obj.description,
                'network': obj.network_id,
                'name': obj.name,
                'channel': self.get_channel(obj),
                'active_members': obj.active_members,
                'total_members': obj.total_members,
                'product_name': obj.product_name,
                'user_open_todos': obj.user_open_todos,
                'user_total_todos': obj.user_total_todos,
                'collaboration': obj.collaboration,
                'share_url': obj.share_url,
                'follow': obj.follow,
                'visible': obj.visible,
                'status_post': obj.status_post,
                }

    def get_channel(self, obj):
        if obj.channel_id:
            return obj.channel.simplified
        return None


class FolderListSerializer(BaseModelSerializer):

    @cached(timeout=600)
    def _summarized(self, obj):
        data = obj.serialized_data
        data['post_count'] = obj.post_count(self.user, self.member)
        return data
        # data = self._simplified(obj)
        # # data.update({
        # #     'issue_status': obj.issue_status,
        # #     'closed_todos': obj.closed_todos,
        # #     'total_count': obj.total_count,
        # #     'open_todos': obj.open_todos,
        # #     'muted': obj.muted,
        # #     # 'archived': obj.archived

        # # })
        # return data

    @cached(timeout=600)
    def _simplified(self, obj):
        return {'uid': obj.uid,
                'issue_status': obj.issue_status,
                'closed_todos': obj.closed_todos,
                'total_count': obj.total_count,
                'open_todos': obj.open_todos,
                'muted': obj.muted,
                # 'post_count': obj.post_count(self.user, self.member),
                # 'issue_status': obj.issue_status,
                # 'closed_todos': obj.closed_todos,
                # 'total_count': obj.total_count,
                # 'open_todos': obj.open_todos,
                # 'muted': obj.muted,
                # 'archived': obj.archived,
                'last_image': obj.last_content_image,
                'one_off': obj.get_one_off,
                'user': obj.get_user,
                'custom_privacy': obj.formatted_custom_privacy,
                'content_privacy': obj.content_privacy,
                'repeat_cycle': obj.get_repeat_cycle,
                # 'post_uid': obj.post_uid,
                'privacy': obj.privacy,
                'description': obj.description,
                'network': obj.network_id,
                'name': obj.name,
                'channel': self.get_channel(obj),
                # 'active_members': obj.active_members,
                # 'total_members': obj.total_members,
                # 'product_name': obj.product_name,
                'user_open_todos': obj.user_open_todos,
                'user_total_todos': obj.user_total_todos,
                'collaboration': obj.collaboration,
                'share_url': obj.share_url,
                'follow': obj.follow,
                'visible': obj.visible,
                # 'status_post': obj.status_post,
                }


class ToDoListSerializer(BaseModelSerializer):

    @cached(timeout=600)
    def _summarized(self, obj):
        data = obj.serialized_data
        # data['post_count'] = obj.post_count(self.user, self.member)
        data.update(obj.get_counts)
        return data

    @cached(timeout=600)
    def _simplified(self, obj):
        return {'uid': obj.uid,
                # 'issue_status': obj.issue_status,
                'closed_todos': obj.closed_todos,
                'total_count': obj.total_count,
                'open_todos': obj.open_todos,
                'muted': obj.muted,
                # 'post_count': obj.post_count(self.user, self.member),
                # 'issue_status': obj.issue_status,
                # 'closed_todos': obj.closed_todos,
                # 'total_count': obj.total_count,
                # 'open_todos': obj.open_todos,
                # 'muted': obj.muted,
                # 'archived': obj.archived,
                # 'last_image': obj.last_content_image,
                'one_off': obj.get_one_off,
                'user': obj.get_user,
                'custom_privacy': obj.formatted_custom_privacy,
                'content_privacy': obj.content_privacy,
                'repeat_cycle': obj.get_repeat_cycle,
                # 'post_uid': obj.post_uid,
                'privacy': obj.privacy,
                'description': obj.description,
                'network': obj.network_id,
                'name': obj.name,
                'channel': self.get_channel(obj),
                # 'active_members': obj.active_members,
                # 'total_members': obj.total_members,
                # 'product_name': obj.product_name,
                'user_open_todos': obj.user_open_todos,
                'user_total_todos': obj.user_total_todos,
                'collaboration': obj.collaboration,
                'share_url': obj.share_url,
                'follow': obj.follow,
                'visible': obj.visible,
                # 'status_post': obj.status_post,
                }
