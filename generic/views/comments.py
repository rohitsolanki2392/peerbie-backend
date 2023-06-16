import requests
# import ast
# import json
import coreapi
import coreschema
from rest_framework.schemas import ManualSchema

from urllib.parse import urlparse
from bs4 import BeautifulSoup
from django.utils.translation import ugettext as _
from datetime import datetime

from django.contrib.contenttypes.models import ContentType
from django.shortcuts import get_object_or_404
from django.core.cache import cache

# from api.decorators import credentials_required
from utils.helpers import validate_assign_reward
from .generic import GenericForUserListView, GenericDetailView,\
    GenericForContentListView

from ..models import Comment, CommentAttachment
from api.exceptions import ErrorPermissions, ErrorBadRequest, ErrorCredentials
from rest_framework.response import Response
from rest_framework import status

from api.views import BaseView
from users.serializers import UserSerializer
# from events.models import Event

from django.contrib.auth.models import User
from posts.models import Post
from hashtags.models import HashTag
from issues.models import Issue, Customer, ToDo


# from questions.models import Question
from uploads.models import GalleryItem, Gallery, Upload
from networks.models import Member
from network_settings.models import Location
from generic.serializers import CommentSerializer
# from generic.tasks import create_multiple_comments

from notifications.models import InAppNotificationType


