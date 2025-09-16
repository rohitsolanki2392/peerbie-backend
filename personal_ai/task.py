
import json
import requests 
from io import BytesIO
from datetime import timedelta,date, datetime
from django.conf import settings
from django.utils.timezone import now
from django.shortcuts import get_object_or_404
from networks.models import Network,Member,Channel,ChannelMember
from django.core.cache import cache

from issues.models import Project, ToDo
from posts.models import Post
from issues.serializers import ProjectSerializer, ToDoSerializer
from folders.models import Folder, FolderContents
from posts.serializers import PostSerializer
from generic.models import Comment, Like
from django.contrib.contenttypes.models import ContentType
from notifications.models import InAppNotifications, InAppNotificationType
import xml.etree.ElementTree as ET
from networks.serializers import NetworkSerializer, ChannelSerializer, ChannelMemberSerializer,MemberSerializer
from payments.models import DailyPoints
from generic.serializers import CommentSerializer
from generic.models import Section
from django.utils import timezone
from rest_framework import status
from decimal import Decimal, InvalidOperation


TU_API_URL = settings.TU_API_URL
UU_API_URL = settings.UU_API_URL
UF_API_URL = settings.UF_API_URL
MS_API_URL = settings.MS_API_URL

# _____________________Municipal Service API END-POINTS__________________________
BASE_URL = settings.MP_BASE_URL
USERNAME = settings.USERNAME
PASSWORD = settings.PASSWORD
PEERBIE_AI_API_KEY = settings.PEEBIE_AI_API_KEY
GD_API_URL = settings.GD_API_URL
UM_API_URL = settings.UM_API_URL
BUCEP_DOMAIN_NAME = "peerbieinfo36-vasamwf"

API_QUERIES = {
    "belediye_hizmet_noktalari": "geomobil_servis.Sorgusu",
    "odul_ve_festival": "geomobil_servis_odul_festival.Sorgusu",
    "atm": "atm_mobil.Sorgusu",
    "hastaneler": "hastaneler_mobil.Sorgusu",
    "muhtarlik": "muhtarlik_mobil.Sorgusu",
    "nobetci_eczane": "nobetci_eczane_mobil.Sorgusu",
    "okullar": "okullar_mobil.Sorgusu",
    "otobus_duraklari": "otobus_durak_mobil.Sorgusu",
    "taksi_duraklari": "taksi_durak_mobil.Sorgusu",
    "vergi_daireleri": "vergi_daire_mobil.Sorgusu"
}
# _________________________________________________________________________________

def send_request(url, payload, api_key, streaming=False):

    if "Text" in payload:
        payload["Text"] = (
            f"{payload['Text']}\n\n"
            "Language Instruction: Respond strictly in the same language as the user's input. "
            "Automatically detect the input language and use it for the response. "
            "Keep all field names, keys, and special terms (like 'Project Name', 'Task', 'Due Date') Please don't translate field names or keys, keep them"
            "exactly as they are in the original input — do not translate or modify them. "
            "Only translate or generate the response content in the user's language."
        )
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

def get_data_with_id(url, payload, api_key):
    headers = {"Content-Type": "application/json", "x-api-key": api_key}
    response = requests.post(url, headers=headers, json=payload)
    return response

def update_to_memory_pai(feed_id, payload, api_key):
    url = f"{UM_API_URL}?feed_id={feed_id}"
    headers = {"Content-Type": "application/json", "x-api-key": api_key}
    response = requests.put(url, headers=headers, json=payload)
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


