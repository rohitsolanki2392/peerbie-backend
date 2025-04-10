import ast
import peerbie.celery as peerbie_celery
from django.contrib.auth.models import User

from posts.models import Post
from generic.models import Comment
from celery import shared_task
from personal_ai.task import CommentMentionProcessor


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