class CommentForUserListView(GenericForUserListView):

    """
    Lists all the comments for the user.
    Note: Parameters for POST:
    parent- uid of comment to which reply is posted.
    attachmentType- type of attachment to the comment. Choices are, location|pdf|photo|member|url
    if attachmentType is location send as attachmentType=location, location=uid of location

    GET returns, the childrenCount, number of replies for the comment and children, list of all r
    eplies for the comment.

    url: alpha/users/username/comments/

    """
    __generic_class__ = Comment
    serializer_class = CommentSerializer

    def get_preview(self, url):
        image = None

        html = requests.get(url).text
        soup = BeautifulSoup(html)

        if soup.head:
            title = soup.head.find('title')
        else:
            title = soup.find('title')
        if title:
            title = title.get_text().strip()
        description = soup.find('meta', attrs={'name': 'og:description'}) or \
            soup.find('meta', attrs={'property': 'description'}) or \
            soup.find('meta', attrs={'name': 'description'})
        if description is not None:
            description = description.attrs.get('content')
        else:
            description = ''
            for line in soup.body.findAll('p'):
                if len(line.text) > 25 and len(description) < 500:
                    description += line.get_text()

        img_list = soup.findAll('meta', {"property": 'og:image'})
        for og_image in img_list:
            if not og_image.get('content'):
                continue
            image = og_image['content']
        if image is None:
            for i in soup.body.findAll(lambda tag: tag.name in ['img']):
                if i.attrs.get('src', '').startswith('http') and not image:
                    image = i.attrs.get('src')
        parsed_uri = urlparse(url)
        domain = '{uri.scheme}://{uri.netloc}/'.format(uri=parsed_uri)
        return {'title': title, 'description': description, 'image': image,
                'source': domain}

    def clean_url(self, url):
        if url:
            if not url.startswith('http'):
                url = 'https://' + url
            try:
                ret = requests.get(url)
            except:
                raise ErrorBadRequest(_("'%s' is not a valid url") % url)
            # if ret.status_code != 200:
            #     raise ErrorBadRequest(_("'%s' is not a valid url") % url)
        return url

    def save_images(self, instance):
        "This method needs to be called after the instance has been saved"
        try:
            images = self.data.getlist('images')
        except:
            images = self.data['images']
        # remove duplication without altering order
        images = [x for i, x in enumerate(images) if x not in images[i + 1:]]
        # If there's nothing to do, ignore
        if not images:
            return

        if len(images) == 1 and ',' in images[0]:
            images = images[0].split(',')
        CommentAttachment.objects.filter(comment=instance).delete()
        content_type = ContentType.objects.get_for_model(instance)
        gallery, created = Gallery.objects.get_or_create(content_type=content_type,
                                                         content_uid=instance.uid)

        for id in images:
            upload = Upload.objects.filter(uid=id)
            if upload.count() == 1:
                upload = Upload.objects.filter(uid=id)[0]
            else:
                if upload.filter(owner=instance.user).exists():
                    upload = upload.filter(owner=instance.user)
                if not upload:
                    return
                upload = upload[0]
            photo = CommentAttachment(comment=instance, upload=upload)
            photo.type = CommentAttachment.AttachmentTypes.PHOTO.value
            photo.save()
            if not GalleryItem.objects.filter(gallery__content_uid=instance.content_uid,
                                              image__uid=upload.uid,
                                              image__owner=instance.user).exists():
                gallery_item = GalleryItem(gallery=gallery, image=upload)
                gallery_item.save()

    def save_url(self, instance):
        CommentAttachment.objects.filter(comment=instance).delete()
        url = self.clean_url(self.data.get('url'))
        attachment = CommentAttachment(comment=instance)
        attachment.url = url
        attachment.type = CommentAttachment.AttachmentTypes.URL.value
        attachment.preview = self.get_preview(url)
        attachment.save()

    def save_location(self, instance):

        location = self.data.get('location')
        if location:
            if not Location.objects.filter(uid=location).first():
                raise ErrorBadRequest(_("'%s' is not a valid location") % location)
            else:
                CommentAttachment.objects.filter(comment=instance).delete()
                attachment = CommentAttachment(comment=instance)
                attachment.location = Location.objects.get(uid=location)
                attachment.type = CommentAttachment.AttachmentTypes.LOCATION.value
                attachment.save()

                network = instance.content.network
                if network and (not network.static_locations) and \
                        attachment.location not in network.locations.all():
                    network.locations.add(attachment.location)
                    network.save()

    def save_member(self, instance):

        CommentAttachment.objects.filter(comment=instance).delete()
        member = self.data.get('member')
        if member and not Member.objects.filter(uid=member).first():
            raise ErrorBadRequest(_("'%s' is not a valid member uid") % member)
        attachment = CommentAttachment(comment=instance)
        attachment.member = Member.objects.get(uid=member)
        attachment.type = CommentAttachment.AttachmentTypes.MEMBER.value
        attachment.save()

    def save_attachment(self, instance, attachment_type):
        "This method needs to be called after the instance has been saved"
        try:
            attachments = self.data.getlist(attachment_type)
        except:
            attachments = self.data[attachment_type]
        # remove duplication without altering order
        attachments = [x for i, x in enumerate(
            attachments) if x not in attachments[i + 1:]]
        # If there's nothing to do, ignore
        if not attachments:
            return
        CommentAttachment.objects.filter(comment=instance).delete()

        for id in attachments:
            upload = Upload.objects.filter(uid=id)
            if upload.exists():
                upload = Upload.objects.filter(uid=id)[0]
            else:
                if upload.filter(owner=instance.user).exists():
                    upload = upload.filter(owner=instance.user)
                upload = upload[0]
            attachment = CommentAttachment(comment=instance, upload=upload)
            attachment.type = CommentAttachment.AttachmentTypes.from_slug(
                attachment_type)
            attachment.save()

    def create_hook(self, obj):
        "Log a comment made by a user"
        from posts.models import Post
        # from payments.models import RewardTrigger, Reward
        # self.data = self.request.POST.copy()
        parent = self.data.get('parent', None)
        if parent:
            parent = Comment.objects.filter(uid=parent).first()
            if parent and str(parent.uid) != str(obj.uid):
                obj.parent = parent
                obj.save()
                parent.save()
                parent.delete_from_cache()

        if 'hashtags' in self.data:
            for hashtag in self.data['hashtags'].split(','):
                if hashtag.strip():
                    hashtag = HashTag.objects.get_or_create(name=hashtag.strip(),
                                                            network=obj.content.network)[0]
                    if hashtag not in obj.tags.all():
                        obj.tags.add(hashtag)
        if 'mentioned_users' in self.data:
            for mentioned_user in self.data.get('mentioned_users').split(','):
                mentioned_user = mentioned_user.strip()
                if mentioned_user and User.objects.filter(profile__uid=mentioned_user).exists():
                    user = User.objects.get(profile__uid=mentioned_user)
                    if user not in obj.mentioned_users.all():
                        obj.mentioned_users.add(user)
        attachment_type = self.data.get('attachment_type', None)
        if attachment_type:
            if CommentAttachment.AttachmentTypes.from_slug(attachment_type) == \
                    CommentAttachment.AttachmentTypes.PHOTO.value:
                self.save_images(obj)
            elif CommentAttachment.AttachmentTypes.from_slug(attachment_type) == \
                    CommentAttachment.AttachmentTypes.URL.value:
                self.save_url(obj)
            elif CommentAttachment.AttachmentTypes.from_slug(attachment_type) == \
                    CommentAttachment.AttachmentTypes.LOCATION.value:
                self.save_location(obj)
            elif CommentAttachment.AttachmentTypes.from_slug(attachment_type) == \
                    CommentAttachment.AttachmentTypes.MEMBER.value:
                self.save_member(obj)
            else:
                self.save_attachment(obj, attachment_type)

        credit = None
        inappnotification_type = None
        # slug = 'comment'
        if isinstance(obj.content, Post):
            inappnotification_type = InAppNotificationType.objects.get(slug='post-comment')
            post = obj.post
            if post:
                post.last_comment = obj
                # if not post.summarized:
                #     post.summarized = post.get_serialized_data
                # post.summarized['last_comments'] = CommentSerializer(instance=obj).data
                # post.summarized['comment_count'] = post.comments.count()
                # post.modified = post.modified
                post.update_related_counts
                post.save()
                post.delete_from_cache()

            cache_key = "posts:Post:%s:get_last_comments" % post.uid
            cache.delete(cache_key)
        try:
            obj.content.delete_from_cache()
        except:
            pass
        if isinstance(obj.content, Issue):
            inappnotification_type = InAppNotificationType.objects.get(slug='issue-comment')
        elif isinstance(obj.content, Customer):
            inappnotification_type = InAppNotificationType.objects.get(slug='customer-comment')
        if inappnotification_type:
            obj.create_inappnotifications(user=self.user,
                                          inappnotification_type=inappnotification_type)

        if obj.mentioned_users.exists():
            inappnotification_type = InAppNotificationType.objects.get(slug='comment-mention')
            obj.create_inappnotifications(user=self.user,
                                          inappnotification_type=inappnotification_type)
        if obj.get_parent():
            parent = obj.get_parent()
            parent.delete_from_cache()
            parent.modified = datetime.now()
            parent.save()
            # if obj.mentioned_users.all().count() > 1:
            inappnotification_type = InAppNotificationType.objects.get(slug='comment-reply')
            obj.create_inappnotifications(user=self.user,
                                          inappnotification_type=inappnotification_type)
        network_id = obj.content.network.uid if obj.content.network else None
        credit = validate_assign_reward.delay(instance_id=obj.uid, instance_type='Comment',
                                              user_id=self.user.id, network_id=network_id)
        # network = obj.content.network
        # if network and network.points_earning:
        #     member = Member.objects.filter(network=network, user=self.user).first()
        #     reward_trigger = network.reward_trigger.filter(slug=slug).first()
        #     if reward_trigger:
        #     # if RewardTrigger.objects.filter(slug=slug, context=RewardTrigger.Contexts.NETWORK.value,
        #     #                                 context_uid=str(network.uid)).exists():
        #     #     reward_trigger = RewardTrigger.objects.filter(slug=slug,
        #     #                                                   context=RewardTrigger.Contexts.NETWORK.value,
        #     #                                                   context_uid=str(network.uid)).first()
        #         credit = Reward.assign_to_user(user=self.user, context=RewardTrigger.Contexts.NETWORK.value,
        #                                        reward_trigger=reward_trigger,network=network, instance=obj,
        #                                        condition_table=obj, member=member)
        # else:
        #     if RewardTrigger.objects.filter(slug=slug,
        #                                     context=RewardTrigger.Contexts.SYSTEM.value).exists():
        #         reward_trigger = RewardTrigger.objects.filter(
        #             slug=slug, context=RewardTrigger.Contexts.SYSTEM.value).first()
        #         credit = Reward.assign_to_user(user=self.user, reward_trigger=reward_trigger,
        #                                        condition_table=obj, network=network, instance=obj)
        return credit