def process_and_sync_bucep_data():
    try:
        today = date.today()
        seven_days_ago = today - timedelta(days=7)
        payload = {
            "Text": str(seven_days_ago),
            "DomainName": BUCEP_DOMAIN_NAME
        }
        response = get_data_with_id(GD_API_URL, payload, PEERBIE_AI_API_KEY)

        document_list = response.json()

        for doc in document_list:
            feed_id = doc.get("id")
            if not feed_id:
                continue
            update_payload = {
                "Text": ".",
                "DomainName": BUCEP_DOMAIN_NAME
            }
            update_to_memory_pai(feed_id, update_payload, PEERBIE_AI_API_KEY)

        try:
            response = requests.get(f"{BASE_URL}/LogonService.asmx/Login", params={"username": USERNAME, "password": PASSWORD})
            response.raise_for_status()
            root = ET.fromstring(response.text)
            session_id = root.text.strip() if root.text else None
            if not session_id:
                raise ValueError("Session ID not found.")
        except Exception as e:
            raise Exception(f"Login or session fetch failed: {e}")

        collected_data = {}
        for name, query in API_QUERIES.items():
            url = f"{BASE_URL}/gisapi/query/query?queryname={query}&sessionid={session_id}"
            if "okullar" in query or "otobus" in query:
                url += "&pageCount=1000&startReadIndex=0"
            try:
                api_response = requests.get(url)
                if api_response.status_code == 200:
                    collected_data[name] = api_response.json()
                else:
                    collected_data[name] = {"error": f"HTTP {api_response.status_code}"}
            except Exception as e:
                collected_data[name] = {"error": str(e)}

        collected_json = json.dumps(collected_data, ensure_ascii=False, indent=2)
        lines = collected_json.splitlines()
        chunk_size = 10000 
        chunks = [lines[i:i + chunk_size] for i in range(0, len(lines), chunk_size)]

        for i, word_list in enumerate(chunks, 1):
            chunk_text = ' '.join(word_list)

            payload = {
                "Text": chunk_text,
                "DomainName": BUCEP_DOMAIN_NAME,
                "Title": str(today)
            }
            response = send_request(TU_API_URL, payload, PEERBIE_AI_API_KEY)

    except Exception as e:
        print("Error in fetch data:", e)



