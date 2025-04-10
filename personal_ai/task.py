
import json
import requests 
from io import BytesIO
from datetime import timedelta
from django.conf import settings
from django.utils.timezone import now
from django.shortcuts import get_object_or_404
from networks.models import Network,Member
from django.core.cache import cache

from issues.models import Project
from posts.models import Post
from issues.serializers import ProjectSerializer
from folders.models import Folder, FolderContents
from posts.serializers import PostSerializer
from generic.models import Comment
from django.contrib.contenttypes.models import ContentType
from notifications.models import InAppNotifications, InAppNotificationType


TU_API_URL = settings.TU_API_URL
UU_API_URL = settings.UU_API_URL
UF_API_URL = settings.UF_API_URL
MS_API_URL = settings.MS_API_URL


def send_request(url, payload, api_key, streaming=False):
    payload = json.dumps(payload)
    headers = {"Content-Type": "application/json", "x-api-key": api_key}
    response = requests.post(url, headers=headers, data=payload, stream=streaming)
    return response

def send_to_pdf_api(file_obj, payload, api_key):
    url = UF_API_URL
    headers = {"x-api-key": api_key}
    data = {"message_request": json.dumps(payload)}
    files = {"file": (file_obj.name, file_obj, file_obj.content_type)}
    response = requests.post(url, headers=headers, data=data, files=files)
    return response


def sync_llm_data(network):
    try:
        if not network:
            return {"error": "Network UID is required."}

        one_hour_ago = now() - timedelta(hours=1)
        workspace_name = network.name or "Unknown Workspace"

        if not network.ai_enabled:
            return {"error": "Buy Peerbie AI"}

        api_key = network.ai_conf.get("api_key")
        domain_name = network.ai_conf.get("domain_name")
        if not api_key or not domain_name:
            return {"error": "Please enter AI configuration."}

        projects = Project.objects.filter(channel=None, created__gte=one_hour_ago, network=network)
        posts = Post.objects.filter(channel=None, created__gte=one_hour_ago, network=network, collection_post=False)

        llm_knowledge_base = Folder.objects.filter(
            network=network, collection_type=Folder.CollectionTypes.LLM_KNOWLEDGE_BASE.value
        ).values_list("uid", flat=True)

        llm_knowledge_base_data = FolderContents.objects.filter(folder__uid__in=llm_knowledge_base, created__gte=one_hour_ago).values_list("content_uid", flat=True)
        llm_collection_content = Post.objects.filter(uid__in=llm_knowledge_base_data)

        llm_post_data = PostSerializer(llm_collection_content, many=True).data
        posts_data = PostSerializer(posts, many=True).data
        combined_posts = llm_post_data + posts_data

        filtered_combined_posts = [
            {
                "title": post.get("title"),
                "body": post.get("body"),
                "create_date": post.get("created"),
                "author": {
                    "name": post.get("author", {}).get("name"),
                    "role": post.get("author", {}).get("role"),
                },
                "mentions": [
                    {
                        "name": mentioned_user.get("name"),
                        "role": mentioned_user.get("role"),
                    }
                    for mentioned_user in post.get("mentioned_users", [])
                ],
                "comments": [
                    {
                        "text": comment.get("text"),
                        "created": comment.get("created"),
                        "is_replied": comment.get("is_replied"),
                    }
                    for comment in post.get("comments", [])
                    if not comment.get("is_auto_generated")
                ],
                "reactions": post.get("rating", 0),
            }
            for post in combined_posts
        ]
        projects_data = ProjectSerializer(projects, many=True).data
        
        filtered_projects = [
            {
                "name": project.get("name"),
                "status": project.get("status"),
                "created": project.get("created"),
                "startDate": project.get("startDate"),
                "endDate": project.get("endDate"),
                "archived": project.get("archived"),
                "user": {
                    "name": project.get("user", {}).get("name"),
                },
            }
            for project in projects_data
            ]
                
        pdf_urls_list, other_urls_list = [], []

        for post in combined_posts:
            for attachment_list in post.get("attachment_details", {}).values():
                for attachment in attachment_list:
                    (pdf_urls_list if attachment.get("type") == "application/pdf" else other_urls_list).append(attachment["url"])
        
        if other_urls_list:
            for url in other_urls_list:
                uu_payload = {
                    "Title": workspace_name,
                    "Url": url,
                    "is_stack": "true",
                    "DomainName": domain_name
                }
                response = send_request(UU_API_URL, uu_payload, api_key)

        if pdf_urls_list:
            for pdf_url in pdf_urls_list:
                response = requests.get(pdf_url)
                if response.status_code == 200:
                    pdf_file = BytesIO(response.content)
                    pdf_file.name = "downloaded.pdf"
                    pdf_file.content_type = "application/pdf"

                    payload = {
                        "Title": workspace_name,
                        "DomainName": domain_name
                    }
                    send_to_pdf_api(pdf_file, payload, api_key)
        
        LLM_Collection_data= {
                "projects": filtered_projects,
                "collections_posts_and_posts_data": filtered_combined_posts,
                # "posts": filtered_posts1,
                }
        if filtered_projects or filtered_combined_posts:
            payload = {
                "Title": workspace_name,
                "Text": str(LLM_Collection_data),
                "is_stack": 'true',
                "DomainName": domain_name
            }

            response = send_request(TU_API_URL, payload, api_key)

            return {"message": "Data processed and sent successfully.", "status_code": response.status_code}
        else:
            return {"message": "No data to send."}
        
    except Exception as e:
        return {"error": f"Data retrieval processing failed: {str(e)}"}
    