class CommentDetailView(GenericDetailView, CommentForUserListView):
    """
    Get or delete comment object
    url: alpha/users/username/comments/<comment-uid>/
    Parameters: username and apiKey

    """
    __generic_class__ = Comment
    serializer_class = CommentSerializer

    def put(self, request, username, pk):
        """Deletes the generic object."""

        # make sure the user can only operate on he's own items
        if not self.user.profile.uid == username:
            raise ErrorPermissions()

        # fetch the item and delete it
        gen = get_object_or_404(self.generic_class, pk=pk)
        text = self.data.get('text', None)
        if text and len(text) < 4096:
            gen.text = text

        parent = self.data.get('parent', None)
        if parent:
            parent = Comment.objects.filter(uid=parent).first()
            if parent:
                gen.parent = parent
                parent.save()

        gen.save()
        if 'hashtags' in self.data:
            for hashtag in self.data['hashtags'].split(','):
                if hashtag.strip():
                    hashtag = HashTag.objects.get_or_create(name=hashtag.strip(),
                                                            network=gen.content.network)[0]
                    if hashtag not in gen.tags.all():
                        gen.tags.add(hashtag)
        if 'mentioned_users' in self.data:
            for mentioned_user in self.data.get('mentioned_users').split(','):
                mentioned_user = mentioned_user.strip()
                if mentioned_user and User.objects.filter(profile__uid=mentioned_user).exists():
                    user = User.objects.get(profile__uid=mentioned_user)
                    if user not in gen.mentioned_users.all():
                        gen.mentioned_users.add(user)

        attachment_type = self.data.get('attachment_type', None)
        # if not attachment_type:
        #     attachment_type = self.data.get('attachmentType', None)
        if attachment_type:
            if CommentAttachment.AttachmentTypes.from_slug(attachment_type) == \
                    CommentAttachment.AttachmentTypes.PHOTO.value:
                self.save_images(gen)
            elif CommentAttachment.AttachmentTypes.from_slug(attachment_type) == \
                    CommentAttachment.AttachmentTypes.URL.value:
                self.save_url(gen)
            elif CommentAttachment.AttachmentTypes.from_slug(attachment_type) == \
                    CommentAttachment.AttachmentTypes.LOCATION.value:
                self.save_location(gen)
            elif CommentAttachment.AttachmentTypes.from_slug(attachment_type) == \
                    CommentAttachment.AttachmentTypes.MEMBER.value:
                self.save_member(gen)
            else:
                self.save_attachment(gen, attachment_type)
        gen.delete_from_cache()
        try:
            gen.content.delete_from_cache()
        except:
            pass
        serializer = CommentSerializer(instance=gen, network=self.network, user=self.user)
        return Response(serializer.data)


