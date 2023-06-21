

from datetime import datetime, timedelta

from django.db.models import Q
from django.core.cache import cache

from djangorestframework_camel_case.settings import api_settings
from djangorestframework_camel_case.util import camelize

from networks.models import Member
from posts.models import Post
from posts.serializers import PostSerializer


class FeedGenerator:
    """
    Feed generator
        network: Network object
        team: Channel object
        members: Member queryset
    """
    def __init__(self, network, team=None, members=None) -> None:
        self.network = network
        days = datetime.now() - timedelta(days=20)
        if members:
            self.members = members.only(
                'user__id',  'user__first_name', 'network__uid', 'role_details', 'membership_level',
                'posts_last_seen', 'state', 'member_role', 'member_role__role')
        else:
            self.members = Member.objects.filter(network=network, state=1, user__last_login__gte=days).select_related(
                'network', 'user', 'member_role', 'member_role__role').only(
                'user__id',  'user__first_name', 'network__uid', 'role_details', 'membership_level',
                'posts_last_seen', 'state', 'member_role', 'member_role__role')
        self.team = team


    def generate(self):
        """Generate post feeds for the given network for the active members"""
        base_queryset = Post.current_posts.filter(network=self.network, collection_post=False)
        base_queryset = base_queryset.filter(Q(state=Post.States.ACTIVE.value) | Q(state=Post.States.SOLD.value))

        if len(self.members):
            print(f"Generate feed for network {self.network.name}")
        else:
            return 

        for member in self.members:
            print (f"Cache posts for member {member.user.first_name}")
            queryset = base_queryset.filter(visible_users__id=member.user.id)
            if member.member_role_id and member.member_role.role.slug == 'external':
                queryset = queryset.exclude(welcome_post=True)

            post_count = queryset.distinct().count()
            print(post_count)
            if post_count:
                queryset = queryset.select_related('network', 'channel', 'folder')
                queryset = queryset.with_pinned_post(self.network.uid).filter(
                    visible_users__id=member.user.id).annotate_for_user(member.user).order_by('-pinned', '-modified').distinct()
                queryset = queryset[:20]

                serialized_posts = PostSerializer(queryset, many=True, user=member.user, member=member,
                    network=self.network).data
                serialized_posts = camelize(serialized_posts)
                post_data = {"count": post_count, "data": serialized_posts}
                key = f"N:{self.network.uid}-M:{member.uid}-POSTS"
                cache.set(key, post_data, timeout=82800) # cache for 23 hrs
            