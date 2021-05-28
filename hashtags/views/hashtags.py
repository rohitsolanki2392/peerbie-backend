import logging

from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils.translation import ugettext as _

from api.exceptions import ErrorPermissions, ErrorBadRequest
from api.views import BaseView
from generic.serializers import CommentSerializer
from issues.serializers import ToDoSerializer, IssueSerializer, CustomerSerializer
from utils.helpers import get_privacy_filtered_results

from ..models import HashTag
from posts.serializers import PostSerializer
from ..serializers import HashTagSerializer
from networks.models import Network, Member
loger = logging.getLogger('commands')


class HashTagListView(BaseView):
    """
    Lists all the folders.

    url: alpha/hashtags/

    """

    serializer_class = HashTagSerializer

    def get(self, request):

        queryset = HashTag.objects.all()
        network = request.GET.get('network', None)
        query = request.GET.get('query', None)
        if network:
            network = get_object_or_404(Network, pk=network)
            queryset = queryset.filter(network=network)
        if query:
            queryset = queryset.filter(name__icontains=query)
        return self.paginate(queryset)


class HashTagDetailView(HashTagListView):
    """
    Provides the detail of hashtag.

    url: alpha/hashtags/<hashtag_id>/

    """

    serializer_class = PostSerializer

    def get(self, request, hashtag_id):
        hashtag = get_object_or_404(HashTag, pk=hashtag_id)
        network = hashtag.network or self.network
        queryset = hashtag.get_posts
        member = Member.objects.filter(network=self.network, user=self.user).first()
        if not member:
            raise ErrorPermissions()

        if network:
            queryset = queryset.filter(network=network)
        queryset = get_privacy_filtered_results(
            member=member, queryset=queryset,
            user=self.user, channel_uid=None)
        queryset = queryset.annotate_for_user(self.user)

        return self.paginate(queryset)


class HashTagContentsView(HashTagListView):
    """
    Lists all the contents associated with the folder.
    url: alpha/hashtags/<hashtag_id>/<contents>/
    """

    def set_serializer(self, contents):
        self.serializer_class = None
        if contents == "posts":
            self.serializer_class = PostSerializer
        elif contents == "comments":
            self.serializer_class = CommentSerializer
        elif contents == "issues":
            self.serializer_class = IssueSerializer
        elif contents == "todos":
            self.serializer_class = ToDoSerializer
        elif contents == "customers":
            self.serializer_class = CustomerSerializer
        return self.serializer_class

    def get(self, request, hashtag_id, contents):
        self.set_serializer(contents)
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        if contents not in ["posts", "comments", "issues", "todos", "customers"]:
            raise Http404
        if not self.network:
            raise ErrorBadRequest(_("Invalid network"))

        member = Member.objects.filter(network=self.network, user=self.user).first()
        hashtag = get_object_or_404(HashTag, pk=hashtag_id)
        queryset = []
        if contents == "posts":
            queryset = get_privacy_filtered_results(
                member=member, queryset=hashtag.get_posts,
                user=self.user, channel_uid=None)
        elif contents == "comments":
            queryset = hashtag.get_comments
            from posts.models import Post
            from issues.models import Issue
            posts = Post.objects.filter(uid__in=queryset.values_list('content_uid', flat=True))
            issues = Issue.objects.filter(uid__in=queryset.values_list('content_uid', flat=True))
            listable_posts_qs = list(get_privacy_filtered_results(
                member=member, queryset=posts, user=self.user, channel_uid=None
            ).values_list('uid', flat=True))
            listable_issues_qs = list(get_privacy_filtered_results(
                member=member, queryset=issues, user=self.user, channel_uid=None
            ).values_list('uid', flat=True))

            queryset = queryset.filter(content_uid__in=listable_posts_qs + listable_issues_qs)

        elif contents == "issues":
            queryset = get_privacy_filtered_results(
                member=member, queryset=hashtag.get_issues,
                user=self.user, channel_uid=None)
        elif contents == "todos":
            queryset = get_privacy_filtered_results(
                member=member, queryset=hashtag.get_todos,
                user=self.user, channel_uid=None)
        elif contents == "customers":
            queryset = get_privacy_filtered_results(
                member=member, queryset=hashtag.get_customers,
                user=self.user, channel_uid=None)
        return self.paginate(queryset)