class CommentForPostListView(GenericForContentListView):
    __generic_class__ = Comment
    __content_class__ = Post
    serializer_class = CommentSerializer

    # def paginate(self, queryset):
    #     """Paginator for all views."""
    #     page = self.paginate_queryset(queryset)
    #     if page is not None:
    #         serializer = self.serializer_class(page, many=True, user=self.user)
    #         d = serializer.data
    #         return self.get_paginated_response(d)
    #     else:
    #         serializer = self.serializer_class(queryset, many=True, user=self.user)
    #     return Response(serializer.data)

    def get(self, request, content_pk):
        # filter the queryset by content instance
        content_type = ContentType.objects.get_for_model(Post)
        post = get_object_or_404(Post.objects.only('uid'), pk=content_pk)
        queryset = Comment.objects.filter(
            content_type=content_type, content_uid=post.uid, parent__isnull=True)
        queryset = queryset.annotate_for_user(self.user).order_by('-modified')
        return self.process_queryset(request, queryset)


class CommentForIssueListView(GenericForContentListView):
    __generic_class__ = Comment
    __content_class__ = Issue
    serializer_class = CommentSerializer

    def get(self, request, content_pk):
        # filter the queryset by content instance
        content_type = ContentType.objects.get_for_model(Issue)
        issue = get_object_or_404(Issue, pk=content_pk)
        queryset = Comment.objects.filter(
            content_type=content_type, content_uid=issue.uid, parent__isnull=True)
        return self.process_queryset(request, queryset)