def generate_workspace_summary(network):
    try:
        if not network.ai_enabled or not network.ai_conf:
            return {"status": 403, "error": "Buy Peerbie AI"}
        ai_conf = network.ai_conf
        api_key = ai_conf.get("api_key")
        domain_name = ai_conf.get("domain_name")

        if not api_key or not domain_name:
                    return {"status": 400, "error": "Please enter AI configuration."}
        today = datetime.now().date()
        # today = '2025-06-30'

        workspace_details = NetworkSerializer([network], many=True).data
        network_type = network.get_network_type_display()
        language = network.get_language_display()


        filtered_workspace = [
            {
                "uid": work.get("uid"),
                "name": work.get("name"),
                "title": work.get("title"),
                "sub_type": work.get("sub_type"),
                "timezone": work.get("timezone"),
                "active_members_count": work.get("active_members_count"),
                "invite_only": work.get("invite_only"),
                "ios_app_url": work.get("ios_app_url"),
                "android_app_id": work.get("android_app_id"),
                "ai_enabled": work.get("ai_enabled"),
            }
            for work in workspace_details
        ]

        new_member = Member.objects.filter(network=network, joined__date = today).values("user").first()
        project = Project.objects.filter(
            network=network,channel__isnull=True, created__date = today)
        project_details = ProjectSerializer(project,many = True)
        filtered_projects = [
            {
                "name": project.get("name"),
                "status": project.get("status"),
                "created": project.get("created"),
                "start_date": project.get("start_date"),
                "end_date": project.get("end_date"),
                "section_count": project.get("section_count"),
                "total_estimate_time": project.get("total_estimate_time"),
                "total_elapsed_time": project.get("total_elapsed_time"),
                "user": {
                    "name": project.get("user", {}).get("name"),
                    "formatted_role": project.get("user", {}).get("formatted_role"),
                    "primary_role": project.get("user", {}).get("primary_role"),
                },
            }
            for project in project_details.data
        ]

        tasks = ToDo.objects.filter(
            network=network,
            channel__isnull=True,
            created__date = today
        )
        task_details = ToDoSerializer(tasks, many=True).data
        filtered_tasks = [
            {
                "title": task.get("title"),
                "description": task.get("description"),
                "status": task.get("status"),
                "created": task.get("created"),
                "priority": task.get("priority"),
                "repeat_cycle": task.get("repeat_cycle"),
                "project": {
                    "name": (task.get("project") or {}).get("name"),
                },
                "author": {
                    "name": (task.get("author") or {}).get("name"),
                },
                "assigned_user": {
                    "name": (task.get("assigned_user") or {}).get("name"),
                },
            }
            for task in task_details
        ]

        post = Post.objects.filter(network=network, channel__isnull=True, created__date=today)
        post_details = PostSerializer(post, many=True).data

        filtered_posts = [
            {
                "uid" : posts.get('uid'),
                "title": posts.get("title"),
                "description": posts.get("description"),
                "created": posts.get("created"),
                "status": posts.get("status"),
                "privacy": posts.get("privacy"),
                "type": posts.get("type"),
                "price": posts.get("price"),
                "post_type" : posts.get("post_type"),
                "like_count": posts.get("like_count"),
                "view_count": posts.get("view_count"),
                "comment_count": posts.get("comment_count"),
                "author": {
                    "name": posts.get("author", {}).get("name"),
                    "userId": posts.get("author", {}).get("userId"),
                    "formatted_role": posts.get("author", {}).get("formatted_role"),
                    "primary_role": posts.get("author", {}).get("primary_role"),
                },
                "mentioned_users": [
                    {
                        "name": user.get("name"),
                        "userId": user.get("userId")
                    }
                    for user in (posts.get("mentioned_users") or [])
                ],
            }
            for posts in post_details
        ]
        events = [posts for posts in filtered_posts if posts.get("post_type") == "event"]
        postss = [posts for posts in filtered_posts if posts.get("post_type") == "post"]
        offers = [posts for posts in filtered_posts if posts.get("post_type") == "offer"]
        questions = [posts for posts in filtered_posts if posts.get("post_type") == "question"]
        recommendations = [posts for posts in filtered_posts if posts.get("post_type") == "recommendation"]
        issues = [posts for posts in filtered_posts if posts.get("post_type") == "issue"]
        meetings = [posts for posts in filtered_posts if posts.get("post_type") == "meeting"]

        final_data = {
            "events": events,
            "posts": postss,
            "offers": offers,
            "questions": questions,
            "recommendations": recommendations,
            "issues": issues,
            "meetings": meetings,
        }
        post_uids_today = [p.get("uid") for p in post_details]

        comment_queryset = Comment.objects.filter(
            network=network,
            created__date=today,               
            content_uid__in=post_uids_today
        )
        comment_details = CommentSerializer(comment_queryset, many=True).data
        filtered_comments = [
            {
                "uid": comment.get("uid"),
                "text": comment.get("text"),
                "created": comment.get("created"),
                "like_count": comment.get("like_count"),
                "view_count": comment.get("view_count"),
                "reply_count": comment.get("reply_count"),
                "user": {
                    "name": comment.get("user", {}).get("name"),
                },
                "parent_post": {
                    "text": comment.get("parent", {}).get("text"),
                    "parent_username": comment.get("parent", {}).get("parent_username"),
                    "author": {
                        "name": comment.get("parent", {}).get("user", {}).get("name"),
                    },
                } if comment.get("parent") and comment["parent"].get("content_type") == "post" else None,
            }
            for comment in comment_details
        ]

        collection = Folder.objects.filter(network=network,channel__isnull=True, created__date = today).values("name").first()            

        daily_point = DailyPoints.objects.filter(network=network,
            created__date=today).values("daily_points").first()
        
        has_data_today = (
            filtered_projects or
            filtered_tasks or
            any(final_data.values()) or
            filtered_comments or
            collection or
            daily_point
        )

        if not has_data_today:
            return {"message": "Data not available for today."}, 204
        
        workspace_data = {
            "Workspace": filtered_workspace,
            "new_member" : new_member,
            "projects": filtered_projects,
            "tasks": filtered_tasks,
            "posts": final_data,
            "comments" : filtered_comments,
            "new_collection_name": collection,
            "daily_points" : daily_point
        }

        prompt_daily_summary = f"""
        You are a **skilled, warm, and motivational AI workspace assistant** who crafts engaging, and human-friendly daily summaries** that team members enjoy reading.

        You will receive today's structured workspace data. Your task is to generate a **detailed, helpful, motivating daily workspace summary** that feels like a **friendly productivity coach updating the team**.
        
        Your job is to generate a **detailed, helpful, and motivating daily summary** that feels like a **friendly productivity coach or community guide**, based on the type of network.

        🧠 **VERY IMPORTANT:**  
        - Avoid using the word **“workspace”**.  
        - Instead, use the correct term based on the `network_type' - {network_type}:
            - If `network_type` is `"enterprise"`, use **organization**, **company**, or **team**.
            - If `"neighborhood"`, use **neighborhood** or **community**.
            - If `"friends_and_family"`, use **circle**, **family group**, or **close group**.
        - Adjust your language, tone, and examples to match the network type and feel natural to its members.
        
        ✅ **Language Handling:**  
        - The `language` is `{language}`.  
        - If `language` is `"English"`, generate the summary in **English**.  
        - If the language is different, **generate the summary in that language** while maintaining warmth, friendliness, motivation, and clarity.
        
        ✅ **Guidelines:**

        1️⃣ **Length & Depth:**
        - Generate a detailed summary **, even if data is minimal, by expanding context, encouragement, and next steps.
        - Use **narrative style**, telling a short “story” of the workspace's day.
        - Include **celebratory, reflective, and motivational tones**.

        2️⃣ **Structure:**
        - Start with a **warm, engaging hook** with emojis.
        - Use **short, readable paragraphs**.
        - Cover:
        - Workspace overview (name, members, vibe)
        - Project & task activities (even if few, discuss importance and next steps)
        - Posts & comments (if none, encourage sharing knowledge tomorrow)
        - Collections & points (reflect progress)
        - Insights on momentum, teamwork, and small wins
        - End with a **motivating call-to-action**.

        3️⃣ **Handling low data:**
        - If projects, posts, or comments are missing, **do not say “no data”; instead encourage participation, knowledge sharing, and planning tomorrow's focus.**
        - Expand reflections on team energy, potential, and workspace culture.

        4️⃣ **Style & Tone:**
        - Human, warm, friendly, and motivating
        - Use occasional emojis for energy, but do not overuse

        - Avoid technical or robotic tone
        - Use **emojis regularly (but not excessively)** to add warmth (max 15 in total).
        - Focus on actionable positivity and next steps
        - Don't use unnecessary text during generate the response.
        
        ✅ **Workspace Data (Input):**

        {workspace_data}
        
        Now, generate a **detailed, engaging, warm daily workspace summary** using this data following the guidelines above.
        """

        payload = {"Text": prompt_daily_summary,
                    "DomainName": domain_name
                    }
        try:
            response = send_request(MS_API_URL, payload, api_key)
            return {"status": response.status_code, "Workspace_summary": response.json()}
        except Exception as send_error:
            return {"status": 500, "error": f"AI request failed: {str(send_error)}"}

    except Exception as e:
        return {"status": 500, "error": str(e)}
    

