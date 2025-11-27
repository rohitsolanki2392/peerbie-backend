import ast
from datetime import datetime
import peerbie.celery as peerbie_celery
from django.contrib.auth.models import User
from django.utils import timezone

from celery import shared_task
from personal_ai.task import CommentMentionProcessor

from notifications.models import InAppNotificationType
from issues.models import Issue, Customer, ToDo
from posts.models import Post
from generic.models import Comment
from utils.helpers import validate_assign_reward


@peerbie_celery.app.task
def create_multiple_comments(username, data):
    """
    import requests

    url = "http://127.0.0.1:8080/alpha/users/919544835475/multiple_comments/"

    payload = {'comments': '[{"87609fea-cfef-4d4c-82e2-372101feb945": "Helloo"},
        {"bb718aa8-70f7-4b8c-9740-b342d5f5d137": "BBBB"},
    {"bc8160df-f6e1-4779-8c1a-c5d25de3e537": "CCCCCCCCCCC"},
    {"c46c0fe2-37d9-4a2d-b7bd-f572bc2b3921": "DDDDDDDDDDDDDDD"},
    {"d7c0ec70-ef46-46db-8918-d00c8a373624": "EEEEEEEEEEEE"}]'}

    response = requests.request("POST", url, data = payload)

    print(response.text.encode('utf8'))
    """
    user = User.objects.get(username=username)
    data = ast.literal_eval(data)
    for item in data:
        uid, text = item.popitem()
        if Post.objects.filter(uid=uid).exists():
            post = Post.objects.filter(uid=uid).first()
            comment = Comment(
                text=text, user=user, network=post.network, content=post, post=post
            )
            comment.save()


@shared_task
def process_mentions_task(comment_pk):
    try:
        comment = Comment.objects.get(pk=comment_pk)
        print(f"Comment fetched: {comment}")
        processor = CommentMentionProcessor(comment)
        processor.process_mentions()
    except Exception as e:
        print(f"Error in process_mentions_task: {str(e)}")



@shared_task
def create_comment_background_task(comment_pk):
    """Create notification logic from comment create_hook"""
    obj = Comment.objects.get(pk=comment_pk)
    inappnotification_type = None
    if isinstance(obj.content, Post):
        inappnotification_type = InAppNotificationType.objects.get(slug="post-comment")
    elif isinstance(obj.content, Issue):
        inappnotification_type = InAppNotificationType.objects.get(slug="issue-comment")
    elif isinstance(obj.content, Customer):
        inappnotification_type = InAppNotificationType.objects.get(slug="customer-comment")
    elif isinstance(obj.content, ToDo) and "Task started" not in obj.text:
        inappnotification_type = InAppNotificationType.objects.get(slug="todo-comment")

    if inappnotification_type:
        obj.create_inappnotifications(user=obj.user, inappnotification_type=inappnotification_type)

    if obj.mentioned_users.exists():
        inappnotification_type = InAppNotificationType.objects.get(slug="comment-mention")
        obj.create_inappnotifications(user=obj.user, inappnotification_type=inappnotification_type)
    if obj.get_parent() and not isinstance(obj.content, ToDo):
        parent = obj.get_parent()
        parent.delete_from_cache()
        parent.modified = datetime.now()
        parent.save()
        inappnotification_type = InAppNotificationType.objects.get(slug="comment-reply")
        obj.create_inappnotifications(user=obj.user, inappnotification_type=inappnotification_type)
    network_id = getattr(obj.content, "network", None)
    credit = validate_assign_reward(
        instance_id=str(obj.uid),
        instance_type="Comment",
        user_id=obj.user.id,
        network_id=str(network_id.uid) if network_id else None,
    )