class CommentForCustomerListView(GenericForContentListView):
    __generic_class__ = Comment
    __content_class__ = Customer
    serializer_class = CommentSerializer

    def get(self, request, content_pk):
        # filter the queryset by content instance
        content_type = ContentType.objects.get_for_model(Customer)
        customer = get_object_or_404(Customer, pk=content_pk)
        queryset = Comment.objects.filter(
            content_type=content_type, content_uid=customer.uid, parent__isnull=True)
        return self.process_queryset(request, queryset)


class CommentForGalleryItemListView(GenericForContentListView):
    __generic_class__ = Comment
    __content_class__ = GalleryItem
    serializer_class = CommentSerializer

    def get(self, request, content_pk):
        # filter the queryset by content instance
        content_type = ContentType.objects.get_for_model(GalleryItem)
        gallery_item = GalleryItem.objects.get(uid=content_pk)
        queryset = Comment.objects.filter(
            content_type=content_type, content_uid=gallery_item.uid, parent__isnull=True)
        return self.process_queryset(request, queryset)


class GenericForUserMultipleListView(BaseView):
    # Returns all generics of a particular class linked to a user
    fields = [
        {
            "name": "comments",
            "required": True,
            "description": "Comments, eg: {'uid': 'comment_text'}",
            "schema": coreschema.Object()
        }
    ]


    schema = ManualSchema(fields=[coreapi.Field(
        field['name'],
        required=field['required'],
        description=field['description'],
        location="path",
        schema=field['schema']) for field in fields])

    allowed_methods = ['post']

    def post(self, request, username):
        if self.user.profile.uid != username:
            raise ErrorPermissions()

        data = self.request.data.get('comments')
        if data:
            try:
                for item in data:
                    uid, text = item.popitem()
                    if Post.objects.filter(uid=uid).exists():
                        post = Post.objects.filter(uid=uid).first()
                        comment = Comment(
                            text=text,
                            user=self.user,
                            network=post.network,
                            content=post,
                            post=post)
                        comment.save()
            except Exception:
                raise ErrorBadRequest('Invalid json format')
        else:
            raise ErrorBadRequest('Missing comment data')

        return Response({}, status=status.HTTP_201_CREATED)


class CommentForToDoListView(GenericForContentListView):
    __generic_class__ = Comment
    __content_class__ = ToDo
    serializer_class = CommentSerializer

    def get(self, request, content_pk):
        # filter the queryset by content instance
        content_type = ContentType.objects.get_for_model(ToDo)
        todo = get_object_or_404(ToDo.all_objects.all(), pk=content_pk)
        queryset = Comment.objects.filter(
            content_type=content_type, content_uid=todo.uid, parent__isnull=True)
        return self.process_queryset(request, queryset)


class ViewForCommentListView(BaseView):

    serializer_class = UserSerializer

    def get(self, request, comment_uid):
        comment = get_object_or_404(Comment, pk=comment_uid)

        network = comment.network

        if not Member.objects.filter(network=network, user=self.user).exists():
            raise ErrorCredentials()

        queryset = comment.visited_users.all()
        return self.paginate(queryset)


class CommentChildrenListView(BaseView):

    serializer_class = CommentSerializer

    def get(self, request, comment_uid):
        comment = get_object_or_404(Comment, pk=comment_uid)
        if not comment.parent:
            child_uids = comment.get_children([])
            queryset = Comment.objects.filter(uid__in=child_uids).order_by('-created').distinct()
            queryset = queryset.annotate_for_user(self.user)
            return self.paginate(queryset)
        return Response(status=status.HTTP_204_NO_CONTENT)