def task_estimate_view(task):
    print("task_estimate_view called for:", task.uid)
    session_id = task.uid
    network = task.network
    if not network.ai_enabled or not network.ai_conf:
        return {"error": "Buy Peerbie AI"}
    
    ai_conf = network.ai_conf
    api_key = ai_conf.get("api_key")
    domain_name = ai_conf.get("domain_name")
    user = task.user
    member_data = Member.objects.filter(user=user, network=network).values('primary_role', 'formatted_role').first()
    primary_role = member_data.get('primary_role', 'Unknown') if member_data else 'Unknown'
    formatted_role = member_data.get('formatted_role', 'Unknown') if member_data else 'Unknown'

    task_name = task.title
    task_description = task.description 

    sub_tasks = Section.objects.filter(todo=task).values('name')
    subtasks = '\n'.join(f"- {sub.get('name')}" for sub in sub_tasks)
    
    task_estimate_prompt = f"""
    You are an intelligent assistant that estimates productive work time in `HH.MM` format based on the user's role, department, and task name — even if only minimal information is provided.

    🎯 **Goal**:  
    Estimate the focused working time required by a skilled person in the given role and department to complete the task — assuming no distractions or delays.

    🧠 **Task Context**:
    - Role: {primary_role}
    - Department & Experience: {formatted_role}
    - Task: {task_name}
    - Description: {task_description or "No Description"}
    - Subtasks: {subtasks if subtasks else "No Subtasks"}

    📏 **Guidelines**:
    - Infer task complexity from the task name + role.
    - Use realistic, varied estimates like `1.15`, `2.35`, `3.50`.
    - Avoid common defaults like `2.00`, `2.45`, or `3.00`.
    - If the task is small (e.g., fix, rename, tweak): estimate between `0.30` and `1.30`.
    - For medium complexity (e.g., write, build, update, configure): `1.30` to `3.45`.
    - For larger tasks (e.g., plan, integrate, design system): `3.50` to `5.00` only if clearly justified by the wording.
    - Never exceed `5.00`.
    - Always return time in `HH.MM` format — no text, no quotes, no explanation.
    - Minutes must be under `60`.
    - Each time, pick a unique, realistic value within the range. Do not repeat the same value for different tasks.

    🧮 Output format:
    Return ONLY a single number in HH.MM format. No text, no quotes, no explanation, no markdown.
    """
    payload = {"Text": task_estimate_prompt, "DomainName": domain_name, "SessionId": str(session_id)}
    response = send_request(MS_API_URL, payload, api_key)
    task_guidance = response.json().get("ai_message")

    if task_guidance:
        task.ai_estimate_time = task_guidance
        task.save(update_fields=["ai_estimate_time"])
        update_project_estimate_from_task(task)

        comment_text = f"Task Created: {task_name}. Estimated by AI: {task_guidance}."
        try:
            content_type = ContentType.objects.get_for_model(task)
            Comment.objects.create(
                user=user,
                content_type=content_type,
                content_uid=session_id,
                text=comment_text
            )
        except Exception as e:
            print("Error creating comment for task:")

    return {"Task_Guidance": task_guidance}


