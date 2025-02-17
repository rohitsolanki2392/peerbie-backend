
from django.utils.timezone import now
import json
from datetime import timedelta
from django.shortcuts import get_object_or_404
from networks.models import Network,Member
from issues.models import Project
from posts.models import Post
from issues.serializers import ProjectSerializer
from folders.models import Folder, FolderContents
from posts.serializers import PostSerializer
from io import BytesIO
import requests 
from django.conf import settings

TU_API_URL = settings.TU_API_URL
UU_API_URL = settings.UU_API_URL
UF_API_URL = settings.UF_API_URL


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


def sync_llm_data(network_uid):
    try:
        if not network_uid:
            return {"error": "Network UID is required."}

        network = get_object_or_404(Network, uid=network_uid)
        one_hour_ago = now() - timedelta(hours=1)
        workspace_name = network.name or "Unknown Workspace"

        if not network.ai_enabled:
            return {"error": "Buy Peerbie AI"}

        api_key = network.ai_conf.get("api_key")
        if not api_key:
            return {"error": "Please enter the API key."}

        projects = Project.objects.filter(channel=None, created__gte=one_hour_ago, network=network)
        posts = Post.objects.filter(channel=None, created__gte=one_hour_ago, network=network, collection_post=False)

        llm_knowledge_base = Folder.objects.filter(
            network=network, collection_type=Folder.CollectionTypes.LLM_KNOWLEDGE_BASE.value
        ).values_list("uid", flat=True)

        llm_knowledge_base_data = FolderContents.objects.filter(folder__uid__in=llm_knowledge_base, created__gte=one_hour_ago).values_list("content_uid", flat=True)
        llm_collection_content = Post.objects.filter(uid__in=llm_knowledge_base_data)

        llm_post_data = PostSerializer(llm_collection_content, many=True).data
        posts_data = PostSerializer(posts, many=True).data

        # Combine both data sets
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
        attachment_urls = ", ".join(attachment.get("url") for post in filtered_combined_posts for attachment in post.get("attachment_details", {}).get("url", []))
        
        pdf_urls_list, other_urls_list = [], []

        for post in combined_posts:
            for attachment_list in post.get("attachment_details", {}).values():
                for attachment in attachment_list:
                    (pdf_urls_list if attachment.get("type") == "application/pdf" else other_urls_list).append(attachment["url"])

        attachment_pdf_url = ", ".join(pdf_urls_list)
        attachment_urls = ", ".join(other_urls_list)
        
        if attachment_urls:
            uu_payload = {
                "Title": workspace_name,
                "Url": attachment_urls,
                "is_stack": "true",
            }
            send_request(UU_API_URL, uu_payload, api_key)

        if attachment_pdf_url:
            response = requests.get(attachment_pdf_url)
            if response.status_code == 200:
                pdf_file = BytesIO(response.content)
                pdf_file.name = "downloaded.pdf"
                pdf_file.content_type = "application/pdf"

                payload = {
                    "Title": workspace_name,
                }
                send_to_pdf_api(pdf_file, payload, api_key)
        
        LLM_Collection_data= {
                "projects": filtered_projects,
                "collections_posts_and_posts_data" :filtered_combined_posts,
                # "posts": filtered_posts1,
                }
        payload = {
            "Title": workspace_name,
            "Text": str(LLM_Collection_data),
            "is_stack": 'true'
        }

        response = send_request(TU_API_URL, payload, api_key)

        return {"message": "Data processed and sent successfully.", "status_code": response.status_code}
        
    except Exception as e:
        return {"error": f"Data retrieval processing failed: {str(e)}"}
    


def sync_twin_data(member_uid):
    """Fetch and send Twin Knowledge Base data for a Member."""
    try:
        members = get_object_or_404(Member, uid=member_uid)
        if not members:
            return {"error": "Member not found"}
        ai_twin = members.twin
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
        
        network_ids = members.network_id
        user_id = members.user_id
        
        twin_knowledge_base_folders = Folder.objects.filter(
        network_id=network_ids,user = user_id,
        collection_type=Folder.CollectionTypes.PLM_KNOWLEDGE_BASE.value
        ).values_list("uid", flat=True)
        twin_KB = FolderContents.objects.filter(folder__uid__in= twin_knowledge_base_folders,created__gte=one_hour_ago).values_list("content_uid", flat=True)
        twin_collection_content = Post.objects.filter(uid__in=twin_KB)
        twin_post_data = PostSerializer(twin_collection_content, many = True).data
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

        attachment_pdf_url = ", ".join(pdf_urls_list)
        attachment_urls = ", ".join(other_urls_list)
        
        if attachment_urls:
            uu_payload = {
                "Title": member_uid,
                "Url": attachment_urls,
                "is_stack": "true",
                "DomainName": domain_name,
            }
            send_request(UU_API_URL, uu_payload, api_key)

        if attachment_pdf_url:
            response = requests.get(attachment_pdf_url)
            if response.status_code == 200:
                pdf_file = BytesIO(response.content)
                pdf_file.name = "downloaded.pdf"
                pdf_file.content_type = "application/pdf"

                payload = {
                    "DomainName": domain_name,
                    "Title": member_uid,
                }
                send_to_pdf_api(pdf_file, payload, api_key)

        tu_payload = {
                    "Title" : str(member_uid),
                    "Text": str(filtered_posts),
                    "is_stack": 'true',
                    "DomainName": domain_name
                }
        response = send_request(TU_API_URL, tu_payload, api_key)

        return {"message": "Data processed and sent successfully.", "status_code": response.status_code}
    except Exception as e:
            return {"error": f"Data retrieval processing failed: {str(e)}"}