def sync_twin_data(member):
    """Fetch and send Twin Knowledge Base data for a Member."""
    try:
        if not member:
            return {"error": "Member not found"}
        ai_twin = member.twin
        if not ai_twin:
            return {"error": "Digital twin not assigned"}
        twin_enabled = ai_twin.status
        if twin_enabled == 0:
            return {"error": "Please buy digital twin."}
        elif twin_enabled == 2:
            return {"error": "Pending digital twin."}
        
        # Validate AI configuration
        ai_conf = ai_twin.ai_conf
        api_key = ai_conf.get("api_key")
        domain_name = ai_conf.get("domain")
        if not api_key or not domain_name:
            return {"error": "Please enter AI configuration."}
        one_hour_ago = now() - timedelta(hours=1)
        
        network_id = member.network_id
        user_id = member.user_id
        
        twin_knowledge_base_folders = Folder.objects.filter(
            network_id=network_id, user=user_id,
            collection_type=Folder.CollectionTypes.PLM_KNOWLEDGE_BASE.value
        ).values_list("uid", flat=True)
        twin_KB = FolderContents.objects.filter(
            folder__uid__in=twin_knowledge_base_folders,
            created__gte=one_hour_ago
        ).values_list("content_uid", flat=True)
        twin_collection_content = Post.objects.filter(uid__in=twin_KB)
        twin_post_data = PostSerializer(twin_collection_content, many=True).data
        filtered_posts = [
                {
                    "title": post.get("title"),
                    "body": post.get("body"),
                    "create_date": post.get("created"),
                    "author": {
                        "name": post.get("author", {}).get("name"),
                        "role": post.get("author", {}).get("role"),
                    },
                    "mentions": [
                        {
                            "name": mentioned_user.get("name"),
                            "role": mentioned_user.get("role"),
                        }
                        for mentioned_user in post.get("mentioned_users", [])
                    ],
                    "comments": [
                        {
                            "text": comment.get("text"),
                            "created": comment.get("created"),
                            "is_replied": comment.get("is_replied"),
                        }
                        for comment in post.get("comments", [])
                        if not comment.get("is_auto_generated")  
                    ],
                    "reactions": post.get("rating", 0),  
                }
                for post in twin_post_data
            ]
        pdf_urls_list, other_urls_list = [], []

        for post in twin_post_data:
            for attachment_list in post.get("attachment_details", {}).values():
                for attachment in attachment_list:
                    (pdf_urls_list if attachment.get("type") == "application/pdf" else other_urls_list).append(attachment["url"])

        if other_urls_list:
            for url in other_urls_list:
                uu_payload = {
                    "Title": str(member.uid),
                    "Url": url,  
                    "is_stack": "true",
                    "DomainName": domain_name,
                }
                response = send_request(UU_API_URL, uu_payload, api_key)

        if pdf_urls_list:
            for pdf_url in pdf_urls_list:
                response = requests.get(pdf_url)
                if response.status_code == 200:
                    pdf_file = BytesIO(response.content)
                    pdf_file.name = "downloaded.pdf"
                    pdf_file.content_type = "application/pdf"

                    payload = {
                        "DomainName": domain_name,
                        "Title": member.uid,
                    }
                    send_to_pdf_api(pdf_file, payload, api_key)

        if filtered_posts:
            tu_payload = {
                        "Title": str(member.uid),
                        "Text": str(filtered_posts),
                        "is_stack": 'true',
                        "DomainName": domain_name
                    }
            response = send_request(TU_API_URL, tu_payload, api_key)

            return {"message": "Data processed and sent successfully.", "status_code": response.status_code}
        else:
            return {"message": "No data to send."}
    
    except Exception as e:
        return {"error": f"Data retrieval processing failed: {str(e)}"}