def get_channel_analysis_data(channel_uid, time_threshold):

    channel = get_object_or_404(Channel.all_objects.all(), pk=channel_uid)
    channel_data = ChannelSerializer(instance=channel).data
    channel_data.pop("ai_team_analysis", None)
    channel_data.pop("ai_team_analysis_date", None)

    channel_members = ChannelMember.objects.filter(channel=channel_uid, created__gte=time_threshold)
    channel_members_data = ChannelMemberSerializer(channel_members, many=True).data
    formatted_members_data = []
    for member in channel_members_data:
        user_data = member.get("user", {})
        member_role_data = member.get("member_role", {})
        formatted_members_data.append({
            "team_member_name":{
                "first_name": user_data.get("first_name"),
                "last_name": user_data.get("last_name"),
            },
            "team_member_role": {
                "title": member_role_data.get("primaryRole"),
                "Title or role": member_role_data.get("role"),
            },
            "Start time": member.get("joined"),
            "posts_last_seen": member.get("posts_last_seen"),
            "work_hours": member.get("work_hours", []),  
            "messages_sent": member.get("messages_sent", 0),  
            "points": member.get("points", 0),  
        })
    tasks = ToDo.objects.filter(channel=channel_uid, created__gte=time_threshold)
    task_data = ToDoSerializer(tasks, many=True).data
    formatted_task_data = [{"created": t["created"], "status": t["status"]} for t in task_data]

    projects = Project.objects.filter(channel=channel, created__gte=time_threshold)
    project_data = ProjectSerializer(projects, many=True).data
    formatted_project_data = [{
        "project_name": p["name"],
        "status": p["status"],
        "start_date": p["start_date"],
        "end_date": p["end_date"],
        "total_estimate_time": p["total_estimate_time"],
    } for p in project_data]

    posts = Post.objects.filter(channel=channel_uid, created__gte=time_threshold)
    post_ids = posts.values_list("uid", flat=True)
    post_count = posts.count()
    like_count = Like.objects.filter(post_id__in=post_ids).count()
    comment_count = Comment.objects.filter(post_id__in=post_ids).count()

    team_data = {
        "team_details": channel_data,
        "team_members_details": formatted_members_data,
        "task_team_details": formatted_task_data,
        "project_details": formatted_project_data,
        "post_count": post_count,
        "like_count": like_count,
        "comment_count": comment_count
    }

    return team_data

