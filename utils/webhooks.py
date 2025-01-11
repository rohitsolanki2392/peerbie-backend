import json
import requests
from datetime import datetime
from django.conf import settings
import peerbie.celery as peerbie_celery

from django.contrib.contenttypes.models import ContentType
from djangorestframework_camel_case.util import camelize

from posts.serializers import PostSerializer
from issues.serializers import ProjectSerializer, ToDoSerializer
from networks.serializers import MemberListSerializer


@peerbie_celery.app.task
def post_to_albato_web_hook(content_type, content_uid):
    pass
    # ct_type = ContentType.objects.get(model=content_type)
    # model = ct_type.model_class()
    # content = None
    # if model.objects.filter(pk=content_uid).exists():
    #     content = model.objects.filter(pk=content_uid).first()
    # if content:
    #     network = content.network
    #     if content_type == "project":
    #         event_type = "New Project"
    #         object = ProjectSerializer(content, network=network).data
    #     elif content_type == "member":
    #         event_type = "Start Day"
    #         object = MemberListSerializer(content, network=network).data
    #     elif content_type == "todo":
    #         event_type = "New ToDo"
    #         object = ToDoSerializer(content, network=network).data
    #     elif content_type == "post":
    #         object = PostSerializer(content, network=network).data
    #         event_type = "New Post"
    #         if content.type == content.Types.EVENT.value:
    #             event_type = "New Event"

    # ct_type = ContentType.objects.get(model=content_type)
    # model = ct_type.model_class()
    # content = None
    # if model.objects.filter(pk=content_uid).exists():
    #     content = model.objects.filter(pk=content_uid).first()
    # if content:
    #     network = content.network
    #     if content_type == "project":
    #         event_type = "New Project"
    #         object = ProjectSerializer(content, network=network).data
    #     elif content_type == "member":
    #         event_type = "Start Day"
    #         object = MemberListSerializer(content, network=network).data
    #     elif content_type == "todo":
    #         event_type = "New ToDo"
    #         object = ToDoSerializer(content, network=network).data
    #     elif content_type == "post":
    #         object = PostSerializer(content, network=network).data
    #         event_type = "New Post"
    #         if (content.type == content.Types.EVENT.value) or (content.type == content.Types.MEETING.value):
    #             event_type = "New Event"


    #     try:
    #         object = camelize(object)
    #     except:
    #         pass

    #     # Serialize data to JSON (assuming it's not already a string)
    #     if not isinstance(object, str):
    #         object = json.dumps(object)
    #         object = json.loads(object)

    #     data = {"eventType": event_type, "object": object, "network": str(network.uid)}
    #     print("DATE: ", datetime.now())
    #     print("URL: ", settings.ALBATO_WEBHOOK_URL)
    #     print("PAYLOAD: \n")
    #     print(data)
    #     headers = {"Content-Type": "application/json"}
    #     response = requests.post(settings.ALBATO_WEBHOOK_URL, json=data, headers=headers)
    #     print("RESPOSE: ", response.text)
    # return response