class CommentMentionProcessor:
    def __init__(self, comment):
        self.comment = comment

    def process_mentions(self):
        mentioned_users = list(self.comment.mentioned_users.all())
        if not mentioned_users:
            return
        for mentioned_user in mentioned_users:
            members = Member.objects.filter(user=mentioned_user, network=self.comment.network)
            for member in members:
                if not member.ai_comment:  
                    continue  
                ai_twin = member.twin
                if not ai_twin:
                    continue  

                ai_conf = ai_twin.ai_conf
                api_key = ai_conf.get("api_key")
                domain_name = ai_conf.get("domain")
                comment_text = self.comment.text
                user_name = f"{member.user.first_name} {member.user.last_name}".strip()
                post = self.comment.post_id
                posts = Post.objects.filter(uid=post)
                filtered_post_details = [
                    {
                        "uid": post.get("uid"),
                        "title": post.get("title"),
                        "body": post.get("body"),
                        "author": {
                            "name": post.get("author", {}).get("name"),
                            "userId": post.get("author", {}).get("userId"),
                        },
                        "mentioned_users": [
                            {
                                "name": user.get("name"),
                                "userId": user.get("userId"),
                            }
                            for user in post.get("mentioned_users", [])
                        ],
                        "last_comment": {
                            "uid": post.get("last_comments", {}).get("uid"),
                            "text": post.get("last_comments", {}).get("text"),
                            "mentioned_users": [
                                {
                                    "name": user.get("name"),
                                    "userId": user.get("userId"),
                                }
                                for user in post.get("last_comments", {}).get("mentioned_users", [])
                            ],
                        },
                    }
                    for post in PostSerializer(posts, many=True).data
                ]
                all_comments = Comment.objects.filter(post=post).values("text")
                ai_comment_prompt = f"""
                    You are tasked with generating ONLY a reply comment as if written by {user_name}.
                    The reply should be to this comment: "{comment_text}" on this post: "{filtered_post_details}"

                    Context:
                    - Previous discussion: {list(all_comments)}

                    Guidelines:
                    - IMPORTANT: Return ONLY the reply text itself, nothing else
                    - The reply must be 1-2 sentences MAXIMUM
                    - Make it directly relevant to the specific points in the comment
                    - Match the tone of previous interactions
                    - No generic statements, greetings, or signatures
                    - For inappropriate content, provide a respectful redirection

                    REMEMBER: Return ONLY the comment text that {user_name} would write, nothing more.
                    """

                payload = {"Text": ai_comment_prompt, "DomainName": domain_name}
                response = send_request(MS_API_URL, payload, api_key)
                ai_response = response.json().get("ai_message")

                post_content_type = ContentType.objects.get_for_model(Post)
                ai_comment = Comment.objects.create(
                    text=ai_response,
                    post=self.comment.post,
                    parent=self.comment,
                    user_id=mentioned_user.id,  
                    content_type=post_content_type,
                    content_uid=post,
                    ai_comment=True
                )
                self.comment.delete_from_cache()
                self.comment.post.delete_from_cache() 

                try:
                    notification_type = InAppNotificationType.objects.get(slug="comment-mention")

                    InAppNotifications.objects.create(
                        user=mentioned_user,
                        title="Your Twin commented in the Post.",
                        body=f"Your Twin commented",  
                        inappnotification_type=notification_type,
                        content_type=post_content_type,
                        content_uid=ai_comment.uid,
                        network=self.comment.network,  
                        state=1 
                    )
                except InAppNotificationType.DoesNotExist:
                    print(f" Notification type 'comment-mention' not found")

        return True
