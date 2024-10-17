import requests
from django.conf import settings
from folders.models import Folder
from posts.models import Post, PostAttachment
from networks.models import Channel, Network
from issues.models import Issue, Attachment, ToDo, Customer
from manageable_apps.models import CustomApp, TableItem, CustomAppAttachment


def generate_branch_io_share_url(content):
    content_uid = str(content.uid)
    content_type = content.__class__.__name__
    if not isinstance(content, Network):
        network = content.network
        network_id = str(content.network_id)
    else:
        network = content
        network_id = str(content.uid)

    branch_key = canonical_identifier = name = description = image_url = None
    if network_id in settings.BRANCH_IO:
        branch_key = settings.BRANCH_IO[network_id]
    else:
        if network:
            if network.get_sub_type and network.get_sub_type.lower() in settings.BRANCH_IO:
                branch_key = settings.BRANCH_IO[network.get_sub_type.lower()]
            elif network.get_network_type in settings.BRANCH_IO:
                branch_key = settings.BRANCH_IO[network.get_network_type]
    if not branch_key:
        return None

    if isinstance(content, Post):
        canonical_identifier = "posts/%s" % content_uid
        name = content.title
        description = content.body
        upload = PostAttachment.objects.filter(post=content, type=PostAttachment.AttachmentTypes.PHOTO.value).first()
        image_url = upload.url if upload else None
        # desktop_url = "https://my.peerbie.com/posts/%s" % content_uid
    if isinstance(content, Folder):
        canonical_identifier = "collections/%s" % content_uid
        name = content.name
        description = content.description
        if content.collection_type == Folder.CollectionTypes.TODOLIST.value:
            content_type = "ToDoList"
        else:
            content_type = "Collections"
        image_url = None
        # desktop_url = "https://my.peerbie.com/network/collection?id=%s" % content_uid
    if isinstance(content, Channel):
        if int(content.access) == Channel.AccessTypes.External.value:
            canonical_identifier = "external-channels/%s" % content_uid
            content_type = "External-Channels"
            # desktop_url = "https://my.peerbie.com/network/view-external-channel?id=%s" % content_uid
        else:
            canonical_identifier = "channels/%s" % content_uid
            content_type = "Channels"
            # desktop_url = "https://my.peerbie.com/network/view-channel?id=%s" % content_uid
        name = content.name
        description = content.description
        image_url = content.logo.url if content.logo else None
    if isinstance(content, Issue):
        canonical_identifier = "issues/%s" % content_uid
        name = content.title
        content_type = "Issue"
        # desktop_url = "https://my.peerbie.com/network/issue?id=%s" % content_uid
        description = content.description
        upload = Attachment.objects.filter(issue=content, type=Attachment.AttachmentTypes.PHOTO.value).first()
        image_url = upload.url if upload else None

    if isinstance(content, ToDo):
        canonical_identifier = "todos/%s" % content_uid
        name = content.title
        content_type = "ToDo"
        # desktop_url = "https://my.peerbie.com/network/todos?id=%s" % content_uid
        description = content.description
        upload = Attachment.objects.filter(todo=content, type=Attachment.AttachmentTypes.PHOTO.value).first()
        image_url = upload.url if upload else None

    if isinstance(content, Customer):
        canonical_identifier = "customers/%s" % content_uid
        name = content.title
        content_type = "Customer"
        # desktop_url = "https://my.peerbie.com/network/customers?id=%s" % content_uid
        description = content.description
        upload = Attachment.objects.filter(customer=content, type=Attachment.AttachmentTypes.PHOTO.value).first()
        image_url = upload.url if upload else None

    if isinstance(content, CustomApp):
        canonical_identifier = "apps/%s" % content_uid
        name = content.title
        description = "Custom Flow App"
        upload = CustomAppAttachment.objects.filter(
            app=content, type=CustomAppAttachment.AttachmentTypes.PHOTO.value
        ).first()
        image_url = upload.url if upload else None

    if isinstance(content, TableItem):
        canonical_identifier = "tableitems/%s" % content_uid
        name = f"Table Item of {content.app.title}"
        description = "Custom Flow App Table item"
        upload = CustomAppAttachment.objects.filter(
            app=content.app, type=CustomAppAttachment.AttachmentTypes.PHOTO.value
        ).first()
        image_url = upload.url if upload else None

    url = "https://api2.branch.io/v1/url"

    body = {
        "branch_key": branch_key,
        "~feature": "share",
        "data": {
            "$canonical_identifier": canonical_identifier,
            "$og_title": name,
            "$og_description": description,
            "$og_image_url": image_url,
            "$og_image_width": 300,
            "$og_image_hight": 300,
            # "$desktop_url": desktop_url,
            # "$fallback_url": desktop_url,
            "$desktop_url": None,
            "$fallback_url": None,
            "contentType": content_type,
            "contentUid": content_uid,
            "networkId": network_id,
            "$ios_url": canonical_identifier,
            "$android_url": canonical_identifier,
            "$twitter_card": "summary",
            "$twitter_description": name,
            "$og_type": "article",
            "$twitter_site": "@Peerbie",
            "$ios_deeplink_path": canonical_identifier,
            "$android_deeplink_path": canonical_identifier,
            "type": 2,
            "$marketing_title": "Peerbie",
        },
    }

    try:
        response = requests.post(url, json=body).json()
        branch_url = response.get("url", None)
    except:
        branch_url = None
    return branch_url