def generate_team_analysis(channel_uid,force=False):
    """
    Create the team anaylysis summary based on the post api and also signal triger
    """
    try:
        channel = Channel.objects.get(uid=channel_uid)
        network_uid = channel.network.uid
        network = Network.objects.get(uid=network_uid)

        if channel.ai_team_analysis and not force:
            return {"status": "Analysis already exists, skipping."}, status.HTTP_200_OK
        
        if not network.ai_enabled:
            return {"error": "Buy Peerbie AI"}, status.HTTP_402_PAYMENT_REQUIRED

        ai_conf = network.ai_conf
        api_key = ai_conf.get("api_key")
        domain_name = ai_conf.get("domain_name")
        if not api_key or not domain_name:
            return {"error": "Please enter AI configuration."}, status.HTTP_400_BAD_REQUEST
        
        cutoff_days = 90 
        cutoff_date = timezone.now() - timedelta(days=cutoff_days)
        time_threshold = cutoff_date

        team_data = get_channel_analysis_data(channel_uid, time_threshold)

        prompt_team_analysis = f"""
        You are an expert, warm, and engaging team analyst AI assistant that creates **story-like summaries users genuinely *enjoy reading*** and love to share with their teams.

        Your goal is to generate a **short, lively, non-technical, human-centric team analysis summary** from the provided team data that feels like a friendly productivity coach is speaking directly to the user in an encouraging and motivating way.

        ✨ **What to include:**
        ✅ Start with a **warm, engaging opening line** using an emoji that feels like a positive hook, drawing the user in immediately.  
        ✅ Use **section headings with emojis** for readability (e.g., "🌿 Team Activity Highlights").  
        ✅ Write **2-3, warm, and motivating paragraphs** that read like a story, celebrating the team's progress, energy, and vibe.  
        ✅ Add **3-5 clean, visually appealing bullet points with emojis** for key metrics.  
        ✅ End with a **motivational, friendly closing** that energizes the team to continue progress.

        ✨ **Focus areas:**
        - 🌿 Team activity highlights and overall vibe
        - 🚀 Engagement level (posts, likes, comments)
        - 📈 Task and project progress
        - 🤝 Participation and contributions
        - 💡 Friendly, motivating opportunities for improvement

        ✨ **Important instructions:**
        ✅ Carefully analyze **timestamps/create time** of posts, tasks, comments, and projects in the provided data:
            - If the team has **had no activity for a long time (for example, 1 year or more) and appears unused**, then:
                - **Clearly and confidently tell the user:** "This team is very old and has not had any activity for a long time. It is best to delete this team to keep your workspace clean and organized."
                - If there is **recent activity or signs of usage**, **do not mention deletion**. Instead, encourage the team to continue their momentum, celebrating recent progress and energy.

        ✅ Use **a warm, human, slightly casual tone** with light, clean language.  
        ✅ Avoid using "markdown" symbols like `---`, `**`, or raw markdown formatting in the output.  
        ✅ Do not mention database fields, API, or technical terms.  
        ✅ Maintain **consistent structure** (warm opening ➔ headings ➔ short paragraphs ➔ clear bullet points ➔ warm closing) for every summary regardless of the data.

        Here is the team data for your analysis:

        {team_data}

        ✨ **Now generate a beautiful, engaging, premium-quality team analysis summary that is warm, motivating, easy to read, and feels like a supportive productivity coach celebrating the team's journey while providing clear, actionable insights. 
        If the team is inactive, add a polite suggestion to consider deleting it.**

        Return only the final user-facing summary in clear, engaging language.
        """
        payload = {"Text": prompt_team_analysis,"SessionId": str(channel_uid) ,"DomainName": domain_name}
        response = send_request(MS_API_URL, payload, api_key)

        ai_team_response = response.json().get("ai_message")
        channel.ai_team_analysis = ai_team_response
        channel.ai_team_analysis_date = timezone.now()
        channel.save(update_fields=["ai_team_analysis", "ai_team_analysis_date"])

        return {"ai_team_analysis": ai_team_response}, status.HTTP_200_OK
    except Exception as e:
        return {"error": f"Data retrieval processing failed: {str(e)}"}



def auto_train_digital_twin(member):
    """Fetch and send Twin memery for a Member."""
    try:
        if not member:
            return {"error": "Member not found"}
        ai_twin = member.twin
        if not ai_twin:
            return {"error": "Digital twin not assigned"}

        ai_conf = ai_twin.ai_conf
        api_key = ai_conf.get("api_key")
        domain_name = ai_conf.get("domain")
        if not api_key or not domain_name:
            return {"error": "Please enter AI configuration."}

        network_id = member.network_id
        user_id = member.user_id

        now = datetime.now(timezone.utc)
        two_week_ago = now - timedelta(days=15)

        serialized_member = MemberSerializer(member).data

        filtered_member = {
            "persona/twin name": serialized_member.get("user", {}).get("name"),
            "twin member role": serialized_member.get("formatted_role"),
            "joined": serialized_member.get("joined"),
            "Twin member bio": serialized_member.get("bio_line"),
            "network": {
                "name": serialized_member.get("network", {}).get("name")
            },
            "availability_status": serialized_member.get("availability_status"),
            "workplace_today": serialized_member.get("workplace_today"),
            "member_type": serialized_member.get("member_type"),
        }

        all_tasks = ToDo.objects.filter(
            network_id=network_id,
            user_id=user_id,
            created__gte=two_week_ago
        ).order_by('-created')[:65] 

        task_details = ToDoSerializer(all_tasks, many=True).data
        filtered_tasks = []

        for task in task_details:
            filtered_task = {
                "task_title": task.get("title"),
                "task_description": task.get("description"),
                "task_status": task.get("status"),
                "task_created": task.get("created"),
                "priority": task.get("priority"),
                "estimated_time": task.get("estimated_time"),
                "project": {
                    "project_name": (task.get("project") or {}).get("name") if task.get("project") else None,
                },
                "assigned_user": {
                    "name": (task.get("assigned_user") or {}).get("name") if task.get("assigned_user") else None,
                },
            }
            filtered_tasks.append(filtered_task)

        all_project = Project.objects.filter(
            network_id=network_id,
            user_id=user_id,
            created__gte=two_week_ago
        )
        project_details = ProjectSerializer(all_project, many=True).data

        filtered_projects = []

        for project in project_details:
            filtered_project = {
                "project_name": project.get("name"),
                "status": project.get("status"),
                "project_created": project.get("created"),
                "start_date": project.get("start_date"),
                "end_date": project.get("end_date"),
                "channel": {
                    "team_name": (project.get("channel") or {}).get("name")
                },
                "owner": {
                    "owner_name": (project.get("user") or {}).get("name")
                },
            }
            filtered_projects.append(filtered_project)
        
        member_details = {
            "member": filtered_member,
            "tasks": filtered_tasks,
            "projects": filtered_projects
        }

        payload = {
                "Text": str(member_details),
                "DomainName": domain_name
            }
        
        response = send_request(TU_API_URL, payload, api_key)

        return {
            "status": "success",
            "response": response
        }
    except Exception as e:
            return {"error": f"Data retrieval processing failed: {str(e)}"}
    


