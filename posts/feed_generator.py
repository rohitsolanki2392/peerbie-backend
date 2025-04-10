from datetime import datetime, timedelta

# from django.db.models import Q
# from django.core.cache import cache

# from djangorestframework_camel_case.settings import api_settings
# from djangorestframework_camel_case.util import camelize

from networks.models import Member
from networks.tasks import refresh_post_feed_cache_task, refresh_project_feed_cache_task, refresh_todo_feed_cache_task

# from posts.models import Post
# from posts.serializers import PostSerializer


class FeedGenerator:
    """
    Feed generator
        network: Network object
        team: Channel object
        members: Member queryset
    """

    def __init__(self, network, team=None, members=None) -> None:
        self.network = network
        days = datetime.now() - timedelta(days=40)
        # if members:
        #     self.members = members.only('uid', 'user__first_name')
        # else:
        self.members = Member.objects.filter(
            network=network, state=1, user__last_login__gte=days
        ).values_list('uid', flat=True)  
        self.team = team

    def generate(self):
        """Generate post feeds for the given network for the active members"""

        if len(self.members):
            print(f"Generate feed for network {self.network.name}")
        else:
            return
        network_id = str(self.network.uid)
        for member_uid in self.members:
            # print(f"Cache posts for member {member.user.first_name}")
            refresh_post_feed_cache_task.delay(network_id, str(member_uid))
            # refresh_project_feed_cache_task.delay(str(self.network.uid), str(member.uid))
            # refresh_todo_feed_cache_task.delay(str(self.network.uid), str(member.uid))