def auto_train_digital_twin_every(member):
    try:
        if not member:
            return {"error": "Member not found"}
        ai_twin = member.twin
        if not ai_twin:
            return {"error": "Digital twin not assigned"}

        ai_conf = ai_twin.ai_conf
        api_key = ai_conf.get("api_key")
        domain_name = ai_conf.get("domain")
        if not api_key or not domain_name:
            return {"error": "Please enter AI configuration."}
        
        network_id = member.network_id
        user_id = member.user_id
    
        one_day_ago = datetime.now(timezone.utc) - timedelta(days=1)

        all_tasks = ToDo.objects.filter(
            network_id=network_id,
            user_id=user_id,
            created__gte=one_day_ago
        )
        all_project = Project.objects.filter(
            network_id=network_id,
            user_id=user_id,
            created__gte=one_day_ago
        )
        if not all_tasks.exists() and not all_project.exists():
            return {"status": "no_new_data", "message": "No new Task or Project in last 1 day"}

        task_details = ToDoSerializer(all_tasks, many=True).data
        filtered_tasks = []

        for task in task_details:
            filtered_task = {
                "task_title": task.get("title"),
                "task_description": task.get("description"),
                "task_status": task.get("status"),
                "task_created": task.get("created"),
                "priority": task.get("priority"),
                "estimated_time": task.get("estimated_time"),
                "project": {
                    "project_name": (task.get("project") or {}).get("name") if task.get("project") else None,
                },
                "assigned_user": {
                    "name": (task.get("assigned_user") or {}).get("name") if task.get("assigned_user") else None,
                },
            }
            filtered_tasks.append(filtered_task)
        
        project_details = ProjectSerializer(all_project, many=True).data

        filtered_projects = []

        for project in project_details:
            filtered_project = {
                "project_name": project.get("name"),
                "project_status": project.get("status"),
                "project_created": project.get("created"),
                "start_date": project.get("start_date"),
                "end_date": project.get("end_date"),
                "channel": {
                    "team_name": (project.get("channel") or {}).get("name")
                },
                "owner": {
                    "name": (project.get("user") or {}).get("name")
                },
            }
            filtered_projects.append(filtered_project)
        
        member_details = {
            "tasks": filtered_tasks,
            "projects": filtered_projects
        }
        payload = {
                "Text": str(member_details),
                "DomainName": domain_name
            }
        response = send_request(TU_API_URL, payload, api_key)
        return {
            "status": "success",
            "response": response
        }
    except Exception as e:
            return {"error": f"Data retrieval processing failed: {str(e)}"}


def process_member_hourly_rate(member_id):
    DEFAULT_HOURLY_RATE = Decimal("40.00")
    try:
        member = Member.objects.get(uid=member_id)
    except Member.DoesNotExist:
        return {"error": f"Member with id {member_id} does not exist."}

    hourly_rate = DEFAULT_HOURLY_RATE
    network = member.network

    if not network or not network.ai_enabled or not network.ai_conf:
        member.hourly_cost = hourly_rate
        member.save(update_fields=["hourly_cost"])
        return {"message": f"AI disabled or missing config. Default {hourly_rate} set."}

    ai_conf = network.ai_conf
    api_key = ai_conf.get("api_key")
    domain_name = ai_conf.get("domain_name")

    prompt_hourly_rate = f"""
    You are a professional Hourly Rate Estimator.
    Here are the details of a member:

    - Role Details: {member.role_details}
    - Primary Role: {member.primary_role}
    - Member Role: {member.member_role}
    - Formatted Role (includes location information if available): {member.formatted_role}

    Task:
    Estimate the member's hourly rate in USD based on the given details.

    Instructions:
    1. Return only a single numeric value (the hourly rate in USD).
    2. If the Formatted Role includes a location, base the hourly rate on the market standards of that location.
    3. If the location is not provided, estimate the rate based on the global/average market standards for the Primary Role.
    4. Do not include any text, symbols, explanations, or additional formatting — return only the number.
    """

    payload = {
        "Text": prompt_hourly_rate,
        "SessionId": str(member_id),
        "DomainName": domain_name,
    }
    try:
        response = send_request(MS_API_URL, payload, api_key)
        hourly_rate_text = response.json().get("ai_message", "").strip()
        hourly_rate = Decimal(hourly_rate_text)
    except (InvalidOperation, ValueError, TypeError):
        hourly_rate = DEFAULT_HOURLY_RATE
    except Exception as e:
        return {"error": f"AI request failed: {e}", "rate_used": str(hourly_rate)}
    try:
        member.hourly_cost = hourly_rate
        member.save(update_fields=["hourly_cost"])
        return {"message": f"Hourly rate set to {hourly_rate}"}
    except Exception as e:
        return {"error": f"Error saving hourly rate: {e}"}
    
from decimal import Decimal

def get_hourly_cost(task):
    member = None

    if task.assignee:member = Member.objects.filter(user=task.assignee, network=task.network).first()
    if not member and task.user:member = Member.objects.filter(user=task.user, network=task.network).first()
    if member and member.hourly_cost:
        return Decimal(str(member.hourly_cost))
    return Decimal("40.00")


def update_project_estimate_from_task(task):
    
    if not task.project_id:
        return  

    try:
        project = Project.objects.get(pk=task.project_id)
    except Project.DoesNotExist:
        return

    estimated_budget = project.estimated_budget or Decimal("0.00")
    ai_estimate_time_total = project.ai_estimate_time or Decimal("0.00")

    hourly_cost = get_hourly_cost(task)

    if task.ai_estimate_time:                     
        estimate_value = Decimal(task.ai_estimate_time)

    else:                                        
        estimate_value = Decimal(task.estimate)

    estimated_budget += estimate_value * hourly_cost
    ai_estimate_time_total += estimate_value

    project.estimated_budget = estimated_budget
    project.ai_estimate_time = ai_estimate_time_total
    project.save(update_fields=["estimated_budget", "ai_estimate_time"])


def update_project_spending_from_task(task):
    
    if not task.project_id or not task.elapsed_time:
        return 

    try:
        project = Project.objects.get(pk=task.project_id)
    except Project.DoesNotExist:
        return

    current_spending = project.current_spending or Decimal("0.00")
    hourly_cost = get_hourly_cost(task)

    try:
        elapsed_value = Decimal(task.elapsed_time)
    except:
        return  
    current_spending += elapsed_value * hourly_cost

    project.current_spending = current_spending
    project.save(update_fields=["current_spending"])


def update_project_on_task_delete(task):

    if not task.project_id:
        return  
    try:
        project = Project.objects.get(pk=task.project_id)
    except Project.DoesNotExist:
        return  

    estimated_budget = project.estimated_budget or Decimal("0.00")
    ai_estimate_time_total = project.ai_estimate_time or Decimal("0.00")
    current_spending = project.current_spending or Decimal("0.00")

    hourly_cost = get_hourly_cost(task)

    if task.ai_estimate_time:
        estimate_value = Decimal(task.ai_estimate_time)
    else:
        estimate_value = Decimal(task.estimate or 0)

    elapsed_value = Decimal(task.elapsed_time or 0)

    estimated_budget -= estimate_value * hourly_cost
    ai_estimate_time_total -= estimate_value
    current_spending -= elapsed_value * hourly_cost

    project.estimated_budget = max(Decimal("0.00"), estimated_budget)
    project.ai_estimate_time = max(Decimal("0.00"), ai_estimate_time_total)
    project.current_spending = max(Decimal("0.00"), current_spending)
    print("Final project values to save - Estimated Budget:", project.estimated_budget, "AI Estimate Time:", project.ai_estimate_time, "Current Spending:", project.current_spending)

    project.save(update_fields=["estimated_budget", "ai_estimate_time", "current_spending"])