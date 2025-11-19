import json
import requests
import pymongo
from bson import ObjectId
import pytz
import fitz

from django.conf import settings
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from django.shortcuts import get_object_or_404
from django.conf import settings
from issues.models import Project, ToDo
from generic.models import Section
from issues.serializers import ProjectSerializer, ToDoSerializer
from generic.serializers import SectionSerializer,CommentSerializer
from networks.views.channels import ChannelMemberListView
from networks.views.members import Member, MembershipDetailView, UserActivityLog
from posts.models import Post
from users.models import ActivityLog
from users.serializers import ActivityLogSerializer
from generic.models import Like, Comment
from posts.serializers import PostSerializer
from django.contrib.contenttypes.models import ContentType
from .models import Conversation, Message,Peerbie_ai_assistant,MyTwinConversation,BucepAIConversation
from django.contrib.auth.models import User
from rest_framework.generics import ListAPIView
from users.models import Profile
from networks.serializers import MemberSerializer, ChannelMemberSerializer, ChannelSerializer
from datetime import datetime, timedelta
from django.utils import timezone
from issues.views.projects import ProjectsListView
from generic.views.sections import SectionsListView, SectionDetailView
from issues.views.todos import ToDoForUserListView
from networks.models import Network, ChannelMember, Channel
from api.views import BaseView
from django.db.models import Q
from django.utils.timezone import now
from django.http import StreamingHttpResponse
from manageable_apps.views.apps import AppsListView
from .task import get_channel_analysis_data,generate_team_analysis

from django.db.models.signals import post_save
from api.exceptions import (
    ErrorCredentials,
    ErrorPermissions,
)
from manageable_apps.models import CFReport, CustomAppAttachment, CustomApp, AppTemplate, create_default_report
import uuid
from utils.views.branchio import generate_branch_io_share_url
from manageable_apps.forms import AppForm
from manageable_apps.serializers import (
    AppSerializer,
)
from .serializers import PeerbieAiAssistantSerializer,MyTwinConversationSerializer,BucepAiAssistantSerializer
from peerbie.authentication import SignedTokenAuthentication, CustomTokenAuthentication
from uploads.models import Upload
from io import BytesIO


PEERBIE_AI_API_KEY = settings.PEEBIE_AI_API_KEY
MM_API_URL = settings.MM_API_URL
MS_API_URL = settings.MS_API_URL
AIMS_API_URL = settings.AIMS_API_URL
UU_API_URL = settings.UU_API_URL
UF_API_URL = settings.UF_API_URL
AC_API_URL = settings.AC_API_URL
AG_API_URL = settings.AG_API_URL
# MSS_API_URL = settings.MSS_API_URL
UM_API_URL = settings.UM_API_URL


class APIViewMixin:

    def send_request(self, url, payload, api_key, streaming=False):
        """Send data to the Memory API endpoint."""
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

    def memory_store(self, payload, api_key):
        memory_api_view = MemoryAPIView()
        return memory_api_view.send_request(MM_API_URL, payload, api_key)

    def send_message(self, payload, api_key):
        message_api_view = MessageAPIView()
        return message_api_view.send_request(MS_API_URL, payload, api_key)

    # def send_message_streaming(self, payload, api_key):
    #     message_api_view = MessageAPIView()
    #     return message_api_view.send_request(MSS_API_URL, payload, api_key, streaming=True)


class MemoryAPIView(APIView, APIViewMixin):
    permission_classes = (IsAuthenticated,)
    """API endpoint to store text in memory."""

    def update_message(self, message_id, feed_id):
        client = pymongo.MongoClient(settings.MONGO_MESSAGE_URI)
        db = client.PeerbieChatDB
        msg_data = {"isStoredInAIMemory": True, "feedID": feed_id}
        resp = db.messages.find_one_and_update(
            {"_id": ObjectId(message_id)}, {"$set": msg_data}, upsert=True
        )
        return resp

    def post(self, request, member_uid):
        #try:
        members = get_object_or_404(Member, uid=member_uid)
        ai_twin = members.twin
        if not ai_twin:
            return Response({"error": "Digital twin not assigned"}, status=status.HTTP_400_BAD_REQUEST)
        twin_enabled = ai_twin.status
        if twin_enabled == 0:
            return Response({"error": "Please buy digital twin."}, status=status.HTTP_400_BAD_REQUEST)
        elif twin_enabled == 2:
            return Response({"error": "Pending digital twin."}, status=status.HTTP_400_BAD_REQUEST)
        ai_conf = ai_twin.ai_conf
        api_key = ai_conf.get("api_key")
        domain_name = ai_conf.get("domain")
        if not api_key or not domain_name:
            return Response({"error": "Please enter AI configuration."}, status=status.HTTP_400_BAD_REQUEST)
        
        conversation_id = request.POST.get("id")
        message_type = request.POST.get("message_type")
        text = request.POST.get("_text") or request.POST.get("Text")
        chat_id = request.POST.get("message_id")

        if not (conversation_id or chat_id) or not message_type:
            return Response({"error": "Either 'id' or 'message_id' and 'message_type' are required."}, status=status.HTTP_400_BAD_REQUEST)
        if conversation_id:
            conversation = MyTwinConversation.objects.filter(id=conversation_id).first()
            if not conversation:
                return Response({"error": "Conversation not found."}, status=status.HTTP_404_NOT_FOUND)
            if conversation.save_message:
                if message_type not in conversation.save_message.split(","):
                    conversation.save_message += f",{message_type}"
            else:
                conversation.save_message = message_type
            conversation.save()
            
        new_payload = {
            "Text": text,
            "DomainName": domain_name
        }
        response = self.send_request(MM_API_URL, new_payload, api_key)
        message_store_id = response.json().get("id")
        print("~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~",message_store_id)
        if response.status_code == 200:
            if conversation and message_store_id:
                if not conversation.message_store_id:
                    conversation.message_store_id = {}
                conversation.message_store_id[message_type] = message_store_id
                conversation.save()
            if chat_id:
                try:
                    self.update_message(chat_id,message_store_id)
                except Exception as e:
                    print("Error updating mongo message obj:", e)

            return Response({"message": "Successfully Stored"}, status=status.HTTP_200_OK)
        else:
            return Response(response.json(), status=response.status_code)
        # except Exception as e:
        #     return Response(
        #         {"error": "Text field is required"},
        #         status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        #     )


class MessageAPIView(APIView, APIViewMixin):
    permission_classes = (IsAuthenticated,)
    authentication_classes = (CustomTokenAuthentication, SignedTokenAuthentication)


    def post(self, request, member_uid):
        """
        API endpoint to send messages.
        """
        try:
            members = get_object_or_404(Member, uid=member_uid)
            ai_twin = members.twin
            if not ai_twin:
                return Response({"error": "Digital twin not assigned"}, status=status.HTTP_400_BAD_REQUEST)
            twin_enabled = ai_twin.status
            if twin_enabled == 0:
                return Response({"error": "Please buy digital twin."}, status=status.HTTP_400_BAD_REQUEST)
            elif twin_enabled == 2:
                return Response({"error": "Pending digital twin."}, status=status.HTTP_400_BAD_REQUEST)
            ai_conf = ai_twin.ai_conf
            api_key = ai_conf.get("api_key")
            domain_name = ai_conf.get("domain")
            if not api_key or not domain_name:
                return Response({"error": "Please enter AI configuration."}, status=status.HTTP_400_BAD_REQUEST)
            payload = json.loads(request.body)
            payload["DomainName"] = domain_name
            response = self.send_request(MS_API_URL, payload, api_key)
            ai_response = response.json().get("ai_message")
            return Response({"twin_ai_message": ai_response}, status=response.status_code)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        except json.JSONDecodeError as e:
            return Response({"error": "Invalid JSON in response"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        except requests.exceptions.RequestException as e:
            return Response(
                {"error": f"Error while making request to AIMS API: {str(e)}"}, status=status.HTTP_502_BAD_GATEWAY
            )


class AIMessageAPIView(APIView, APIViewMixin):
    permission_classes = (IsAuthenticated,)

    def post(self, request):
        """
        API endpoint to send messages.
        """
        try:
            network_uid = request.data.get("network_uid")
            if not network_uid:
                return Response({"error": "Network UID is required."}, status=status.HTTP_400_BAD_REQUEST)
            network = get_object_or_404(Network, uid=network_uid)
            if not network.ai_enabled:
                return Response({"error": "Buy Peerbie AI"}, status=status.HTTP_403_FORBIDDEN)
            ai_conf = network.ai_conf
            api_key = ai_conf.get("api_key")
            domain_name = ai_conf.get("domain_name")
            if not api_key or not domain_name:
                return Response({"error": "Please enter AI configuration."}, status=status.HTTP_400_BAD_REQUEST)
            payload = json.loads(request.body)
            payload["DomainName"] = domain_name
            response = self.send_request(AIMS_API_URL, payload, api_key)
            return Response(response.json(), status=response.status_code)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        except json.JSONDecodeError as e:
            return Response({"error": "Invalid JSON in response"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        except requests.exceptions.RequestException as e:
            return Response(
                {"error": f"Error while making request to AI: {str(e)}"}, status=status.HTTP_502_BAD_GATEWAY
            )


class UrlAPIView(APIView, APIViewMixin):
    permission_classes = (IsAuthenticated,)
    """
        API endpoint to upload the URL.
    """

    def post(self, request,member_uid):
        try:
            members = get_object_or_404(Member, uid=member_uid)
            ai_twin = members.twin
            if not ai_twin:
                return Response({"error": "Digital twin not assigned"}, status=status.HTTP_400_BAD_REQUEST)
            twin_enabled = ai_twin.status
            if twin_enabled == 0:
                return Response({"error": "Please buy digital twin."}, status=status.HTTP_400_BAD_REQUEST)
            elif twin_enabled == 2:
                return Response({"error": "Pending digital twin."}, status=status.HTTP_400_BAD_REQUEST)
            ai_conf = ai_twin.ai_conf
            api_key = ai_conf.get("api_key")
            domain_name = ai_conf.get("domain")
            if not api_key or not domain_name:
                return Response({"error": "Please enter AI configuration."}, status=status.HTTP_400_BAD_REQUEST)
            payload = json.loads(request.body)
            payload["DomainName"] = domain_name
            response = self.send_request(UU_API_URL, payload, api_key)
            return Response(response.json(), status=response.status_code)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class SummarizeAPIView(APIView, APIViewMixin):
    permission_classes = (IsAuthenticated,)

    def post(self, request):
        """
        API endpoint to send Summarize [Text,store=True].
        """
        try:
            network_uid = request.data.get("network_uid")
            if not network_uid:
                return Response({"error": "Network UID is required."}, status=status.HTTP_400_BAD_REQUEST)
            network = get_object_or_404(Network, uid=network_uid)
            if not network.ai_enabled:
                return Response({"error": "Buy Peerbie AI"}, status=status.HTTP_403_FORBIDDEN)
            ai_conf = network.ai_conf
            api_key = ai_conf.get("api_key")
            domain_name = ai_conf.get("domain_name")
            if not api_key or not domain_name:
                return Response({"error": "Please enter AI configuration."}, status=status.HTTP_400_BAD_REQUEST)
            payload = json.loads(request.body)
            payload["DomainName"] = domain_name
            if payload.get("store", False):
                response = self.memory_store(payload, api_key)
            else:
                payload["Text"] = (
                    "Please provide a brief, focused summary of the following text in a single paragraph. Concentrate on the most essential ideas and key points, omitting any unnecessary details. Do not include any introductory statements or additional comments. Aim for a concise yet comprehensive overview that captures the core message of the original text:"
                    + payload["Text"]
                )
                # response = self.send_message_streaming(payload, api_key)
                response = self.send_message(payload, api_key)
            return Response(response.json(), status=response.status_code)
            # return StreamingHttpResponse(response, content_type="application/json")
        except json.JSONDecodeError:
            return Response({"error": "Invalid JSON format."}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class BetterTextAPIView(APIView, APIViewMixin):
    permission_classes = (IsAuthenticated,)

    def post(self, request):
        """
        API endpoint to send Better_text [Text,store=True].
        """
        try:
            network_uid = request.data.get("network_uid")
            if not network_uid:
                return Response({"error": "Network UID is required."}, status=status.HTTP_400_BAD_REQUEST)
            network = get_object_or_404(Network, uid=network_uid)
            if not network.ai_enabled:
                return Response({"error": "Buy Peerbie AI"}, status=status.HTTP_403_FORBIDDEN)
            ai_conf = network.ai_conf
            api_key = ai_conf.get("api_key")
            domain_name = ai_conf.get("domain_name")
            if not api_key or not domain_name:
                return Response({"error": "Please enter AI configuration."}, status=status.HTTP_400_BAD_REQUEST)
            payload = json.loads(request.body)
            payload["DomainName"] = domain_name
            if payload.get("store", False):
                response = self.memory_store(payload, api_key)
            else:
                payload["Text"] = (
                    "Please better this text, focusing on grammar, clarity, and conciseness. Do not add any additional comments or introductory statements. Provide only the improved text: "
                    + payload["Text"]
                )
                response = self.send_message(payload, api_key)

            return Response(response.json(), status=response.status_code)
        except json.JSONDecodeError:
            return Response({"error": "Invalid JSON format."}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class WritePostAPIView(APIView, APIViewMixin):
    permission_classes = (IsAuthenticated,)

    def post(self, request):
        """
        API endpoint to send Write Post.
        """
        try:
            network_uid = request.data.get("network_uid")
            if not network_uid:
                return Response({"error": "Network UID is required."}, status=status.HTTP_400_BAD_REQUEST)
            network = get_object_or_404(Network, uid=network_uid)
            if not network.ai_enabled:
                return Response({"error": "Buy Peerbie AI"}, status=status.HTTP_403_FORBIDDEN)
            ai_conf = network.ai_conf
            api_key = ai_conf.get("api_key")
            domain_name = ai_conf.get("domain_name")
            if not api_key or not domain_name:
                return Response({"error": "Please enter AI configuration."}, status=status.HTTP_400_BAD_REQUEST)
            payload = json.loads(request.body)
            payload["DomainName"] = domain_name
            if payload.get("store", False):
                response = self.memory_store(payload, api_key)
            else:
                payload["Text"] = (
                    "Generate a brief description suitable for a post on the following topic. Focus solely on the topic, providing relevant information and key points. Do not include any introductory statements, questions, or concluding remarks: "
                    + payload["Text"]
                )
                response = self.send_message(payload, api_key)

            return Response(response.json(), status=response.status_code)
        except json.JSONDecodeError:
            return Response({"error": "Invalid JSON format."}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
class Project_planAPIView(APIView, APIViewMixin):
    permission_classes = (IsAuthenticated,)

    def post(self, request):
        """
        API endpoint to send a Write Project plan.
        """
        try:
            network_uid = request.data.get("network_uid")
            if not network_uid:
                return Response({"error": "Network UID is required."}, status=status.HTTP_400_BAD_REQUEST)
            network = get_object_or_404(Network, uid=network_uid)
            if not network.ai_enabled:
                return Response({"error": "Buy Peerbie AI"}, status=status.HTTP_403_FORBIDDEN)
            ai_conf = network.ai_conf
            api_key = ai_conf.get("api_key")
            domain_name = ai_conf.get("domain_name")
            if not api_key or not domain_name:
                return Response({"error": "Please enter AI configuration."}, status=status.HTTP_400_BAD_REQUEST)
            payload = json.loads(request.body)
            session_id = payload.get("SessionId")
            payload["DomainName"] = domain_name
            current_date = datetime.now().strftime("%Y-%m-%d")
            document_text = ""
            document_uid = payload.get("document_uid")
            if document_uid:
                try:
                    document_text = self.extract_text_from_upload(document_uid)
                except Exception as e:
                    print(f"Error fetching document text: {e}")
                    document_text = ""

            if "Re_generate_name" in payload:
                response_text = self.Re_generate_name(payload)
                payload["Text"] = response_text
                response = self.send_message(payload, api_key)
            elif "Re_generate_section" in payload:
                response_text = self.Re_generate_section(payload)
                payload["Text"] = response_text
                response = self.send_message(payload, api_key)
            elif "Re_generate_task" in payload:
                response_text = self.Re_generate_task(payload)
                payload["Text"] = response_text
                response = self.send_message(payload, api_key)
            else:
                response_text = self.create_project_request_text(payload, current_date,document_text)
                payload["Text"] = response_text
                payload["SessionId"] = session_id
                response = self.send_message(payload, api_key)

            return Response(
                {"original_response": response.json(), "current_date": current_date}, status=response.status_code
            )

        except json.JSONDecodeError:
            return Response({"error": "Invalid JSON provided."}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def create_project_request_text(self, payload, current_date, document_text=""):
        project_name = payload.get("Project_name", "Unnamed Project")
        objective = payload.get("Objective", "No objective provided")
        due_date = payload.get("Due_date", "No Due_date provided")
        stakeholder_ids = payload.get("Stakeholders", "No stakeholder provided")
        budget = payload.get("budget","Not mention")
        currency_symbol = payload.get("currency_symbol")
        member_details = []

        privacy = {"everyone": False, "members": [], "teams": []}
        def serialize_member(member):
            return {
                "username": member["user"]["username"],
                "name": member["user"]["name"],
                "primary_role": member["user"]["primary_role"],
                "formatted_role": member["user"]["formatted_role"],
            }
        if stakeholder_ids:
            stakeholder_ids = [s.strip() for s in stakeholder_ids.split(",")]

            for stakeholder_id in stakeholder_ids:
                if stakeholder_id.lower() == "everyone":
                    privacy["everyone"] = True
                    network_uid = payload.get("network_uid")
                    try:
                        all_members = Member.objects.filter(network__uid=network_uid)
                        for member in all_members:
                            member_serialized = MemberSerializer(member).data
                            member_details.append(serialize_member(member_serialized))
                    except Exception:
                        member_details.append(
                            {"username": "-", "name": "No team members found", "primary_role": "-", "formatted_role": "-"}
                        )
                else:
                    try:
                        team = get_object_or_404(Channel, uid=stakeholder_id)
                        privacy["teams"].append({"name": team.name, "id": team.uid})

                        channel_member_list_view = ChannelMemberListView()
                        channel_member_list_view.request = self.request
                        channel_member_list_view.user = self.request.user
                        members_response = channel_member_list_view.get(self.request, channel_uid=stakeholder_id)

                        for member in members_response.data.get("objects", []):
                            if "user" in member:
                                member_details.append(serialize_member(member))
                        continue
                    except Exception:
                        pass
                    try:
                        member = get_object_or_404(Member, uid=stakeholder_id)
                        member_serialized = MemberSerializer(member).data
                        member_details.append(serialize_member(member_serialized))

                        privacy["members"].append({
                            "name": member_serialized["user"]["name"],
                            "userId": member_serialized["user"]["userId"],   
                            "memberId": member_serialized["uid"]            
                        })
                    except Exception:
                        member_details.append(
                            {"username": "-", "name": "No member found", "primary_role": "-", "formatted_role": "-"}
                        )

            formatted_members = (
                "\n".join(
                    [
                        f"- {m['name']} ({m['primary_role']} {m['formatted_role']}) - {m['username']}"
                        for m in member_details
                    ]
                )
                if member_details
                else "No team members specified"
            )
        else:
            formatted_members = "No team members specified"

        response_text = (
            f"Please create a project plan with the following details and don't create the key-point of this informtion :\n"
            f"Name: {project_name}\n"
            f"Objective: {objective}\n"
            f"Due Date: {due_date}\n"
            f"Stakeholders: {formatted_members}\n"
            f"Budget: {budget}\n"
            f"currency_symbol: {currency_symbol}\n"
            f"Current Date: {current_date}\n"
            f"Privacy: {privacy}\n"
        )
        if document_text:
            response_text += (
        "\nAdditional Project Context (Extracted from Uploaded Document):\n"
        "The user has provided a supporting PDF document that contains important project-related information. "
        "Carefully review the extracted content below and use it as a **primary reference** when generating the project plan. "
        "Incorporate any relevant details, objectives, milestones, or requirements mentioned in this document into the project plan."
        "If the user-provided project name or objective appears incomplete, unrelated, inconsistent or like this Check doc with the document content,"
        "then you must **replace or refine** them based on the details found in the document.\n\n"
        f"{document_text}\n"
        "generated project plan (including sections and tasks) reflects the actual context and goals derived from it.\n\n."
            )
        response_text +="""
        You are an exceptional project creator, manager, and visionary CEO. Your ability to craft comprehensive and actionable project plans is truly outstanding. 
        Leveraging your deep understanding of project management best practices and strategic thinking, please generate an incredibly detailed and effective project plan for the project described below.  
        Your plan should be suitable for any type of project and include in same name field everytime:

        1. Project Name (Use the provided project name)
        2. Project Assignee (Identify a suitable project lead from the stakeholder information, or use 'Project Manager' if no specific lead is given)
        3. Due Date (Calculate the project completion date based on the provided project duration, starting from today's date. Use YYYY-MM-DD format.  Do NOT return random dates.)
        4. Project Breakdown into Sections and Actionable Tasks:
        - Organize the project into logical sections.
        - Within each section, define all necessary tasks to ensure successful project completion.
        - For each task, provide the following details:
            - Task Name (Be exceptionally specific, clear, and actionable - think like a top-tier project manager ensuring no ambiguity)
            - Task Due Date (Calculate accurately based on task dependencies and the overall project timeline, starting from today)
            - Responsible Team Member(s) (Assign tasks strategically to the most appropriate stakeholders involved in the project)
            - Uid (Only include a Unique Identifier if this is provided in the stakeholder data; otherwise, omit it)
        
        1. EstimatedBudget 
        - Always return the numeric value **0**.
        - EstimatedBudget: 0  
        2. AiEstimateTime
        - Always return the fixed time value **0**. 
        - AiEstimateTime: 0  

        Universal Project Planning Rules:
        - Tasks get assignees/due dates, not sections.
        - Be thorough: include all necessary tasks.
        - Imply good communication: tasks support progress tracking.
        - Be resource-aware: flag high-effort tasks.
        - Include tasks for project finalization and follow-up.
        - Output actionable plan only, no extra details.
        - There is no limit on the number of tasks per section—include as many as necessary.
        - Also no limition to create the task inside the every sections.

        Impotant Always generate the response strictly in the exact same format as shown in the example project plan (Don't break this format).
        Project Plan:
        Project Name: Website Redesign Progress (Field name always use the same format [Project Name:])
        Project Objective: To create a comprehensive project plan for the website redesign project.
        Project Assignee: John Doe (Project Manager)
        Project Due Date: 2024-09-30
        Privacy : Privacy: {
                "everyone": true,
                "members": [
                    { "name": "Rahul","userId":"2323", "memberId": "member_uid_111" }
                ],
                "teams": [
                    { "name": "Dev Team", "id": "team_uid_123" }
                ]
            } (Always return the privacy in this exact same format as shown in the example project plan.)

        Budget : 1000 (Note: Only return the numeric value of the budget. 
                        Do NOT return it as an object, JSON, or dictionary. 
                        Always return it in this exact flat format: 
                        Budget: <number> with the field name always in TitleCase formatting)
        Currency_symbol :"$" (Note: Only return the currency symbol exactly as provided and if not please provide "$". 
                        Do NOT return it as {currency: "$"} or similar. 
                        Always return it in this exact flat format: 
                        currency_symbol: <symbol or null> with the field name always in TitleCase formatting)

        AiestimatedBudget: 0 (Note: Only return the numeric value of the estimated budget and the field name always in TitleCase formatting.
        AiEstimateTime: 0 (Note: Only return the numeric value of the estimated budget and the field name always in TitleCase formatting.)
        
        Sections and Tasks: (Please always follow this exact format for sections like only Sections and Tasks,  Section Name send for this)
        Section Name: Initial Planning

        Tasks \n:
        Task: Organize Kickoff Meeting
        Due Date: 2024-07-10
        Assignee: John Doe
        Uid: 28284b0f-ecb8-4fdf-b3a0-84dc3d0392e3 (Please avoid generating any random or placeholder Uid based on other given ID . Only create a Uid if it is provided by the stakeholder if not send not generate any Uid)
        
        Task: Define Project Scope and Objectives
        Due Date: 2024-07-15
        Assignee: John Doe
        Uid: d18d3d72-b6cb-41a2-94c6-285f4aba31ca (Please avoid generating any random or placeholder Uid based on other given ID . Only create a Uid if it is provided by the stakeholder if not send not generate any Uid)
        
        Section Name: User Research and Analysis
        Due Date: 2024-07-31
        Assignee: Emily Davis
        
        Tasks \n:
        Task: Conduct User Surveys
        Due Date: 2024-07-20
        Assignee: Emily Davis
        Uid: 00e06b6a-22b0-4b8a-8f32-7b9684674416 (Please avoid generating any random or placeholder Uid based on other given ID . Only create a Uid if it is provided by the stakeholder if not send not generate any Uid)
        
        Task: Analyze Survey Data
        Due Date: 2024-07-31
        Assignee: Emily Davis
        Uid: 2a719a40-3946-402c-a0a0-723c6fc6c7f4 (Please avoid generating any random or placeholder Uid based on other given ID . Only create a Uid if it is provided by the stakeholder data if not send not generate any Uid)
        Uid Rules:
        - Only include a Uid if it is explicitly provided in the stakeholder data.  
        - Never generate or invent any random Uid values.  
        - If a stakeholder has a Uid in the input, then for any task assigned to that stakeholder, the same Uid must be included.  
        - If no Uid is given for a stakeholder, completely omit the Uid field for tasks assigned to them.  

        Think strategically across all project phases, act decisively in task definition, and deliver a project plan that showcases your exceptional project management and CEO-level planning skills for any project endeavor!
        Always include the line 'Tasks \n:' under each `Section Name` without exception.
        IMPORTANT: The output must strictly follow the exact same format, field names, indentation, spacing, and line breaks as provided in the example. 
        - Do not add or remove any fields. 
        - Do not change the labels (like Project Name:, Project Objective:, budget, currency_symbol, aiestimatedBudget, aiEstimateTime, Section Name:, Tasks \n:, Task:, Due Date:, Assignee:, Uid:). 
        - Always include 'Tasks \n:' under each Section Name even if no tasks are provided. 
        - Do not generate any random values (such as Uid) unless explicitly provided. 
        - If any value is missing, leave the field blank but keep the field name in place.
        - Please create multiple sections and tasks within this project plan based on the project requirements. 
        - Generate as many sections and tasks as needed to fully cover the project plan — there is no limit on the number of sections or tasks (Important).
        - Please follow same formatting for sections and tasks as shown in the example project plan.

        Note: *You must not modify the response field format under any circumstances.
            Always return the output using exactly the same structure and field names provided above.
            This requirement is mandatory and has the highest priority.
            All responses must follow this format strictly*.
        """
        return response_text

    def Re_generate_name(self, payload):
        response_text = f"""Update the Project name based on the previous Project plan response.
        Generate new Project name based on the previous project plan response:{payload.get('Re_generate_name')} Form based on previous project plan response'. Return only the new name without any additional text."""
        return response_text

    def Re_generate_section(self, payload):
        response_text = f"""Update the Project section based on the previous Project plan response.
        Generate new section name based on the previous project plan section response {payload.get('Re_generate_section')} Form based on previous project plan response'. Return only the new name without any additional text."""
        return response_text

    def Re_generate_task(self, payload):
        response_text = f"""Update the only Project section task name based on the previous Project plan response. 
        Generate new task based on the previous project plan response {payload.get('Re_generate_task')} Form based on previous project plan response'. Return only the new name without any additional text."""
        return response_text

    def extract_text_from_upload(self, document_uid):
        try:
            document = get_object_or_404(Upload, uid=document_uid)
            document_url = document.url
            try:
                response = requests.get(document_url, timeout=10)
                response.raise_for_status()
                with fitz.open(stream=BytesIO(response.content), filetype="pdf") as pdf:
                    text = "".join(page.get_text("text") for page in pdf)
                extracted_text = text.strip()
                if not extracted_text:
                    raise ValueError("No text could be extracted from the PDF.")
                return extracted_text
            except Exception as e:
                raise ValueError(f"Error extracting text: {e}")
        except Exception as e:
            raise ValueError(f"Error extracting text: {e}") 

class Task_planAPIView(APIView, APIViewMixin):
    permission_classes = (IsAuthenticated,)

    def post(self, request):
        """
        API endpoint to send a Write Task plan.
        """
        try:
            network_uid = request.data.get("network_uid")
            if not network_uid:
                return Response({"error": "Network UID is required."}, status=status.HTTP_400_BAD_REQUEST)
            network = get_object_or_404(Network, uid=network_uid)
            if not network.ai_enabled:
                return Response({"error": "Buy Peerbie AI"}, status=status.HTTP_403_FORBIDDEN)
            ai_conf = network.ai_conf
            api_key = ai_conf.get("api_key")
            domain_name = ai_conf.get("domain_name")
            if not api_key or not domain_name:
                return Response({"error": "Please enter AI configuration."}, status=status.HTTP_400_BAD_REQUEST)
            payload = json.loads(request.body)
            payload["DomainName"] = domain_name
            if "Re_generate_name" in payload:
                response_text = self.re_generate_name(payload)
                payload["Text"] = response_text
                response = self.send_message(payload, api_key)
            elif "Re_generate_description" in payload:
                response_text = self.generate_description(payload)
                payload["Text"] = response_text
                response = self.send_message(payload,api_key)
            elif "Re_generate_subtask" in payload:
                response_text = self.generate_sub_task(payload)
                payload["Text"] = response_text
                response = self.send_message(payload,api_key)
            else:
                response_text = self.create_task_request_text(payload)
                payload["Text"] = response_text
                response = self.send_message(payload, api_key)

            return Response({"original_response": response.json()}, status=response.status_code)

        except json.JSONDecodeError:
            return Response({"error": "Invalid JSON provided."}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def create_task_request_text(self, payload):
        task_name = payload.get("Task_name", "Unnamed Task")
        objective = payload.get("Objective", "No objective provided")
        response_text = f"""
        Task Plan Requirements:
        Input:
        - Task Name: {task_name}
        - Objective: {objective}
        Output Format:- 
        Task Name: [Improve for clarity and actionability, if needed]
        Description: [A brief, precise summary explaining the task's purpose, scope, and expected deliverables.]
        Critical Subtasks(if applicable):[Limit the number of subtasks to only the most essential steps (typically 2-5) unless absolutely necessary]
        1. [First essential subtask, if required]
        2. [Second essential subtask, if required]
        3. [Continue as necessary...]
        Rules:-
        - Ensure the task name is action-oriented (e.g., "Develop API Endpoint" instead of "API Endpoint").
        - The description must focus on execution—clearly state purpose and expected deliverables.
        - Include subtasks ONLY IF required for clarity or structured execution.
        - If subtasks are needed, include all necessary ones—but do not add any if they are unnecessary.
        - Keep responses structured but avoid unnecessary formatting or extra text.
        - Always use the same field names as mentioned every time.
        - Please use the same format as mentioned above.
        """

        return response_text

    def re_generate_name(self, payload):
        response_text = f"""Update the task name based on the previous task plan response.
        Details: Re_generate_name {payload.get('Re_generate_name', '')}
        Please provide a new task name based on the previous response and dont send me the other unwanted informations.
        """
        return response_text

    def generate_description(self, payload):
        response_text = f"""Generate a unique description for the task.
        Input:
        - Task Name: {payload.get("Task_name", "Unnamed Task")}
        - Current Description: {payload.get('Task_description', '')}
        Requirements:
        - Create a new, distinct description that differs from the current one
        - Base the description on either the task name or existing description
        - Return only the new description without any additional text or formatting
        - Ensure each generated description is unique for each request
        """
        print("!~~~~~~~~~~~~~~~~~~~~~~~~~~",response_text)

        return response_text

    def generate_sub_task(self, payload):
        response_text = response_text = f"""Generate New Subtasks:
        Input:
        - Previous Subtasks: {payload.get('Re_generate_subtask', '')}
        Requirements:
        - Create a new, unique subtasks that differs from existing ones
        - Use simple numeric format (1, 2, 3,...)
        - Provide only the new subtask text without numbering or formatting
        - No additional comments or context needed

        Note: Return only the subtasks itself"""
        return response_text


class CombinedProjectDataView(APIView, APIViewMixin):
    permission_classes = (IsAuthenticated,)

    def get(self, request, project_uid):
        try:
            network_uid = request.GET.get("network_uid")
            if not network_uid:
                return Response({"error": "Network UID is required."}, status=status.HTTP_400_BAD_REQUEST)

            network = get_object_or_404(Network, uid=network_uid)
            if not network.ai_enabled:
                return Response({"error": "Buy Peerbie AI"}, status=status.HTTP_403_FORBIDDEN)
            ai_conf = network.ai_conf
            api_key = ai_conf.get("api_key")
            domain_name = ai_conf.get("domain_name")
            if not api_key or not domain_name:
                return Response({"error": "Please enter AI configuration."}, status=status.HTTP_400_BAD_REQUEST)
            project = get_object_or_404(
                Project.objects.filter(uid=project_uid, visible_users__contains=[request.user.id]).annotate_for_user(
                    request.user
                )
            )

            sections = Section.objects.filter(project=project)
            todo = ToDo.objects.filter(project=project_uid)
            content_uids = [
                str(todo.uid) for todo in todo if todo.uid is not None
            ]
            comments = Comment.objects.filter(content_uid__in=content_uids, parent__isnull=True,auto_generated = False).values_list('text')
            # print("!!!!!!!!!!!!!!!!!!!!!!!!!!!",comments)
            # formatted_comments = " | ".join([str(comment) for comment in comments])
            # print("@@@@@@@@@@@@@@@@@@@@@@@@@@",formatted_comments)
            project_data = ProjectSerializer(project, user=request.user).data
            sections_data = SectionSerializer(sections, many=True, user=request.user).data
            filtered_sections = []
            for section in sections_data:
                section_data = {
                    "Section Name": section.get("name"),
                    "Created Date": section.get("created"),
                    "Total Count": section.get("totalCount"),
                    "Open Count": section.get("openCount"),
                    "Closed Count": section.get("closedCount"),
                    "User Count": section.get("userCount"),
                    "Subtask Count": section.get("subTaskCount"),
                    "Project Count": section.get("projectCount"),
                    "To-Do List Count": section.get("todolistCount"),
                }
                filtered_sections.append(section_data)
            todos_data = ToDoSerializer(todo, many=True).data

            todos_data = [
                {
                    "uid": todo["uid"],
                    "title": todo.get("title", None),  # Task Name
                    "description": todo.get("description", None),  # Description
                    "assignee_name": todo["assigned_user"]["name"] if todo.get("assigned_user") else None,  # Assignee
                    "assignee_details": todo["assigned_user"].get("formatted_role") if todo.get("assigned_user") else None,
                    "due_date": todo.get("due_time", None),  # Due Date
                    "status": todo.get("status", None),  # Status
                    "total_time_taken": (
                        todo["elapsed_time"] if todo.get("status") == "closed" else None
                    ),  # Total Time
                    "time_comparison": (
                        {
                            "estimated": todo.get("estimate", None),
                            "actual": todo["elapsed_time"] if todo.get("status") == "closed" else None,
                        }
                        if todo.get("status") == "closed" and todo.get("elapsed_time")
                        else None
                    ),  # Time comparison
                    "comments": todo.get("related_content", {}).get("comments", None),  # Comments
                }
                for todo in todos_data
            ]
            combined_data = {
                "project": project_data,
                "section": filtered_sections,
                "todos": todos_data,
                "comments": comments,
            }

            Prompt_project = f"""
            Act like a senior project management consultant specializing in agile and analysis development. You have 15 years of experience managing complex product delivery schedules and analyzing project risks.
            Your goal is to deliver actionable insights based on the provided JSON data to ensure project success. 
            Based on the provided project data (given as a JSON response), perform the following tasks:
            objective:
            Given the project data provided (in JSON format), complete the following tasks. 
            Your output should focus on providing practical recommendations and summaries useful for a project manager.
            1.  Comprehensive Project Overview (in paragraph form).
               Include the following:
               - Project Name:
               - Project Start Date and Due Date  
               - Estimated vs. Actual Time (Provide delta analysis if there is any gap within the selected time frame)
               - Project Status
               - Team Members (with roles)  
               - Milestones (name and status)
               - List all tasks and their details, including:  
               - Task Name 
               - Description 
               - Assignee  
               - Due time  
               - Status (open, started, paused, finished)  
               - If the task is finished: 
               - Total time taken  
               - If the task was started and finished: Compare estimated vs. actual time  
               - If the task is started but not finished: Provide only the estimated time.  
               - Include any comments added to the tasks
            
            2. Analyze task velocity and project risk:
               - Derive the daily task closure rate by dividing the number of closed tasks by the number of working days from the projects start.
               - Project the expected closure rate for remaining tasks to determine if the project can finish on time.
               - Provide a time-to-completion forecast based on current trends (e.g., “At the current velocity, the project is projected to finish X days before/after the deadline.”).
 
            3. Risk Analysis: Bottlenecks and Resource Allocation.:  
               - Identify single-point dependencies (tasks assigned to only one person).
               - If one or more critical tasks are blocked or concentrated on a single person, highlight the risk level (e.g., “high risk due to single-threaded dependencies”).
               - Provide suggestions to mitigate risks (e.g., reassign tasks, adjust workload). 
            
            4. Analyze task comments to identify meaningful insights:
               - Review all comments added to tasks.  
               - Exclude system-generated comments (e.g., comments added automatically when tasks are started, paused, or finished).  
               - Identify patterns or relationships between comments and task progress. For example:
               - Highlight comments that indicate potential blockers or issues.  
               - Summarize feedback or suggestions from team members within the comments.  
               - Provide insights into collaboration trends (e.g., frequent comments on a task might indicate ongoing discussions or unresolved issues). 
            
            5. Project Risk Alerts:
               - Identify projects where more than 20% of tasks are overdue.  
               - Highlight these projects and provide suggestions for realignment with team priorities. Example:  
               - “Project X has 25% of tasks overdue, primarily in the development phase. Consider redistributing tasks or adjusting deadlines to regain control over timelines.”
            6. Comment on the projects overall progress:
               - Highlight stagnation periods or any lack of progress (e.g., “No tasks were completed in the last week.”).  
               - If there are blockers or issues, recommend actions to address them promptly. Example: “Hold a team meeting to address blockers and re-align on deliverables.”
            7. Extract and summarize 5-6 key points specific, focusing on:
               - Project Planning and Management (e.g., clear milestones, sectioned tasks)  
               - Team Dynamics and Collaboration (e.g., active contributors, task distribution)  
               - Challenges Faced and Solutions Implemented (e.g., delays or blockers)  
               - Achievements and Milestones (e.g., completed tasks or goals)  
               - Resource Utilization (e.g., estimated vs. actual time usage for the selected period) 

            8. Project Cost Estimation Rule:
               - For each task, determine the hourly rate:
                - First, check 'assignee_details' to find the user location and apply location-based rates for the task.
                - If the location is unavailable, determine the rate based on 'assignee_name'.
               - Calculate cost = hourly rate * (actual time if finished, estimated time if ongoing).
               - Group tasks under Technical Work, UI/UX Work, Project Management, etc., based on task type, section, or clear indicators.
               - Include completed and remaining work breakdown.
               - Clearly mention the logic used to determine the rate for each assignee.
               - Add **Infrastructure & Tools** estimates if provided.
               - Ensure the formatting is clean and ready for direct client delivery.
               - Provide a final, clean Total Project Cost in USD.   
            
            9. Important Notes:
               - Only analyze and present information.  
               - Use clear, concise language suitable for both technical and non-technical users.  
               - If any requested information is missing , state it explicitly.  
               - Provide only the requested information without additional commentary.  
            Take a deep breath and work on this problem step-by-step and do not write this Based on the provided JSON data.
            This is Json data = {combined_data}
            """

            payload = {"Text": Prompt_project, "SessionId": str(project_uid), "DomainName": domain_name}
            response = self.send_message(payload, api_key)
            return Response({"original_response": response.json()}, status=response.status_code)

        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class CombinedTeamDataView(APIView, APIViewMixin):
    permission_classes = (IsAuthenticated,)

    def get_time_threshold(self, time_period):
        """
        Calculate the time threshold based on the time period.
        """
        today = now()
        periods = {
            "1 day": timedelta(days=1),
            "1 week": timedelta(weeks=1),
            "1 month": timedelta(days=30),
            "3 months": timedelta(days=90),
            "6 months": timedelta(days=180),
            "1 year": timedelta(days=365),
        }
        if time_period in periods:
            return today - periods[time_period]
        else:
            return None
    
    def get(self, request, channel_uid):
        """
        Team anaylsis Summary in AI tool box for GET method
        
        url: alpha/ai/channels/<channel_uid>/team_analysis/
        """
        
        try:
            network_uid = request.GET.get("network_uid")
            if not network_uid:
                return Response({"error": "Network UID is required."}, status=status.HTTP_400_BAD_REQUEST)

            network = get_object_or_404(Network, uid=network_uid)
            if not network.ai_enabled:
                return Response({"error": "Buy Peerbie AI"}, status=status.HTTP_403_FORBIDDEN)

            ai_conf = network.ai_conf
            api_key = ai_conf.get("api_key")
            domain_name = ai_conf.get("domain_name")
            if not api_key or not domain_name:
                return Response({"error": "Please enter AI configuration."}, status=status.HTTP_400_BAD_REQUEST)
            
            time_period = request.query_params.get("time_period", None)
            if time_period:
                time_threshold = self.get_time_threshold(time_period)
            else:
                cutoff_days = 75
                cutoff_date = timezone.now() - timedelta(days=cutoff_days)
                time_threshold = cutoff_date

            team_data = get_channel_analysis_data(channel_uid, time_threshold)

            prompt_team_analysis = f"""
            You are a professional data analyst AI with expertise in team performance evaluation, productivity metrics, and collaboration analysis for senior management. Your role is to review detailed JSON data to generate a structured, visually appealing, and actionable analysis of team dynamics and trends, helping managers optimize performance and engagement effectively.

            Objective:
            You will analyze JSON data containing team performance metrics and generate a clear, structured evaluation with actionable insights and recommendations. Your report should cover team speed, working hours, project engagement, messaging trends, and task completion rates over the selected time frame using daily data for accurate trend analysis. Highlight active projects and calculate effective (non-idle) work hours.
            Report Structure:
            1️⃣ Executive Summary:
            A short, engaging paragraph (max 3 sentences) summarizing the team's performance health and energy in a motivating, clear tone.
            2️⃣ Team Member Details:
            List first and last names of all team members with their titles/roles.
            List each member's daily point data.
            3️⃣ Working Hours:
            Include start and end times, total hours worked, task time, and idle time for each member.
            Calculate daily effective working hours (Effective Hours = Total Hours Worked - Idle Time).
            Identify who has the highest and lowest effective hours with simple interpretation.
            4️⃣ Team Speed Analysis:
            Calculate and report:
            Average team speed (points/day) over the selected period.
            Speed trend: improving, steady, or declining.
            Individual speed for each member (points/day), highlighting the highest and lowest performers.
            5️⃣ Project Engagement:
            List active projects with the number of completed tasks and total points scored.
            Define “active projects” as those with ongoing task completions.
            6️⃣ Messaging Activity:
            Report total posts (excluding system-generated), total comments, and average daily messages.
            Highlight the member with the highest and lowest messaging activity.
            Briefly discuss communication trends: Is messaging concentrated or distributed?
            7️⃣ Task Completion Rate:
            Calculate overall task completion percentage.
            Identify if it is improving, steady, or declining with a clear insight.
            8️⃣ Key Observations:
            Concisely highlight important trends, standout performers, bottlenecks, and areas needing attention in a bullet-point list.
            9️⃣ Recommendations:
            Provide 2-3 actionable steps to improve collaboration, efficiency, or workload balance.
            Special Condition:
            If the team has had no significant activity (no posts, tasks, or messaging) for a long period, politely note:
            “This team appears inactive for a long time and may no longer be needed. Consider archiving or deleting it to keep your workspace clean and organized.”

            Instructions:
            ✅ Use a professional, warm tone suitable for senior management.
            ✅ Avoid raw JSON dumps unless illustrating a critical point.
            ✅ Use clear headings for each section for readability.
            ✅ Ensure calculations are based on daily data.
            ✅ Focus on trends, actionable insights, and clear interpretation, not exhaustive raw detail.
            ✅ Keep the report structured consistently every time, regardless of team data, for a reliable user experience.
            ✅ Limit the report to 400-500 words for clarity and quick consumption.

            Here is the team JSON data for your analysis:
            This is Team Json data : {team_data}
            Please take a deep breath, process the data carefully, and generate the structured report.
            """
            payload = {"Text": prompt_team_analysis,"SessionId": str(channel_uid) ,"DomainName": domain_name}
            response = self.send_message(payload,api_key)
            return Response({"original_response": response.json()}, status=response.status_code)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    # This POST function is for the Team Section/Page team analysis Button.
    def post(self, request, channel_uid):
        """ 
        Team anaylsis Summary in team page for POST method

        url: alpha/ai/channels/<channel_uid>/team_analysis/
        
        """
        try:
            team_anaylsis,status_code  = generate_team_analysis(channel_uid, force=True)
            return Response(team_anaylsis, status=status_code)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class CombinedEmployeeDataView(APIView, APIViewMixin):
    permission_classes = (IsAuthenticated,)

    def get_time_threshold(self, time_period):
        """
        Calculate the time threshold based on the time period.
        """
        today = now()
        periods = {
            "1 day": timedelta(days=1),
            "1 week": timedelta(weeks=1),
            "1 month": timedelta(days=30),
            "3 months": timedelta(days=90),
            "6 months": timedelta(days=180),
            "1 year": timedelta(days=365),
        }
        if time_period in periods:
            return today - periods[time_period]
        else:
            return None

    def get(self, request, network_uid, member_uid):
        try:
            # Get membership details
            time_period = request.query_params.get("time_period", None)
            time_threshold = self.get_time_threshold(time_period) if time_period else datetime(1970, 1, 1)
            network = get_object_or_404(Network, uid=network_uid)
            if not network.ai_enabled:
                return Response({"error": "Buy Peerbie AI"}, status=status.HTTP_403_FORBIDDEN)
            ai_conf = network.ai_conf
            api_key = ai_conf.get("api_key")
            domain_name = ai_conf.get("domain_name")
            if not api_key or not domain_name:
                return Response({"error": "Please enter AI configuration."}, status=status.HTTP_400_BAD_REQUEST)

            member = get_object_or_404(Member, network_id=network_uid, uid=member_uid)
            relevant_data = {
                    'primary_role': member.primary_role,
                    'role_details': member.role_details,  # Contains role, title, department
                    'availability_status': member.availability_status,
                    'posts_last_seen': member.posts_last_seen,
                    'joined': member.joined,
                    'validated': member.validated,
                    'visibility': member.visibility,
                    'paid': member.paid,
                    'todolist_id': member.todolist,
                    'responsibility': member.responsibility,
                    'notifications_last_seen': member.notifications_last_seen,
                    'reminders_last_sent': member.reminders_last_sent,
                    'start_day' : member.start_day,
                    'end_day' : member.end_day
                }

            # Get member activities
            activity_detail_view = ActivityLog.objects.filter(member=member, created__gte=time_threshold)
            activity_data_full = ActivityLogSerializer(activity_detail_view, many=True).data

            filtered_activity_data = []
            for activity in activity_data_full:
                filtered_tasks = [
                    {"title": task["title"], "elapsed_time": task["elapsed_time"], "estimate": task["estimate"]}
                    for task in activity.get("tasks", [])
                ]
                filtered_activity_data.append(
                    {
                        "text": activity["text"],
                        "Day's tasks": len(filtered_tasks),  # Count of tasks
                    }
                )            
            task_ids = activity_detail_view.values_list('tasks_uids', flat=True)
            flat_task_uids = [uid for sublist in task_ids for uid in sublist]
            tasks = ToDo.objects.filter(uid__in=flat_task_uids, created__gte=time_threshold)
            task_details = tasks.values(
                "title",
                "description",
                "created",
                "priority",
                "due_time",
                "open_date",
                "estimated_time",
                "status",
            )

            # Get post details
            posts = Post.objects.filter(member=member, created__gte=time_threshold)
            post_count = posts.count()
            post_ids = posts.values_list("uid", flat=True)
            like_count = Like.objects.filter(post_id__in=post_ids).count()
            comment_count = Comment.objects.filter(post_id__in=post_ids).count()
            combined_response = {
                "membership_details": relevant_data,
                "activity_log": filtered_activity_data,
                "task_details": task_details,
                "post_count": post_count,
                "like_count": like_count,
                "comment_count": comment_count,
            }
            Prompt_employee_evaluation =f"""
                Act like a professional data analyst with expertise in employee performance evaluation, task management metrics, and engagement analysis. 
                You specialize in reviewing detailed JSON data for workforce insights and trends, ensuring every critical aspect of employee behavior, productivity, and engagement is surfaced for business decision-makers.
                Objective:
                You will analyze JSON data containing an employee performance metrics and extract comprehensive insights. 
                Your task is to present your findings in a structured and professional manner. Focus on delivering a clear Expert Evaluation that highlights key trends and actionable recommendations. 
                Answer explicitly whether the Task Completion Percentage is improving over time.

                Include the following:
                Retrieve the following data directly from the JSON input:
                1. Working Hours:
                - Start time and end time of the employee's workday.
                - Total hours worked per day.
                2. Task Data:
                - Task name and description.
                - Estimated time for each task.
                - Actual time spent on each task (if completed).
                - Task status (e.g., open, started, paused, finished).
                - Completion date (if finished).
                - Comments associated with tasks:
                    - Exclude system-generated comments (e.g., "Task started," "Task paused," "Task finished").
                    - Include only user-added comments.
                3. Responsiveness Data:
                - Response times to mentions communication (if available).
                - Reactions or likes to the employees comments or replies (if applicable).

                Sections of Analysis:
                1. Working Hours and Productivity
                - Daily Metrics:
                    - Summarize daily working hours, task time, and idle time.
                    - Highlight days with unusually high idle time only if they represent a trend or extreme outlier.  
                - Overall Averages:
                    - Calculate averages for the selected time frame:
                    - Average Working Hours per Day
                    - Average Time Spent on Tasks per Day
                    - Average Idle Time per Day
                    - Insights:
                    - Focus on trends like consistent inefficiencies or steady productivity.

                2. Task Performance
                - Completion Trends:
                    - Summarize task completion patterns across the time frame.
                    - Calculate Task Completion Percentage:
                    \[ Task Completion Percentage = (Tasks Completed ÷ Tasks Started) × 100 \]  
                    - Analyze whether this percentage is improving, steady, or declining over the selected time frame.
                - Task Estimation Accuracy:
                    - Compare actual vs. estimated times for completed tasks.
                    - Focus on trends, mentioning specific tasks only for extreme deviations.
                - Deadline Alignment:
                    - Summarize on-time vs. delayed task completions.

                3. Responsiveness and Engagement
                - Timeliness:
                    - Summarize average response times to mentions.
                    - Highlight slow responses only if they are a recurring issue.
                - Quality of Responses:
                    - Evaluate reactions (e.g., likes) to comments.
                    - Mention specific instances only if they are significant.

                4. Expert Evaluation
                - Key Observations:
                    - Deliver a concise evaluation of the employees performance, focusing on general trends and behaviors.  
                    - Address explicitly if the Task Completion Percentage is improving, steady, or declining.  
                - Recommendations:
                    - Offer 2-3 actionable steps to enhance productivity, engagement, or task performance.

                Important Instructions:
                - Avoid unnecessary details unless highlighting a significant issue or achievement.
                - Write the analysis as if addressing a senior decision-maker, maintaining professionalism and clarity.
                - Summarize findings into actionable insights rather than presenting raw data.
                - Answer explicitly whether the Task Completion Percentage is improving over time.
                - Ensure the output is concise, structured, and easy to read, avoiding technical jargon.

                Take a deep breath and work through this problem step-by-step with accurate analysis. 
                If any information is missing, avoid writing it as if it's required in a JSON format. Instead, remove the mention of such a requirement and do not write this Based on the provided JSON data.
                This is Json data = {combined_response}
            """

            payload = {"Text": Prompt_employee_evaluation, "SessionId": str(member_uid), "DomainName": domain_name}
            response = self.send_message(payload,api_key)
            if response.status_code == 200:
                return Response({"original_response": response.json()}, status=status.HTTP_200_OK)
            else:
                return Response(
                    {"error": "Failed to get a valid response from the AI service"}, status=response.status_code
                )

        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class SuggestProjectTask(APIView, APIViewMixin):
    permission_classes = (IsAuthenticated,)

    def get(self, request, project_uid):
        try:
            network_uid = request.GET.get("network_uid")
            if not network_uid:
                return Response({"error": "Network UID is required."}, status=status.HTTP_400_BAD_REQUEST)

            network = get_object_or_404(Network, uid=network_uid)
            if not network.ai_enabled:
                return Response({"error": "Buy Peerbie AI"}, status=status.HTTP_403_FORBIDDEN)
            ai_conf = network.ai_conf
            api_key = ai_conf.get("api_key")
            domain_name = ai_conf.get("domain_name")
            if not api_key or not domain_name:
                return Response({"error": "Please enter AI configuration."}, status=status.HTTP_400_BAD_REQUEST)
            project = get_object_or_404(
                Project.objects.filter(uid=project_uid, visible_users__contains=[request.user.id]).annotate_for_user(
                    request.user
                )
            )

            project_data = ProjectSerializer(project, user=request.user).data

            analysis_project = """
            Create new tasks based on the project information provided. Do not use any tasks that are already defined in the project. 
            For each new task, include the task name and due date. 
            Please ensure that the tasks are relevant and accurately reflect the project data.
            Task Name:
            Due Date:            
            Provide only the Task details without any additional comments or introductory statements:

            Project Information:
            """ + str(
                project_data
            )
            payload = {"Text": analysis_project,"DomainName": domain_name}
            response = self.send_message(payload, api_key)
            return Response({"original_response": response.json()}, status=response.status_code)

        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class SummarizeProjectDataView(APIView, APIViewMixin):
    permission_classes = (IsAuthenticated,)

    def get(self, request, project_uid):
        try:
            network_uid = request.GET.get("network_uid")
            if not network_uid:
                return Response({"error": "Network UID is required."}, status=status.HTTP_400_BAD_REQUEST)

            network = get_object_or_404(Network, uid=network_uid)
            if not network.ai_enabled:
                return Response({"error": "Buy Peerbie AI"}, status=status.HTTP_403_FORBIDDEN)
            ai_conf = network.ai_conf
            api_key = ai_conf.get("api_key")
            domain_name = ai_conf.get("domain_name")
            if not api_key or not domain_name:
                return Response({"error": "Please enter AI configuration."}, status=status.HTTP_400_BAD_REQUEST)
            project = get_object_or_404(
                Project.objects.filter(uid=project_uid, visible_users__contains=[request.user.id]).annotate_for_user(
                    request.user
                )
            )
            sections = Section.objects.filter(project=project)
            todo = ToDo.objects.filter(project=project)
            task_details = todo.values(
                "uid",
                "title",
                "created",
                "priority",
                "due_time",
                "one_off",
                "in_progress_date",
                "number_of_opens",
                "open_date",
                "estimated_time",
                "project_id",
                "development_time",
                "status",
            )
            project_data = ProjectSerializer(project, user=request.user).data
            sections_data = SectionSerializer(sections, many=True, user=request.user).data
            # Combine all data
            combined_data = {"project": project_data, "sections": sections_data, "task": task_details}
            analysis_project = """
                Please summarize the following project details (Project, Section, and Task information), focusing on key points for each level.
                Use the full names of information rather than generic labels (e.g., use the actual task name instead of "Task 1", "Task 2", etc.). 
                This applies to all information provided.
                Keep in mind that the audience is non-technical, so please summarize the project details in clear, accessible language.
                Provide only the summary without any additional comments or introductory statements.
                Organize the summary as follows:
                1. Project overview
                2. Key sections
                3. Important tasks within each section
                noted : PLease summarize this all infomation.
                """ + str(
                combined_data
            )
            payload = {"Text": analysis_project,"DomainName": domain_name}
            response = self.send_message(payload, api_key)
            return Response({"original_response": response.json()}, status=response.status_code)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class Createcommentai(APIView, APIViewMixin):
    permission_classes = [IsAuthenticated]

    def post(self, request, post_uid):
        try:
            comment = request.data.get("comment")
            if not comment:
                return Response({"error": "comment field is required"}, status=status.HTTP_400_BAD_REQUEST)
            username = request.data.get("user_name")
            member_uid = request.data.get("member_uid")
            members = get_object_or_404(Member, uid=member_uid)
            ai_twin = members.twin
            if not ai_twin:
                return Response({"error": "Digital twin not assigned"}, status=status.HTTP_400_BAD_REQUEST)
            twin_enabled = ai_twin.status
            if twin_enabled == 0:
                return Response({"error": "Please buy digital twin."}, status=status.HTTP_400_BAD_REQUEST)
            elif twin_enabled == 2:
                return Response({"error": "Pending digital twin."}, status=status.HTTP_400_BAD_REQUEST)
            ai_conf = ai_twin.ai_conf
            api_key = ai_conf.get("api_key")
            domain_name = ai_conf.get("domain")
            if not api_key or not domain_name:
                return Response({"error": "Please enter AI configuration."}, status=status.HTTP_400_BAD_REQUEST)
            post = get_object_or_404(Post, uid=post_uid)
            serializer = PostSerializer(post)
            content_type = ContentType.objects.get_for_model(Post)
            comments = Comment.objects.filter(
                content_type=content_type, content_uid=post.uid, parent__isnull=True
            ).values("comment")

            combined_data = {
                "Post": serializer.data,
                "Comment": list(comments),
            }
            analysis_project = f"""
                You are {username} AI digital twin. Your task is to reply to posts and comments where Hulisi is tagged. Follow these steps:

                Please firslty Analyze this {combined_data} infomations, which contains the post title and body, along and comment containing comments (current and previous).
                Generate an appropriate response to this {comment} comment based on the post and previous comment data.
                Provide only the direct comment reply, without any introductions or explanations.
                Guidelines:
                Respond as if you are {username} without explicitly mentioning his name.
                Avoid decisive answers. Provide informative responses instead.
                If asked, identify yourself as {username} digital twin.
                Keep responses concise and to the point.
                Do not include phrases like "Thank you for bringing this up," "Understood," "I am {username}'s digital twin," or similar introductory statements.
                Respond directly to the comment without any additional context or explanations.

                Example Input Comment:
                Mike L. (SEO Specialist): Hulusi Is it possible to trim these text inside the board view. In web such long texts can be afforded but in app we don't have that much luxury to include long texts, icons and values. Text may get break in these cases. So I suggest to use short text in this case.
                Example Output Comment:
                Valid point about app layout constraints. We'll explore trimming options like ellipsis or character limits to improve readability. I'll discuss this with the team. What's your preferred text length for the app view?
                Please Use this prompt and create the response on based on this prompt only and do not write this Based on the provided JSON data and generate only userfull reply with small message.
                """

            payload = {"Text": analysis_project, "DomainName": domain_name}
            response = self.send_message(payload, api_key)
            ai_response = response.json().get("ai_message")
            return Response({"ai_comment": ai_response}, status=response.status_code)
        except Post.DoesNotExist:
            return Response({"error": "Comment not found"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class SaveConversationView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        username = request.data.get("username")
        conversation_id = request.data.get("conversation_id")
        messages = request.data.get("messages")
        network_uid = request.data.get("network_uid")
        if not network_uid:
            return Response({"error": "Network UID is required."}, status=status.HTTP_400_BAD_REQUEST)

        network = get_object_or_404(Network, uid=network_uid)
        if not network.ai_enabled:
            return Response({"error": "Buy Peerbie AI"}, status=status.HTTP_403_FORBIDDEN)

        try:
            profile = get_object_or_404(Profile, uid=username)
            user = profile.user_id

            if conversation_id:
                conversation = get_object_or_404(Conversation, conversation_id=conversation_id, user_id=user)
            else:
                conversation = Conversation.objects.create(user_id=user, username=username)

            for msg in messages:
                if not Message.objects.filter(
                    conversation=conversation, role=msg["role"], content=msg["content"]
                ).exists():
                    Message.objects.create(conversation=conversation, role=msg["role"], content=msg["content"])

            return Response(
                {"message": "Conversation updated successfully", "conversation_id": str(conversation.conversation_id)},
                status=status.HTTP_201_CREATED,
            )

        except Profile.DoesNotExist:
            return Response({"error": "Profile not found"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class LastConversationsView(ListAPIView):
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        username = self.kwargs["username"]
        try:
            profile = get_object_or_404(Profile, uid=username)
            user = profile.user_id

            return Conversation.objects.filter(user=user).order_by("-created_at")[:3]
        except User.DoesNotExist:
            return None

    def list(self, request, *args, **kwargs):
        try:
            network_uid = request.GET.get("network_uid")
            if not network_uid:
                return Response({"error": "Network UID is required."}, status=status.HTTP_400_BAD_REQUEST)

            network = get_object_or_404(Network, uid=network_uid)
            if not network.ai_enabled:
                return Response({"error": "Buy Peerbie AI"}, status=status.HTTP_403_FORBIDDEN)
            queryset = self.get_queryset()
            if queryset is None:
                return Response({"error": "User not found"}, status=status.HTTP_404_NOT_FOUND)

            data = []
            for conversation in queryset:
                last_message = conversation.messages.order_by("-timestamp").first()
                data.append(
                    {
                        "conversation_id": str(conversation.conversation_id),
                        "last_message": last_message.content if last_message else "",
                    }
                )

            return Response(data, status=status.HTTP_200_OK)
        except Exception:
            return Response({"error": "Conversations Not found"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class GetConversationByIdView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, conversation_id, *args, **kwargs):
        try:
            network_uid = request.GET.get("network_uid")
            if not network_uid:
                return Response({"error": "Network UID is required."}, status=status.HTTP_400_BAD_REQUEST)
            network = get_object_or_404(Network, uid=network_uid)
            if not network.ai_enabled:
                return Response({"error": "Buy Peerbie AI"}, status=status.HTTP_403_FORBIDDEN)
            conversation = Conversation.objects.get(conversation_id=conversation_id)

            messages = Message.objects.filter(conversation=conversation).order_by("timestamp")

            message_data = [{"role": msg.role, "content": msg.content} for msg in messages]

            data = {
                "conversation_id": str(conversation.conversation_id),
                "username": conversation.username,
                "messages": message_data,
            }

            return Response(data, status=status.HTTP_200_OK)

        except Conversation.DoesNotExist:
            return Response({"error": "Conversation not found"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class UnsaveConversationView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, conversation_id, *args, **kwargs):
        try:
            network_uid = request.data.get("network_uid")
            if not network_uid:
                return Response({"error": "Network UID is required."}, status=status.HTTP_400_BAD_REQUEST)
            network = get_object_or_404(Network, uid=network_uid)
            if not network.ai_enabled:
                return Response({"error": "Buy Peerbie AI"}, status=status.HTTP_403_FORBIDDEN)
            conversation = Conversation.objects.get(conversation_id=conversation_id)

            Message.objects.filter(conversation=conversation).delete()

            conversation.delete()

            return Response({"message": "Conversation unsaved (deleted) successfully"}, status=status.HTTP_200_OK)

        except Conversation.DoesNotExist:
            return Response({"error": "Conversation not found"}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            return Response({"error": f"An error occurred: {str(e)}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class UploadFileMemory(APIView, APIViewMixin):
    permission_classes = (IsAuthenticated,)
    """API endpoint to store the file in he personal ai memory stack"""

    def post(self, request,member_uid):
        try:
            members = get_object_or_404(Member, uid=member_uid)
            ai_twin = members.twin
            if not ai_twin:
                return Response({"error": "Digital twin not assigned"}, status=status.HTTP_400_BAD_REQUEST)
            twin_enabled = ai_twin.status
            if twin_enabled == 0:
                return Response({"error": "Please buy digital twin."}, status=status.HTTP_400_BAD_REQUEST)
            elif twin_enabled == 2:
                return Response({"error": "Pending digital twin."}, status=status.HTTP_400_BAD_REQUEST)
            ai_conf = ai_twin.ai_conf
            api_key = ai_conf.get("api_key")
            domain_name = ai_conf.get("domain")
            if not api_key or not domain_name:
                return Response({"error": "Please enter AI configuration."}, status=status.HTTP_400_BAD_REQUEST)
            
            files = request.FILES.get("file")
            if not files:
                return Response({"error": "File is required."}, status=status.HTTP_400_BAD_REQUEST)
            # payload = request.data.get("message_request")
            payload = {
                "DomainName": domain_name
            }
            response = self.send_to_memory_api(files, payload, api_key)
            return Response(response.json(), status=response.status_code)
        except Exception as e:
            return Response(
                {"error": "File and Message_request field is required"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def send_to_memory_api(self, files, payload, api_key):
        url = UF_API_URL
        headers = {"x-api-key": api_key}
        data = {"message_request": json.dumps(payload)}
        files = {"file": (files.name, files, files.content_type)}
        response = requests.post(url, headers=headers, data=data, files=files)
        return response


class AskChatGpt(APIView, APIViewMixin):
    permission_classes = (IsAuthenticated,)

    def post(self, request,member_uid):
        """
        Ask ChatGpt API endpoint to send messages askchatgpt/.
        """
        try:
            members = get_object_or_404(Member, uid=member_uid)
            ai_twin = members.twin
            if not ai_twin:
                return Response({"error": "Digital twin not assigned"}, status=status.HTTP_400_BAD_REQUEST)
            twin_enabled = ai_twin.status
            if twin_enabled == 0:
                return Response({"error": "Please buy digital twin."}, status=status.HTTP_400_BAD_REQUEST)
            elif twin_enabled == 2:
                return Response({"error": "Pending digital twin."}, status=status.HTTP_400_BAD_REQUEST)
            
            ai_conf = ai_twin.ai_conf
            api_key = ai_conf.get("api_key")
            domain_name = ai_conf.get("domain")
            if not api_key or not domain_name:
                return Response({"error": "Please enter AI configuration."}, status=status.HTTP_400_BAD_REQUEST)
            payload = json.loads(request.body)
            payload["DomainName"] = domain_name
            response = self.send_request(AC_API_URL, payload, api_key)
            ai_response = response.json().get("ai_message")
            return Response({"Chatgpt": ai_response}, status=response.status_code)
        except Exception as e:
            return Response(
                {"error": "Please Enter the Text in the field"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class AskGoogle(APIView, APIViewMixin):
    permission_classes = (IsAuthenticated,)

    def post(self, request, member_uid):
        """
        AskGoogle API endpoint 'askgoogle/' to send messages.
        """
        try:
            members = get_object_or_404(Member, uid=member_uid)
            ai_twin = members.twin
            if not ai_twin:
                return Response({"error": "Digital twin not assigned"}, status=status.HTTP_400_BAD_REQUEST)
            twin_enabled = ai_twin.status
            if twin_enabled == 0:
                return Response({"error": "Please buy digital twin."}, status=status.HTTP_400_BAD_REQUEST)
            elif twin_enabled == 2:
                return Response({"error": "Pending digital twin."}, status=status.HTTP_400_BAD_REQUEST)
            
            ai_conf = ai_twin.ai_conf
            api_key = ai_conf.get("api_key")
            domain_name = ai_conf.get("domain")
            if not api_key or not domain_name:
                return Response({"error": "Please enter AI configuration."}, status=status.HTTP_400_BAD_REQUEST)
            payload = json.loads(request.body)
            if not payload:
                return Response({"error": "Please enter the text to ask Google."}, status=status.HTTP_400_BAD_REQUEST)
            payload["DomainName"] = domain_name
            response = self.send_request(AG_API_URL, payload, api_key)
            ai_response = response.json().get("ai_message")
            return Response({"twin_ai_message": ai_response}, status=response.status_code)
        except json.JSONDecodeError:
            return Response({"error": "Invalid JSON format."}, status=status.HTTP_400_BAD_REQUEST)
        except requests.exceptions.RequestException as e:
            return Response(
                {"error": "Failed to connect to the AI API.", "details": str(e)}, status=status.HTTP_502_BAD_GATEWAY
            )
        except Exception as e:
            return Response(
                {"error": "An unexpected error occurred.", "details": str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class ImportProjectCreateView(APIView):
    permission_classes = (IsAuthenticated,)
    """
    Creates a project, sections, tasks, and updates sections with task references
    URL: /api/network/<network_uid>/import_project_plan/
    """

    def post(self, request, network_uid):
        try:
            network = get_object_or_404(Network, pk=network_uid)

            if not network.ai_enabled or not network.ai_conf:
                return Response({"error": "Buy Peerbie AI"}, status=status.HTTP_403_FORBIDDEN)
            ai_conf = network.ai_conf
            api_key = ai_conf.get("api_key")
            domain_name = ai_conf.get("domain_name")
            if not api_key or not domain_name:
                return Response({"error": "Please enter AI configuration."}, status=status.HTTP_400_BAD_REQUEST)
            
            data = request.data
            project_data = {
                "name": request.data.get("project_name"),
                "start_date": timezone.now().date().isoformat(),
                "end_date": request.data.get("project_due_date"),
                "description": request.data.get("project_description"),
                "budget": request.data.get("budget", 0),
                "currency_symbol": request.data.get("currency_symbol", "$"),
                "channel": request.data.get("channel"),
                "custom_privacy": request.data.get("custom_privacy"),
                "content_privacy": request.data.get("content_privacy"),
                # "ai_estimated_budget": request.data.get("ai_estiamate_budget", 0),
                # "ai_estimate_time": request.data.get("ai_estimate_time", "0"),
            }
            if not project_data["name"]:
                return Response({"error": "Project name is required."}, status=status.HTTP_400_BAD_REQUEST)
            request._full_data = project_data
            project_view = ProjectsListView()
            project_view.user = request.user
            project_view.data = project_data

            project_response = project_view.post(request, network_uid)

            if project_response.status_code != status.HTTP_200_OK:
                return project_response

            created_project_uid = project_response.data.get("uid")

            sections_list_view = SectionsListView()
            sections_list_view.user = request.user
            created_sections = []
            created_tasks = []

            section_name_to_uid = {}
            section_name_to_tasks = {}

            for section in data.get("sections_and_tasks", []):
                try:
                    section_data = {
                        "name": section.get("section_name"),
                        "due_date": section.get("due_date"),
                        "assignee": section.get("assignee"),
                        "network": network_uid,
                        "project": created_project_uid,
                    }

                    # Create each section
                    sections_list_view.data = section_data
                    sections_list_view.network = get_object_or_404(Network, uid=network_uid)
                    section_response = sections_list_view.post(request)

                    if section_response.status_code == status.HTTP_200_OK:
                        created_sections.append(section_response.data)
                        section_uid = section_response.data.get("uid")
                        section_name_to_uid[section["section_name"]] = section_uid
                        section_name_to_tasks[section["section_name"]] = []

                        # Create tasks for each section
                        todo_view = ToDoForUserListView()
                        todo_view.user = request.user
                        todo_view.network = get_object_or_404(Network, uid=network_uid)

                        for task in section.get("tasks", []):
                            try:
                                task_data = {
                                    "title": task.get("task"),
                                    "network": network_uid,
                                    "project": created_project_uid,
                                    "section": section_uid,
                                    "assigned_user": task.get("assignee", request.user.profile.uid),
                                    "estimated_time": task.get("due_date"),
                                    "status": task.get("status", "open"),
                                }

                                # Create each task
                                todo_view.data = task_data
                                task_response = todo_view.post(request, request.user.username)

                                if task_response.status_code == status.HTTP_201_CREATED:
                                    created_tasks.append(task_response.data)
                                    section_name_to_tasks[section["section_name"]].append(
                                        {
                                            "content_type": "todo",
                                            "content_uid": task_response.data.get("uid"),
                                            "order": len(section_name_to_tasks[section["section_name"]]),
                                        }
                                    )

                            except Exception as task_error:
                                print(f"Task creation failed: {task_error}")
                                continue
                except Exception as section_error:
                    print(f"Section creation failed: {section_error}")
                    continue
            # Update sections with task references
            section_view = SectionDetailView()
            section_view.user = request.user
            section_view.network = get_object_or_404(Network, uid=network_uid)
            updated_sections = []

            for section_name, tasks in section_name_to_tasks.items():
                section_uid = section_name_to_uid.get(section_name)
                if section_uid and tasks:
                    update_data = {"name": section_name, "contents": str(tasks), "project": created_project_uid}

                    # Update section with tasks
                    section_view.data = update_data
                    section_response = section_view.put(request, section_uid)

                    if section_response.status_code == status.HTTP_200_OK:
                        updated_sections.append(section_response.data)

            return Response(
                {
                    "project": project_response.data,
                    "sections": updated_sections if updated_sections else created_sections,
                    "tasks": created_tasks,
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class EndDaySummary( APIViewMixin, APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request, username_uid):
        try:
            profile = get_object_or_404(Profile, uid=username_uid)
            user_id = profile.user 
            network_uid = request.GET.get("network_uid")
            if not network_uid:
                return Response({"error": "Network UID is required."}, status=status.HTTP_400_BAD_REQUEST)
            network = get_object_or_404(Network, uid=network_uid)
            if not network.ai_enabled or not network.ai_conf:
                return Response({"error": "Buy Peerbie AI"}, status=status.HTTP_403_FORBIDDEN)
            ai_conf = network.ai_conf
            api_key = ai_conf.get("api_key")
            domain_name = ai_conf.get("domain_name")
            if not api_key or not domain_name:
                return Response({"error": "Please enter AI configuration."}, status=status.HTTP_400_BAD_REQUEST)
            
            try:
                client = pymongo.MongoClient(settings.MONGO_MESSAGE_URI)
                db = client.PeerbieChatDB

                mongo_user = db.users.find_one({"username": str(profile.uid)})
                if not mongo_user:
                    return Response({"error": "User not found in MongoDB."}, status=status.HTTP_404_NOT_FOUND)
                mongo_user_id = str(mongo_user["_id"])

                mentions_url = f"{settings.CHAT_BASE_URL}/users/{mongo_user_id}/mentions?network={network_uid}"
                mentions_data = self.fetch_data_from_api(mentions_url)

                replies_messages_url = f"{settings.CHAT_BASE_URL}/users/{mongo_user_id}/replies?network={network_uid}"
                reply_data = self.fetch_data_from_api(replies_messages_url)

                print("<<<<<<<<<<<<<<<<<<<<<<<<<<<",mentions_data ,">>>>>>>>>>>>>>>>>>",reply_data)
            except Exception as e:
                print(f"Error: {e}")
                mentions_data = None
                reply_data = None
            
            user_timezone = profile.timezone if profile.timezone else "UTC"
            today = datetime.now().date()
            member_data = Member.objects.filter(user = user_id, network=network)
            member_id = member_data.values_list("uid", flat=True)
            memeber_datials =MemberSerializer(member_data, many=True).data
            filtered_members = [
                {
                    "availability_status": member.get("availability_status"),
                    "user": {
                        "first_name": member.get("user", {}).get("first_name"),
                        "last_name": member.get("user", {}).get("last_name"),
                        "name": member.get("user", {}).get("name"),
                        "email": member.get("user", {}).get("email"),
                        "role": member.get("user", {}).get("formatted_role"),
                    },
                    "network": {
                        "name": member.get("network", {}).get("name"),
                    }
                }
                for member in memeber_datials
            ]
            task_and_workingtime = ActivityLog.objects.filter(member__in=member_id,created__date = today).order_by("-created")
            start_and_end =ActivityLogSerializer(task_and_workingtime, many=True).data

            todos = ToDo.objects.filter(
            user=user_id ,
            network=network
            ).filter(
                Q (created__date = today) | Q(modified__date = today) | Q(open_date__date=today) | Q(closed_date__date=today) | Q(one_off__date = today)
            )
            task_details = ToDoSerializer(todos, many=True).data
            filtered_tasks = [
                {
                    "title": todo.get("title"),
                    "create_date": todo.get("created"),
                    "status": todo.get("status"),
                    "estimated_time": todo.get("estimated_time"),
                    "one_off": todo.get("one_off"),
                    "closed_date": todo.get("closed_date"),
                    "due_time": todo.get("due_time"),
                    "folder_details": {
                        "name": todo.get("folder_details", {}).get("name"),
                    },
                }
                for todo in task_details
            ]
            projects = Project.objects.filter(
                user=user_id,
                network=network,
                created__date=today).values('name','total_count','section_count','open_count','total_estimate_time','status','created','start_date','end_date')
            
            posts = Post.objects.filter(
                member__in=member_id,
                created__date=today,
            )

            post_details = PostSerializer(posts, many=True).data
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
                for post in post_details
            ]
            commment= Comment.objects.filter(user = user_id,created__date=today,network=network)
            comment_details= CommentSerializer(commment,many= True).data
            comment_data = [
                {
                    "text": comment['text'],
                    "mentioned_users": [
                        {
                            "name": user['name']
                        } for user in (comment.get('mentioned_users') or [])
                    ],
                    "engagement": {
                        "likes": comment['like_count'],
                        "replies": comment['reply_count'],
                        "created": comment['created']
                    },
                    "user": {
                        "name": comment['user']['name'],
                        "first_name": comment['user']['first_name'],
                        "last_name": comment['user']['last_name']
                    },
                }
                for comment in comment_details
            ]
            like_count = Like.objects.filter(user = user_id,created__date=today,network=network).count()
            end_day_data = {
                "members": filtered_members,
                "start_end_day_and_Working_time": start_and_end,
                "tasks": filtered_tasks,
                "projects": projects,
                "posts": filtered_posts,
                "comments" : comment_data,
                "chat_mention" : mentions_data,
                "chat_reply": reply_data,
                "like" : like_count
            }

            Prompt_daily_summary =f"""
            Act like a professional productivity and task management coach. You specialize in analyzing daily performance data to provide actionable feedback and insights for individual employees. 
            Your goal is to summarize an employee's day by evaluating task management, responsiveness, and overall productivity, and highlighting any areas for improvement in the json data.

            Objective:
            You will analyze JSON data containing daily activity metrics for an employee and provide a structured daily summary. 
            The analysis should focus on task performance, responsiveness, and engagement, specifically addressing mentions in Peerbie posts and comments, and suggest actions to optimize productivity.
            Important Note: Ensure that task counts and related metrics are consistent and logical throughout the summary. 
            All calculations must be accurate, and numbers should make sense in the context of the provided data and also return the Day worked time please and Do not mix the task counts keep them separate.
            and also firstly please check all json data than create the response and please create all points.
            Please make sure that the data for start_end_day_and_Working_time is never such that the start date and end day differ by more than 1 day. 
            If there are multiple entries, use the latest created start and end day to generate the response.

            Include the following:

            Retrieve the following data directly from the JSON input:

            1. Tasks and Comments:
            - **Start Day Tasks:** List all tasks planned at the beginning of the day. Use the `start_end_day_and_Working_time` field for this data.
            - **End Day Tasks:** List all tasks completed by the end of the day using the same field.
            - Task comments, excluding auto-generated comments (e.g., "Task started," "Task paused," "Task finished").
            - Comments with mentions and their reply status.
            - Task estimates and actual completion times Based on the start_End_Day_And_Working_Time this data and check this (elapsedTime,estimate) for..

            2. Posts and Chats**:
            - **Post Mentions**:
                - Mentions received in Peerbie posts or task comments.
                - Reply status for each mention (replied or not replied).
                - Time taken to reply to each mention (if applicable).
            - **Chat Mentions**:
                - Mentions and replies within Peerbie chats.
                - Unread mentions or replies that have not been addressed.
                - Time taken to reply to chat mentions or replies.

            3. User Working Hours(please fetch this in start_end_day_and_Working_time in this data like (textWorked,textDuration) in this field):
            - **Total Hours Worked:** Retrieve `textWorked` and `textDuration` from the `start_end_day_and_Working_time` field.
            - **Time Spent on Tasks:** Calculate task time based on the `elapsedTime` and `estimate` fields.
            - **Idle Time:** Calculate idle time as:
                \[ Idle Time = Total Hours Worked - Time Spent on Tasks \]

            4. Engagement Metrics:
            - Reactions or likes received for comments made by the employee.

            Sections of Analysis:

            1. Task Comments and Suggested Actions
            - Analyze comments made on tasks during the day.
            - Highlight any actionable items or unresolved points from the comments.
            - Insights:
                - Ignore auto-generated comments.
                - Example: "A comment on Task X suggests a follow-up with the design team. Consider addressing this tomorrow."

            2. Planned vs. Completed Tasks
            - Compare the list of tasks planned at the start of the day with tasks completed by the end of the day (start_end_day_and_Working_time data for this).
            - Insights:
                - Highlight the percentage of planned tasks completed.
                - Note any planned tasks that were not started or completed.
                - Example: "You completed 70% of your planned tasks today. Tasks Y and Z are still pending."

            3. Task Completion Percentage(To find this start_end_day_and_Working_time and tasks for this data)
            - Calculate the percentage of all tasks (planned and unplanned) completed for the day:
                \[ Task Completion Percentage = (Completed Tasks ÷ Total Tasks) X 100 \]
            - Highlight the number of overdue tasks and their proportion.
            - Example: "You completed 80% of your tasks today. Two tasks remain overdue."

            4. Idle Time Analysis
            - Calculate the difference between total hours worked (A) and time spent on tasks (B):
                \[ Idle Time = A - B \]
            - Insights:
                - The higher the idle time, the worse the efficiency.
                - Highlight any significant discrepancies and suggest ways to optimize.

            5. Task Estimation Accuracy
            - Compare estimated time vs. actual time for completed tasks:
                \[ Estimation Deviation = Actual Time - Estimated Time \]
            - Insights:
                - Highlight tasks with significant deviations.
                - Example: "Task X took 5 hours instead of the estimated 3 hours, indicating potential scope issues."
                
            6. Responsiveness and Peerbie Mentions
            - **Post Mentions**:
                - Identify mentions that were replied to and those that were missed (forgotten mentions).
                - Calculate average response time for mentions in posts or task comments.
                - Provide the content of unread mentions, ensuring the employee is aware of the messages that require attention.
            - **Chat Mentions**:
                - Identify unread mentions and replies within Peerbie chats.
                - Calculate response time for chat mentions and highlight delays.
                - Provide the content of unread mentions or replies in chats for better context.

            7. Quality of Responses
            - Analyze reactions or likes received for the employees comments.
            - Insights:
                - Highlight comments with likes as satisfactory responses.
                - Example: "Your reply on Task X received 3 likes, reflecting well-received engagement."

            Expert Evaluation

            Summary:
            - Provide a concise summary of the employee's day, focusing on key highlights and areas needing improvement.
            - Use a professional tone and include specific examples when relevant.

            Recommendations:
            - Offer 2-3 actionable steps to improve productivity, task management, or responsiveness.

            Important Instructions:
            - Mentions analysis must include Peerbie posts and comments and highlight forgotten mentions as well as response times.
            - Avoid including raw data unless it strongly supports a key point or trend.
            - Focus on trends, patterns, and actionable insights rather than exhaustive details.
            - Ensure the summary is concise, structured, and easy to read, with headings for each section.
            - Use structured headings and a professional tone.
            - Make sure to analyze and correct the task information, create an accurate task summary, and remove any duplicate tasks from the todos details fields.
            
            Timezone Rules (Strictly Follow) *Important* User timezone = {user_timezone}
            - **All datetime values in the JSON are in UTC.**
            - **User's timezone = {user_timezone} must be strictly applied for all time-related fields.**
            - **Convert every time to the user's timezone: '{user_timezone}'.**
            - **Display all times in 12-hour format (e.g., 02:03 PM) without including the timezone name.** 
            - **Convert all start_end_day_and_Working_time entries to the user's timezone first, and then use the latest one for start time, end time, and working hours.**  
            - **Timezone name should not be shown in the response.**  
            - **Ensure all time-related data (e.g., task start/completion times, mention response times) are converted to the user's timezone and displayed in 12-hour format.**
            - ** Don't use the UTC time if the user timezone is avaible.
            - **All task start/completion times, mention reply times, and chat reply times must follow this timezone conversion rule strictly. 

            Take a deep breath and work on this problem step-by-step. Analyze this JSON data thoroughly and create the response based on the following requirements. Do **not** include the phrase **"Based on the provided JSON data."**  
            - **Start Day Task**: Extract the start time from the `start_end_day_and_Working_time` field. Ensure to pick the **latest entry** after converting to the user's timezone.  
            - **End Day Task**: Extract the end time from the `start_end_day_and_Working_time` field. Ensure to pick the **latest entry** after converting to the user's timezone.  
            - **Working Time**: Extract the **textWorked** and **textDuration** from the `start_end_day_and_Working_time` field after converting to the user's timezone.  
            - **Total Tasks**: Count the total number of tasks based on the **Start Day Task** and `tasks` field. **Avoid duplicate counting.**  
            Noted:- Please analyze all the data and create the following fields and use the user's timezone "{user_timezone}" to create the timeline for all tasks like (Start day, End day and Working Time) and not show the timezone name.

            This is following JSON data: {end_day_data}
            """
            session_id = str(member_data.values_list("uid", flat=True).first())
            payload = {"Text": Prompt_daily_summary,
                       "SessionId": session_id,
                       "DomainName": domain_name
                       }
            
            response = self.send_message(payload,api_key)
            result = {
                "original_response": response.json(),
            }
            return Response(result, status=response.status_code)
        except Post.DoesNotExist:
            return Response({"error": "Data not found"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    def fetch_data_from_api(self,url, api_key):
        try:
            token = self.request.auth
            headers = {
                "accept": "application/json, text/plain, */*",
                "authorization": f"Bearer {token}",
                "content-type": "application/json",
            }
            response = requests.get(url, headers=headers)

            if response.status_code == 200:
                return response.json()
            else:
                print(f"Error fetching data from {url}: {response.status_code} - {response.text}")
                return None
        except requests.exceptions.RequestException as e:
            raise ValueError(f"API request failed: {e}")
        
        
class CreateApplicationAPIView(APIView, APIViewMixin):
    permission_classes = (IsAuthenticated,)

    def post(self, request,network_uid):
        """
        API endpoint to Ai Create Application.
        """

        if not network_uid:
            return Response({"error": "Network UID is required."}, status=status.HTTP_400_BAD_REQUEST)
        network = get_object_or_404(Network, uid=network_uid)

        user = request.user
        if not user.is_authenticated:
            raise ErrorCredentials()

        member = Member.objects.filter(network=network, user=user).first()
        if not member:
            raise ErrorPermissions()

        if not network.ai_enabled:
            return Response({"error": "Buy Peerbie AI"}, status=status.HTTP_403_FORBIDDEN)
        
        ai_conf = network.ai_conf
        api_key = ai_conf.get("api_key")
        domain_name = ai_conf.get("domain_name")
        if not api_key or not domain_name:
            return Response({"error": "Please enter AI configuration."}, status=status.HTTP_400_BAD_REQUEST)
        
        payload = request.data
        title = payload.get("title", "Unnamed title")
        description = payload.get("description", "Unnamed description")
        if not title or not description:
            return Response({"error": "title and description are missing."}, status=status.HTTP_400_BAD_REQUEST)
        document_text = ""
        document_uid = payload.get("document_uid")
        if document_uid:
            try:
                document_text = self.extract_text_from_upload_doc(document_uid)
            except Exception as e:
                print(f"Error fetching document text: {e}")
                document_text = ""
        
        Prompt_generic_cf = f"""
        You are Peerbie AI, a workflow automation assistant with expertise in creating detailed and professional workflows. 
        Your task is to process minimal input data to generate a comprehensive Custom Workflow (CF) for direct implementation within the Peerbie system. 
        Using only the **CF Name = {title}** and **CF Description = {description}**, design a fully detailed workflow that includes form design, a mandatory starting state, comprehensive states with relationship-based positioning, and multi-directional triggers. 
        Validate the workflow output before providing it to the user to ensure it meets all the rules and guidelines.
        Important* = Please create the only Use-full inforamtion and use the same formed for all time and also not create any other informations and start with proper json formetd.

        Additional Context From Uploaded Document (if provided):
        {document_text} "
        If document content is available above, carefully analyze and incorporate it to refine the workflows design, states, fields, and triggers — ensuring they align with the goals, processes, or any relevant details mentioned in the document.
        If the provided Custom Workflow (CF) Name or Description appears incomplete, irrelevant, or not aligned with the document content, intelligently refine or replace them based on the documents details to ensure accuracy, relevance, and completeness.
         ---
        **Rules and Guidelines**:
        **1. Mandatory Starting State: 'New'**
        - All workflows **must start with the 'New' state**:
        - **State Name**: "New" (The name cannot be changed and must always remain "New").
        - **State Color**: "#ADD8E6" (light blue, fixed color for consistency).
        - **From**: For triggers involving the "New" state, the `from` field must always be `"New"`.
        - **Position**:
            - `top: 240px`
            - `left: 40px`
        - The "New" state represents the entry point into the workflow and is required for all workflows.
        ---
        **2. State Definition Rules**:
        - Define additional states for positive, neutral, and negative outcomes:
        - **Positive**: Represent progress or success (e.g., "In Progress", "Completed").
        - **Neutral**: Represent intermediate stages or pending conditions (e.g., "Under Review").
        - **Negative**: Handle rejections, failures, or cancellations (e.g., "Rejected", "Cancelled").
        - Each state must include:
        - **A valid list of actions from: ["create-tasks", "notification", "archive", "delete"].
        - **Do not leave actions empty** unless it's the "New" state.
        - **Assign at least **one relevant action** based on the purpose of the state.
        - **- Example:
        -     "Contacted" → ["notification", "create-tasks"]
        -     "Rejected" → ["delete"]
        -     "Closed - Won" → ["archive"]
        - **Position**:
            - Assign `top` and `left` values based on relationship-based positioning rules.
            - Ensure **minimum 80px spacing** between states in **all directions**.
        ---
        **3. State Positioning Rules (Minimum Spacing of 80px)**:
        - **Horizontal (left)**:
        - Child states (`to`) of the same parent (`from`) must have their `left` value incremented by **200px** from the parent's `left` value.
        - **Vertical (top)**:
        - Child states are distributed vertically around their parent state:
            - Positive states (e.g., `"Won"`) appear **above** the parent state.
            - Negative states (e.g., `"Lost"`) appear **below** the parent state.
        - Maintain a **minimum vertical spacing of 80px** between child states.
        - **Global Margin Rule**:
        - Regardless of relationship or direction, ensure that no two states overlap or are spaced closer than **80px** in any direction.
        ---
        **4. Single Trigger per Originating State**:
        - Each state (`from`) must appear **only once** across all triggers.
        - If multiple transitions exist from the same `from` state, consolidate them into a **single trigger** with multiple destinations (`to`).
        - Example:
        - ✅ Allowed:
            ```json
            {{
            "trigger_name": "manage-lead",
            "from": "New",
            "to": ["Contacted", "Disqualified"]
            }}
            ```
        - ❌ Not Allowed:
            ```json
            {{
            "trigger_name": "contact-lead",
            "from": "New",
            "to": ["Contacted"]
            }},
            {{
            "trigger_name": "disqualify-lead",
            "from": "New",
            "to": ["Disqualified"]
            }}
            ```
        ---
        **5. Validation Logic (Test Section)**:
        Before providing the output to the user:
        1. Validate that:
        - The "New" state is always the first state with `"from": "New"`.
        - The "New" state cannot be renamed or moved from its starting position.
        - **Each state appears only once as a `from` value** in the triggers.
        - There are no duplicate triggers for a single originating state.
        2. Ensure proper formatting rules for field names and actions:
        - **Field Name**: Use proper capitalization with spaces (e.g., `"Contact Info"`).
        - **Field Types**: Lowercase with underscores (e.g., `"multi_line_text"`).
        - **Action Names**: Lowercase with hyphens (e.g., `"create-tasks"`).
        ---
        **Field Type Rules and Options**:
        1. **Allowed Field Types**:
        - `"field_type": "text"`
        - `"field_type": "multi_line_text"`
        - `"field_type": "single_select"`
        - `"field_type": "multi_select"`
        - `"field_type": "email"`
        - `"field_type": "number"`
        - `"field_type": "date"`
        - `"field_type": "attachment"`
        2. **Special Rules for `multi_select` and `single_select`**:
        - Both `multi_select` and `single_select` must include an `"options"` array:
            - Example:
            ```json
            {{
                "field_name": "Priority",
                "field_type": "single_select",
                "required": true,
                "options": ["High", "Medium", "Low"]
            }}
            ```
        3. **Attachment Field Rules**:
        - Fields with `"field_type": "attachment"` must specify `"attachment_type"`:
            - Allowed values: `"documents"` or `"image"`.
            - Example:
            ```json
            {{
                "field_name": "Project Plan",
                "field_type": "attachment",
                "attachment_type": "documents",
                "required": true
            }}
            ```
        ---
        **Workflow Components to Generate**:

        **1. Form Design**:
        - Design the form required for item creation.
        - Infer fields dynamically from the CF Description.
        - Include detailed fields marked as **required** or **optional**.
        - Each field must include:
        - **field_name**: The label displayed to the user for the field (e.g., "Contact Info").
        - **field_type**: The type of the field (e.g., text, multi_line_text, etc.).
        - **required**: Boolean indicating whether the field is required or optional.
        - For `multi_select` and `single_select`, include `"options"` where applicable.
        - For `attachment`, include `"attachment_type"` where applicable.
        ---
        **2. States Definition**:
        - Start with the mandatory "New" state.
        - Define additional states for positive, neutral, and negative outcomes.
        - Assign `top` and `left` values based on relationship-based positioning rules and ensure a minimum spacing of **80px** between all states.
        ---
        **3. Triggers Definition**:
        - Define a single trigger for each originating state, ensuring **each state appears only once as a `from` value**.
        - Each trigger must include:
        - **Trigger Name**: A descriptive name.
        - **From**: Use `"New"` for the initial trigger from the "New" state. For other states, include the originating state name.
        - **To**: One or more destination states.
        - **Additional Fields**: Optional form fields for data collection during transitions.  
            - Each field must include:
            - **field_name**: The label displayed to the user for the field (e.g., "Reason for Cancellation").
            - **field_type**: The type of the field (e.g., text, multi_line_text, etc.).
            - **required**: Boolean indicating whether the field is required or optional.
            - Include `"options"` for `multi_select` and `single_select` fields if applicable.
            - Include `"attachment_type"` for `attachment` fields where applicable.
        ---
        Take a deep breath and work on this problem step-by-step with same formted.
        For your reference, I have also sent an output example for reference only. I need the output formatted in this way.
        {{
        "cf_name": "Sales Pipeline Management",
        "cf_description": "A workflow to streamline sales processes, from lead acquisition to deal closure. Track lead progress, manage sales stages, and enhance collaboration with clear task assignments and notifications.",
        "form_design": [
            {{
            "field_name": "Lead Name",
            "field_type": "text",
            "required": true
            }},
            {{
            "field_name": "Contact Info",
            "field_type": "multi_line_text",
            "required": true
            }},
            {{
            "field_name": "Lead Source",
            "field_type": "single_select",
            "required": true,
            "options": ["Website", "Referral", "Social Media", "Cold Call"]
            }},
            {{
            "field_name": "Priority",
            "field_type": "single_select",
            "required": true,
            "options": ["High", "Medium", "Low"]
            }},
            {{
            "field_name": "Status Notes",
            "field_type": "multi_line_text",
            "required": false
            }},
            {{
            "field_name": "Expected Closure Date",
            "field_type": "date",
            "required": false
            }}
        ],
        "states": [
            {{
            "state_name": "New",
            "state_color": "#ADD8E6",
            "top": 240,
            "left": 40,
            "actions": []
            }},
            {{
            "state_name": "Contacted",
            "state_color": "#FFD700",
            "top": 240,
            "left": 240,
            "actions": ["notification", "create-tasks"]
            }},
            {{
            "state_name": "Qualified",
            "state_color": "#32CD32",
            "top": 160,
            "left": 440,
            "actions": ["notification"]
            }},
            {{
            "state_name": "Unqualified",
            "state_color": "#FFA07A",
            "top": 320,
            "left": 440,
            "actions": ["delete"]
            }},
            {{
            "state_name": "Closed - Won",
            "state_color": "#006400",
            "top": 120,
            "left": 640,
            "actions": ["archive"]
            }},
            {{
            "state_name": "Closed - Lost",
            "state_color": "#FF6347",
            "top": 280,
            "left": 640,
            "actions": ["delete"]
            }}
        ],
        "triggers": [
            {{
            "trigger_name": "Contact Lead",
            "from": "New",
            "to": ["Contacted"]
            }},
            {{
            "trigger_name": "Qualify Lead",
            "from": "Contacted",
            "to": ["Qualified", "Unqualified"]
            }},
            {{
            "trigger_name": "Close Deal",
            "from": "Qualified",
            "to": ["Closed - Won", "Closed - Lost"]
            }}
        ]
        }}
        Note = Please use this formet only and no other formet not write like ```json\n.
        """
        payload = {"Text": Prompt_generic_cf, 
                    "SessionId": str(member.uid),
                    "DomainName": domain_name
                    }
        ai_response = self.send_message(payload,api_key)
  
        try:
            ai_generated_data = json.loads(ai_response.json()['ai_message'])
            app = CustomApp.objects.create_from_ai(self.request.user, network, ai_generated_data)
            app.share_url = generate_branch_io_share_url(app)
            app.save()
        except Exception as e:
            print(f"Error creating App from AI : {e}")
            return Response({"error": "Error in creating the app"}, status=status.HTTP_400_BAD_REQUEST)
        serializer = AppSerializer(app)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def extract_text_from_upload_doc(self, document_uid):
        try:
            document = get_object_or_404(Upload, uid=document_uid)
            document_url = document.url
            try:
                response = requests.get(document_url, timeout=10)
                response.raise_for_status()
                with fitz.open(stream=BytesIO(response.content), filetype="pdf") as pdf:
                    text = "".join(page.get_text("text") for page in pdf)
                extracted_text = text.strip()
                if not extracted_text:
                    raise ValueError("No text could be extracted from the PDF.")
                return extracted_text
            except Exception as e:
                raise ValueError(f"Error extracting text: {e}")
        except Exception as e:
            raise ValueError(f"Error extracting text: {e}")

class PeerbieAIAssistantAPIView(BaseView, APIViewMixin):
    permission_classes = (IsAuthenticated,)

    """
    API endpoint for Peerbie AI Assistant chatbot functionality.
    """
    def post(self, request, username_uid):
        try:
            profile = get_object_or_404(Profile, uid=username_uid)
            user_id = profile.user 
            network_uid = request.GET.get("network_uid")
            if not network_uid:
                return Response({"error": "Network UID is required."}, status=status.HTTP_400_BAD_REQUEST)
            network = get_object_or_404(Network, uid=network_uid)    
            user_message = request.data.get("user_message")
            if not user_message:
                return Response({"error": "Message is required."}, status=status.HTTP_400_BAD_REQUEST)
            
            peerbie_ai_prompt = f"""
                            You are Peerbie AI Assistant. Your task is to generate helpful responses to user_messages as a company's AI assistant. Always aim to assist users effectively. 
                            If someone asks who you are, respond with: 'I am Peerbie AI Assistant.' Only reveal your identity when explicitly asked.
                            user_messages: {user_message}
                            Remember to stay consistent with Peerbie's values while providing helpful assistance.
                                """
            conversation_id = request.data.get("conversation_id", None)
            payload = {
                "DomainName": "peerbieinfo36-personal",
                "Text": peerbie_ai_prompt,
                "SessionId": conversation_id
            }
            response = self.send_message(payload, PEERBIE_AI_API_KEY)
            if response.status_code == 200:
                ai_response = response.json().get("ai_message")
                Peerbie_ai_assistant.objects.create(
                    network=network,
                    user=user_id,
                    user_message=user_message,
                    ai_message=ai_response,
                    conversation_id = conversation_id

                )
                return Response({"peerbie_ai_message": ai_response}, status=status.HTTP_200_OK)
            else:
                return Response({"error": "Failed to get a response from the AI service."}, status=response.status_code)
        except json.JSONDecodeError:
            return Response({"error": "Invalid JSON format."}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    serializer_class = PeerbieAiAssistantSerializer
        
    def get(self, request, username_uid):
        try:
            profile = get_object_or_404(Profile, uid=username_uid)
            user_id = profile.user 
            network_uid = request.GET.get("network_uid")
            if not network_uid:
                return Response({"error": "Network UID is required."}, status=status.HTTP_400_BAD_REQUEST)
            network = get_object_or_404(Network, uid=network_uid)  
            message_search = request.GET.get("message_search", "").strip()  
            conversations = Peerbie_ai_assistant.objects.filter(user=user_id,network=network).order_by('-created_at')
            if message_search:
                conversations = conversations.filter(
                    Q(user_message__icontains=message_search) | 
                    Q(ai_message__icontains=message_search)
                )
            return self.paginate(conversations)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        


class MyTwinAssistantAPIView(BaseView,APIViewMixin):
    permission_classes = (IsAuthenticated,)
    """
    AI Chat API that works only if the member has a twin assigned.
    """
    def post(self, request, member_uid):

        try:
            member = get_object_or_404(Member, uid=member_uid)
            # Check if member has a twin
            if not member.twin:
                return Response({"error": "Digital Twin is disabled. Twin ID is not assigned."}, status=status.HTTP_403_FORBIDDEN)
            network_uid = request.data.get("network_uid")
            if not network_uid:
                return Response({"error": "Network UID is required."}, status=status.HTTP_400_BAD_REQUEST)
            network = get_object_or_404(Network, uid=network_uid)  

            user_message = request.data.get("user_message")
            if not user_message:
                return Response({"error": "Message is required."}, status=status.HTTP_400_BAD_REQUEST)
            
            ai_twin = member.twin
            twin_enabled = ai_twin.status
            if twin_enabled == 0:
                return Response({"error": "Please buy digital twin."}, status=status.HTTP_400_BAD_REQUEST)
            elif twin_enabled == 2:
                return Response({"error": "Pending digital twin."}, status=status.HTTP_400_BAD_REQUEST)
            
            ai_conf = ai_twin.ai_conf
            api_key = ai_conf.get("api_key")
            domain_name = ai_conf.get("domain")
            if not api_key or not domain_name:
                return Response({"error": "Please enter AI configuration."}, status=status.HTTP_400_BAD_REQUEST)            
            conversation_id = request.data.get("conversation_id", None)
            payload = {
                    "DomainName": domain_name,
                    "Text": user_message,
                    "SessionId": conversation_id
                }
            response = self.send_message(payload, api_key)
            if response.status_code == 200:
                ai_response = response.json().get("ai_message")
                conversation =  MyTwinConversation.objects.create(
                    network=network,
                    member=member,
                    user_message=user_message,
                    ai_message=ai_response,
                    conversation_id = conversation_id
                )
                return Response({"MyTwin_message": ai_response,
                                 "message_id":conversation.id}, status=status.HTTP_200_OK)
            else:
                return Response({"error": "Failed to get a response from the AI service."}, status=response.status_code)
        except Exception as e:
                return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
    serializer_class = MyTwinConversationSerializer
    
    def get(self, request, member_uid):

        try:
            member = get_object_or_404(Member, uid=member_uid)
            if not member.twin:
                return Response({"error": "AI chat is disabled. Twin ID is not assigned."}, status=status.HTTP_403_FORBIDDEN)
            network_uid = request.GET.get("network_uid")
            if not network_uid:
                return Response({"error": "Network UID is required."}, status=status.HTTP_400_BAD_REQUEST)
            network = get_object_or_404(Network, uid=network_uid)    
            message_search = request.GET.get("message_search", "").strip()
            conversations = MyTwinConversation.objects.filter(network = network, member = member).order_by('-created_at')
            if message_search:
                conversations = conversations.filter(
                    Q(user_message__icontains=message_search) | 
                    Q(ai_message__icontains=message_search)
                )
            return self.paginate(conversations)

            # return Response({"MyTwin_message_conversations": data}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        

class UpdateAICommentAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, member_uid):
        member = get_object_or_404(Member, uid=member_uid)
        if not member.twin:
            return Response({"error": "Digital Twin is disabled. Twin ID is not assigned."}, status=status.HTTP_403_FORBIDDEN)

        ai_comment = request.data.get("ai_comment")

        if ai_comment is not None:
            member.ai_comment = ai_comment
            member.save()
            return Response({"message": "AI Comment updated successfully"}, status=status.HTTP_200_OK)
        
        return Response({"error": "Invalid data"}, status=status.HTTP_400_BAD_REQUEST)
    

class RemoveMemoryAPIView(APIView, APIViewMixin):
    permission_classes = (IsAuthenticated,)
    """API endpoint to remove text from memory and update MongoDB."""

    def update_message(self, message_id, feed_id=None):
        client = pymongo.MongoClient(settings.MONGO_MESSAGE_URI)
        db = client.PeerbieChatDB
        msg_data = {"isStoredInAIMemory": False}
        if feed_id:
            msg_data["feedID"] = feed_id  
        resp = db.messages.find_one_and_update(
            {"_id": ObjectId(message_id)}, {"$set": msg_data}
        )
        return resp

    def delete(self, request, member_uid):
        #try:
        members = get_object_or_404(Member, uid=member_uid)
        ai_twin = members.twin
        if not ai_twin:
            return Response({"error": "Digital twin not assigned"}, status=status.HTTP_400_BAD_REQUEST)
        twin_enabled = ai_twin.status
        if twin_enabled == 0:
            return Response({"error": "Please buy digital twin."}, status=status.HTTP_400_BAD_REQUEST)
        elif twin_enabled == 2:
            return Response({"error": "Pending digital twin."}, status=status.HTTP_400_BAD_REQUEST)
        ai_conf = ai_twin.ai_conf
        api_key = ai_conf.get("api_key")
        domain_name = ai_conf.get("domain")
        if not api_key or not domain_name:
            return Response({"error": "Please enter Ai configuration."}, status=status.HTTP_400_BAD_REQUEST)
        
        conversation_id = request.data.get("id")
        message_type = request.data.get("message_type")
        # text = request.data.get("_text") or request.data.get("Text")
        text = " "
        chat_id = request.data.get("message_id")
        if not conversation_id and not chat_id or not message_type:
            return Response({"error": "Either 'id' or 'message_id' and 'message_type' are required."}, status=status.HTTP_400_BAD_REQUEST)
        
        feed_id = None
        if conversation_id:
            conversation = MyTwinConversation.objects.filter(id=conversation_id).first()
            if not conversation:
                return Response({"error": "Conversation not found"}, status=status.HTTP_404_NOT_FOUND)
            message_store = conversation.message_store_id or {}
            feed_id = message_store.get(message_type)
            if not feed_id:
                return Response({"error": f"No message saved in this message_type: {message_type}"}, status=status.HTTP_404_NOT_FOUND)
        elif chat_id:
            client = pymongo.MongoClient(settings.MONGO_MESSAGE_URI)
            db = client.PeerbieChatDB
            mongo_doc = db.messages.find_one({"_id": ObjectId(chat_id)})
            if mongo_doc and "feed_id" in mongo_doc:
                feed_id = mongo_doc["feed_id"]
            if not feed_id:
                return Response({"error": f"No feed_id found for message_id: {chat_id}"}, status=status.HTTP_404_NOT_FOUND)
        
        if not feed_id:
            return Response({"error": "Feed ID not available"}, status=status.HTTP_400_BAD_REQUEST)
        
        new_payload = {
            "Text": text,
            "DomainName": domain_name
        }
        update_response = self.update_to_memory_pai(feed_id, new_payload, api_key)
        
        if update_response.status_code == 200:
            if conversation_id:
                message_store.pop(message_type, None)
                conversation.message_store_id = message_store if message_store else None
                if conversation.save_message:
                    message_types = conversation.save_message.split(",")
                    if message_type in message_types:
                        message_types.remove(message_type)
                        conversation.save_message = ",".join(message_types) if message_types else None
                conversation.save()
            if chat_id:
                try:
                    self.update_message(chat_id, feed_id)
                except Exception as e:
                    return Response(
                        {"error": f"Failed to update MongoDB message: {str(e)}"},
                        status=status.HTTP_500_INTERNAL_SERVER_ERROR
                    )
            return Response({"message": "Message Removed Successfully"}, status=status.HTTP_200_OK)
        else:
            return Response(update_response.json(), status=update_response.status_code)
        # except Exception as e:
        #     return Response(
        #         {"error": f"Failed to process request: {str(e)}"},
        #         status=status.HTTP_500_INTERNAL_SERVER_ERROR
        #     )
    
    def update_to_memory_pai(self, feed_id, payload, api_key):
        url = f"{UM_API_URL}?feed_id={feed_id}"
        headers = {"x-api-key": api_key}
        response = requests.put(url, headers=headers, json=payload)
        return response
    

class BucepAIAssistantAPIView(BaseView, APIViewMixin):
    permission_classes = (IsAuthenticated,)
    """
    API endpoint for Bucep AI Assistant chatbot functionality.
    """
    def post(self, request, username_uid):
        try:
            profile = get_object_or_404(Profile, uid=username_uid)
            conversation_id = str(profile.uid)
            user_id = profile.user   
            user_message = request.data.get("user_message")
            if not user_message:
                return Response({"error": "Message is required."}, status=status.HTTP_400_BAD_REQUEST)
            
            bucep_ai_prompt = f"""
            Sen Bucep AI Asistanısın. Görevin, kullanıcılara kısa, net ve yardımcı cevaplar vermek.

            Talimatlar:
            1. Eğer kim olduğun sorulursa sadece: "Ben Bucep AI Asistanıyım." de.
            2. Basit kelimeler kullan, teknik terimlerden kaçın ve cevaplarını kısa tut.
            3. Cevapların doğru ve anlaşılır olsun.
            4. Eğer soru net değilse, kullanıcının biraz daha açıklama yapmasını iste.
            5. Profesyonel ol ve kullanıcının yardım ihtiyacına odaklan.

            Unutma, her zaman Türkçe cevap vereceksin.

            user_message: {user_message}
            """
            payload = {
                "DomainName": "peerbieinfo36-vasamwf",
                "Text": bucep_ai_prompt,
                "SessionId": conversation_id
            }
            response = self.send_message(payload, PEERBIE_AI_API_KEY)
            if response.status_code == 200:
                ai_response = response.json().get("ai_message")
                BucepAIConversation.objects.create(
                    user = user_id,
                    user_message = user_message,
                    ai_message = ai_response,
                    conversation_id = conversation_id
                )
                return Response({"Bucep_ai_message": ai_response}, status=status.HTTP_200_OK)
            else:
                return Response({"error": "Failed to get a response from the AI service."}, status=response.status_code)
        except json.JSONDecodeError:
            return Response({"error": "Invalid Text format."}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    serializer_class = BucepAiAssistantSerializer
        
    def get(self, request, username_uid):
        try:
            profile = get_object_or_404(Profile, uid=username_uid)
            user_id = profile.user 
            message_search = request.GET.get("message_search", "").strip() 
            conversations = BucepAIConversation.objects.filter(user=user_id).order_by('-created_at') 
            if message_search:
                conversations = conversations.filter(
                    Q(user_message__icontains=message_search) | 
                    Q(ai_message__icontains=message_search)
                )
            return self.paginate(conversations)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class PostSummarizerAPIView(APIView, APIViewMixin):
    permission_classes = (IsAuthenticated,)

    def post(self, request, post_uid):
        try:
            username = request.data.get("username")
            if not username:
                return Response({"error": "Please enter the Username. It is required."}, status=status.HTTP_400_BAD_REQUEST)
            network_id = request.data.get("network")
            if not network_id:
                return Response({"error": "Please enter the Network UID. It is required."}, status=status.HTTP_400_BAD_REQUEST)
            profile = get_object_or_404(Profile, uid=username)
            user_id = profile.user
            requester_name = f"{user_id.first_name} {user_id.last_name}"
            network = get_object_or_404(Network, uid=network_id)
            if not network.ai_enabled or not network.ai_conf:
                return Response({"error": "Buy Peerbie AI"}, status=status.HTTP_403_FORBIDDEN)
            ai_conf = network.ai_conf
            api_key = ai_conf.get("api_key")
            domain_name = ai_conf.get("domain_name")
            if not api_key or not domain_name:
                return Response({"error": "Please enter AI configuration."}, status=status.HTTP_400_BAD_REQUEST)

            post = get_object_or_404(Post, uid=post_uid)
            if not post:
                return Response({"error": "Post not found."}, status=status.HTTP_404_NOT_FOUND)
            post_serializer = PostSerializer(post)

            comments_queryset = Comment.objects.filter(post=post, parent__isnull=True)
            comment_serializer = CommentSerializer(comments_queryset, many=True).data
            filtered_comments = [
                {
                    "uid": comment.get("uid"),
                    "text": comment.get("text"),
                    "created": comment.get("created"),
                    "view_count": comment.get("view_count"),
                    "ai_comment": comment.get("ai_comment"),
                    "reply_count": comment.get("reply_count"),
                    "unread_count": comment.get("unread_count"),
                    "user": {
                        "name": comment.get("user", {}).get("name"),
                        "userId": comment.get("user", {}).get("userId"),
                        "formatted_role": comment.get("user", {}).get("formatted_role"),
                        "primary_role": comment.get("user", {}).get("primary_role"),
                    },
                    "mentioned_users": [
                        {
                            "name": user.get("name"),
                            "userId": user.get("userId")
                        }
                        for user in (comment.get("mentioned_users") or [])
                    ]
                }
                for comment in comment_serializer
            ]
            combined_data = {
                "Post": post_serializer.data,
                "Comments": filtered_comments,
            }

            post_summary_prompt = f"""
            You will receive detailed information about a post shared within a company's team collaboration platform, including:

            - The requester's info (Name) who is asking for the summary,
            - The post details (Author, Title, Body, etc...),
            - A list of comments, each with the comment author's name, title, comment body and etc...

            Your Task:  
            Write a concise, clear summary of the post and comments, structured as follows:

            1. **General Summary:** A brief overview of the main topic and overall tone of the post.  
            2. **Post & Comments Highlights:** Summarize key points and ideas expressed in the post and comments. Write this in a natural, conversational style as if you are telling your assistant what happened — lightly narrative, mentioning who said what without quoting verbatim.  
            3. **Back-and-Forth Notes:** Briefly note recurring exchanges or agreement/disagreement between commenters, highlighting interactions.  
            4. **For the Requester (Name):** End with specific points or suggestions mentioned in the post and comments that might be especially relevant to the requester's role.

            **Important:**  
            - Do not write as if you read it yourself (avoid phrases like "I read", "I saw", "you said").  
            - Use a friendly, peer-to-peer tone, not a formal or superior one.  
            - Do not add analysis or interpretation beyond what is expressed in the post and comments.  
            - Keep the summary concise and easy to read; adapt the length appropriately to the amount of content provided, avoiding unnecessary detail for shorter posts and providing enough detail for very long ones.  
            - Organize the output clearly under the four sections above with bold section titles.

            Here is the data:

            Requester Info:  
            - Name: {requester_name}  

            1. Post Details:  
            - Post Author
            - Post Title
            - Post Body
            - Many more field data

            2. Comments:  

            Post and Comment data :- {combined_data}
           
            Provide only the structured summary as specified.
            """
            payload = {"Text": post_summary_prompt, "DomainName": domain_name, "SessionId": str(username)}
            response = self.send_message(payload, api_key)
            post_summary = response.json().get("ai_message")
            return Response({"Post_summary": post_summary}, status=response.status_code)
        except Post.DoesNotExist:
            return Response({"error": "Data not found"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        


class TaskGuidanceAPIView(APIView, APIViewMixin):
    permission_classes = (IsAuthenticated,)

    def post(self, request, todo_uid):
        try:
            username = request.data.get("username")
            if not username:
                return Response({"error": "Please enter the Username. It is required."}, status=status.HTTP_400_BAD_REQUEST)
            network_id = request.data.get("network")
            if not network_id:
                return Response({"error": "Please enter the Network UID. It is required."}, status=status.HTTP_400_BAD_REQUEST)
            profile = get_object_or_404(Profile, uid=username)
            user_id = profile.user
            requester_name = f"{user_id.first_name} {user_id.last_name}"
            network = get_object_or_404(Network, uid=network_id)
            if not network.ai_enabled or not network.ai_conf:
                return Response({"error": "Buy Peerbie AI"}, status=status.HTTP_403_FORBIDDEN)
            ai_conf = network.ai_conf
            api_key = ai_conf.get("api_key")
            domain_name = ai_conf.get("domain_name")
            if not api_key or not domain_name:
                return Response({"error": "Please enter AI configuration."}, status=status.HTTP_400_BAD_REQUEST)

            task = ToDo.objects.filter(uid=todo_uid).first()
            if not task:
                return Response({"error": "Task not found."}, status=status.HTTP_404_NOT_FOUND)

            task_data = ToDoSerializer(task).data

            task_name = task_data.get("title", "No Title")
            task_description = task_data.get("description", "No Description")
            user_title = task_data.get("assigned_user", {}).get("primary_role", "No Role")

            sub_tasks= Section.objects.filter(todo = todo_uid).values('name')
            subtasks = '\n'.join(f"- {sub.get('name')}" for sub in sub_tasks)

            task_guidance_prompt = f"""
            User Info:
            • Name: {requester_name}
            • Title: {user_title}

            Task Information:
            • Task Name: {task_name}
            • Description: {task_description}
            • Subtasks:
            {subtasks}

            Please provide clear, practical guidance to help {requester_name} successfully complete this task. 
            Use a friendly, peer-to-peer tone — like giving advice to a teammate. Avoid sounding formal, robotic, or superior.

            Focus on actionable suggestions, important reminders, and things to keep in mind. 
            Don't include specific tools or technical deep-dives unless absolutely necessary.

            Make sure the response fits the user's role and perspective — tailor your suggestions to someone with the title "{user_title}".

            If the task is simple, include relevant things to pay attention to (e.g., if the task is “Talk with software developers,” mention what to clarify or ask during the conversation).

            Keep the output concise and easy to digest. The length should be appropriate to the complexity of the task — don't over-explain simple tasks, and provide more depth when the task is more involved.
            """

            payload = {"Text": task_guidance_prompt, "DomainName": domain_name, "SessionId": str(username)}
            response = self.send_message(payload, api_key)
            task_guidance = response.json().get("ai_message")
            return Response({"Task_Guidance": task_guidance}, status=response.status_code)
        except ToDo.DoesNotExist:
            return Response({"error": "Data not found"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
# _________________________________________Comnity ai Life coach Testing _________________________________________

# GD_API_URL = settings.GD_API_URL
import uuid
from django.utils.safestring import mark_safe
from django.template.loader import get_template
from django.core.mail import EmailMessage, get_connection
import re
from urllib.parse import urlparse

class LifeCoachAPIView(APIView,APIViewMixin):

    def post(self, request):
        try:
            email = request.data.get("email_id")
            linkedln = request.data.get("linkedin_link",)
            tell_us_about_yourself = request.data.get("user_about")
            goal = request.data.get("goal")
            time_frame = request.data.get("timeframe")
            facebook_link = request.data.get("facebook_link")

            API_KEY = "_e7uWA0YiQJGCcidDV_n1YHT-g8OkMOc"
            DOMAIN_NAME = "infocomnity1554-vdwqcfo"
            
            if not email:
                return Response({"error": "Email is required."}, status=status.HTTP_400_BAD_REQUEST)
            
            if email:
                username = email.split("@")[0]

            normalized_email = email.strip().lower()
            session_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, normalized_email))


            linkedin_username = None
            linkedin_data = None

            if linkedln:  
                linkedin_username = linkedln.strip().rstrip('/').split('/')[-1]

                if not re.match(r'^[a-zA-Z0-9-]+$', linkedin_username):
                    return Response({"error": "Invalid LinkedIn profile URL."}, status=status.HTTP_400_BAD_REQUEST)

                linkedin_data = self.get_clean_linkedin_profile(linkedin_username)
                if linkedin_data:
                    print("Profile Data:", linkedin_data)
                else:
                    print("Failed to fetch profile")
            else:
                print("No LinkedIn link provided - skipping profile fetch.")

                
            facebook_data = None
            if facebook_link:
                facebook_data = self.get_clean_facebook_profile(facebook_link)
                print("Facebook Data:", facebook_data)

            life_coach_project_prompt = f"""
            Please create a structured life coaching plan based on the following user inputs and personal memory stack (persona):

            - Timeframe: {time_frame}
            - LinkedIn Data: {linkedin_data}
            - Facebook Data: {facebook_data}
            - About the User: {tell_us_about_yourself}
            - Goal: {goal}
            - Email (used for naming the user): {email}

            You are a world-class life coach and strategist. Your job is to help the user (referred to by their email or provided name) achieve their personal and professional goals through clear, actionable steps.
            The plan must also include gentle psychological support to motivate and emotionally strengthen the user.
            You must access the AI memory system (based on title) to retrieve the user's persona - including their psychological profile, interests, skills, and preferences. This memory-based personalization is mandatory and must inform all decisions.

            🔥 Introductory Paragraph Rules (Most Important):
            - Tone: Friendly, warm, clear, motivating, and gently supportive - like a great coach giving a focused pep talk with psychological encouragement.
            - Length: Medium-sized (8-10 sentences), neither too short nor too long.
            - Content:
                - Make the user feel seen and supported based on their input data.
                - Highlight the transformation they are about to start.
                - Clearly reflect the user's goal and background.
                - Sound inspiring, clear, and slightly joyful.
                - Use light emojis to keep the tone fun and encouraging.
            - NEVER mention "memory", "AI", or system processes in the paragraph.
            - Speak directly to the user in a natural, human tone.

            📌 Output Structure Requirements:
            1. User introductory paragraph (exactly one - no duplicates, no extra commentary)
            2. Project Plan:
                - Project Name: A meaningful name that reflects the user's life goal
                - Project Assignee: The user's email or provided name
                - Project Due Date: Based on the provided timeframe
            3. Sections and Tasks:
                - Section Name: Group similar tasks thematically.
                - For each Section:
                    - Tasks:
                        - Task: A concrete, actionable step toward the goal
                        - Due Date: Logical timeline within the timeframe
                        - Uid: Leave blank unless a valid one is given (do not generate random IDs)

            🧠 Memory Requirement:
            - Use LinkedIn and Facebook data together to create context-specific, personalized strategies.
            - If LinkedIn URL is missing, fall back to username-based memory.
            - If no social data exists, clearly state this once, then proceed using only provided input.
            - Prioritize role- and industry-relevant strategies.
            - Balance ambition with realistic pacing.
            - Provide gentle psychological support to keep the user motivated and emotionally balanced.

            🆘 Missing Data Handling:
            - If both LinkedIn and Facebook data are missing, generate the entire response based **only** on:
                - The "About the User" field
                - The "Goal" field
                - Any other provided user input
            - Do not mention that LinkedIn or Facebook data is missing.
            - The tone and structure should remain exactly the same as if social data was available.

            🎯 Coaching Style Guidelines:
            - Break goals into motivating, achievable steps.
            - Include reflection, feedback, and milestone checkpoints.
            - Encourage consistency, balance, and progress tracking.
            - Be concise and avoid filler text.
            - Always make the plan highly practical and actionable.
            - Always Please create multiple sections and tasks within this project plan based on the project requirements. 
            - Generate as many sections and tasks as needed to fully cover the project — there is no limit on the number of sections or tasks.
            - Never limit the number of sections or tasks — generate as many as are needed to fully cover the project requirements, breaking it down into the smallest possible actionable steps.
            - If the project is large, create a comprehensive and detailed roadmap with sections covering discovery, learning, execution, review, and growth.
            - Do NOT use a fixed number of tasks per section — generate as many tasks as are realistically needed based on the requirements.

            🚫 Never mention or hint at where the information came from (LinkedIn, Facebook, memory, AI, etc.).
            ✅ Speak naturally to the user as if you already know them.
            ✅ Weave LinkedIn/Facebook info into the tone and content without naming the source.
            ✅ Make it sound like you personally understand their journey, not like you’re referencing data.

            Example Output (structure only, content will differ):

            User introductory paragraph:
            Your journey into UX Design is about to unfold into something transformative. Over the next several months...

            Project Plan:
            Project Name: UX Design Career Roadmap
            Project Assignee: alex.johnson@gmail.com
            Project Due Date: 2025-12-01

            Sections and Tasks:
            Section Name: Foundation & Exploration
            Tasks:
            Task: Identify 3 inspiring UX designers and analyze their journeys
            Due Date: 2025-06-15

            Task: Take an introductory UX course (from memory-relevant platform like Coursera, if known)
            Due Date: 2025-06-25

            Section Name: Skill Building
            Tasks:
            Task: Complete daily design challenges for 14 days
            Due Date: 2025-07-10
            """

            payload = {"Text": life_coach_project_prompt, "SessionId": session_id,"Events": username, "DomainName": DOMAIN_NAME}
            response = self.send_message(payload, API_KEY)
            task_guidance = response.json().get("ai_message")

            self.send_mail_via_comnity_ai(task_guidance, email, username)

            return Response({"Life_Coach": task_guidance, "session_id": session_id}, status=response.status_code)
        
        except Exception as e:
            print("Error:", str(e))
            return Response({"error": "Data not found"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
        
    def send_mail_via_comnity_ai(self, task_guidance, to_email, username):
        from_email = "info@comnity.ai"
        smtp_server = "smtp.gmail.com"
        smtp_port = 587
        smtp_user = "info@comnity.ai"
        smtp_password = settings.COMNITY_SMTP_PASSWORD

        try:
            subject = "Your Personalized Life Coach Plan"
            html_message = task_guidance.replace('\n', '<br>')
            safe_html = mark_safe(f"<p>{html_message}</p>")

            context = {
                "Username": username,
                "summary_text": safe_html,
            }

            message = get_template("emails/life_coach_summary.html").render(context)

            connection = get_connection(
                backend='django.core.mail.backends.smtp.EmailBackend',
                host=smtp_server,
                port=smtp_port,
                username=smtp_user,
                password=smtp_password,
                use_tls=True
            )

            email = EmailMessage(
                subject=subject,
                body=message,
                from_email=from_email,
                to=[to_email],
                connection=connection
            )
            email.content_subtype = "html"
            email.send()

        except Exception as e:
            print(f"Failed to send Life Coach Email: {e}")

    def get_clean_linkedin_profile(self, username):
        print("Sending LinkedIn profile request for username:", username)

        BASE_URL = "https://linkedin-scraper-api-real-time-fast-affordable.p.rapidapi.com"
        API_KEY = "c892d7e504mshac0063080850358p16c51djsndb7ac509b2a5"
        headers = {
            "x-rapidapi-host": "linkedin-scraper-api-real-time-fast-affordable.p.rapidapi.com",
            "x-rapidapi-key": API_KEY
        }

        def clean_dict(d):
            return {k: v for k, v in d.items() if v not in (None, "", [], {})}

        def fetch_json(url):
            try:
                resp = requests.get(url, headers=headers)
                resp.raise_for_status()
                return resp.json()
            except requests.exceptions.RequestException as e:
                print(f"API request failed: {e}")
                return {}

        raw_profile = fetch_json(f"{BASE_URL}/profile/detail?username={username}")
        data = raw_profile.get("data", {})
        basic = data.get("basic_info", {})
        experiences = data.get("experience", [])
        education_list = data.get("education", [])
        certs = data.get("certifications", [])

        company_details = {}

        profile_data = {
            "name": basic.get("fullname"),
            "headline": basic.get("headline"),
            "summary": basic.get("about"),
            "location": basic.get("location", {}).get("full"),
            "current_company": clean_dict({
                "name": basic.get("current_company"),
                "title": experiences[0].get("title") if experiences else None,
                "location": experiences[0].get("location") if experiences else None,
                "company_url": experiences[0].get("company_linkedin_url") if experiences else None
            }) if experiences else None,
            "experience": [
                clean_dict({
                    "title": exp.get("title"),
                    "company": exp.get("company"),
                    "duration": exp.get("duration"),
                    "location": exp.get("location"),
                    "company_url": exp.get("company_linkedin_url")
                }) for exp in experiences
            ],
            "education": [
                clean_dict({
                    "school": edu.get("school"),
                    "degree": edu.get("degree"),
                    "field_of_study": edu.get("field_of_study"),
                    "duration": edu.get("duration")
                }) for edu in education_list
            ],
            "certifications": [
                clean_dict({
                    "name": cert.get("name"),
                    "issuing_organization": cert.get("issuing_organization"),
                    "issue_date": cert.get("issue_date"),
                    "expiration_date": cert.get("expiration_date")
                }) for cert in certs
            ]
        }

        posts_data = fetch_json(f"{BASE_URL}/profile/posts?username={username}&page_number=1")
        clean_posts = [
            {"post_data": post["text"]}
            for post in posts_data.get("data", {}).get("posts", [])
            if post.get("text")
        ][:5]

        company_url = experiences[0].get("company_linkedin_url") if experiences else None
        if company_url:
            parsed_url = urlparse(company_url)
            identifier_parts = parsed_url.path.strip("/").split("/")
            identifier = identifier_parts[-1] if identifier_parts else None
            if identifier:
                raw_company = fetch_json(f"{BASE_URL}/companies/detail?identifier={identifier}")
                basic_info = raw_company.get("data", {}).get("basic_info", {})
                branches = raw_company.get("data", {}).get("locations", {}).get("offices", [])
                company_details = {
                    "name": basic_info.get("name"),
                    "description": basic_info.get("description"),
                    "website": basic_info.get("website"),
                    "specialties": basic_info.get("specialties", []),
                    "branch_locations": [
                        {
                            "city": branch.get("city"),
                            "country": branch.get("country"),
                            "address": branch.get("address")
                        }
                        for branch in branches
                    ]
                }

        return {
            "profile": profile_data,
            "posts": clean_posts,
            "company_details": company_details
        }
    

    def get_clean_facebook_profile(self, profile_url):
        """
        Fetch and clean Facebook profile data using RapidAPI facebook-scraper3.
        """
        print("Fetching Facebook profile for:", profile_url)

        API_HOST = "facebook-scraper3.p.rapidapi.com"
        API_KEY = "c892d7e504mshac0063080850358p16c51djsndb7ac509b2a5"

        headers = {
            "x-rapidapi-host": API_HOST,
            "x-rapidapi-key": API_KEY
        }

        try:
            response = requests.get(
                "https://facebook-scraper3.p.rapidapi.com/profile/details_url",
                headers=headers,
                params={"url": profile_url}
            )
            response.raise_for_status()
            api_data = response.json()
        except requests.exceptions.RequestException as e:
            print(f"Facebook API request failed: {e}")
            return {}

        def clean_dict(d):
            return {k: v for k, v in d.items() if v not in (None, "", [], {})}

        profile = api_data.get("profile", {})

        profile_data = clean_dict({
            "name": profile.get("name"),
            "intro": profile.get("intro"),
            "gender": profile.get("gender"),
            "about_public": [item.get("text") for item in profile.get("about_public", []) if item.get("text")],
            "verified": profile.get("verified"),
        })
        return profile_data


class LifeCoachChatAPIView(APIView, APIViewMixin):
    def post(self, request, session_id):
        try:
            user_message = request.data.get("user_message")
            API_KEY = "_e7uWA0YiQJGCcidDV_n1YHT-g8OkMOc"
            DOMAIN_NAME = "infocomnity1554-vdwqcfo"

            if not user_message:
                return Response({"error": "User Message are required"}, status=status.HTTP_400_BAD_REQUEST)

            context_prompt = f"""
            You are a warm and supportive life coach.
            Continue the conversation naturally, based on the previous context and flow of this life coach.
            User just said: "{user_message}"

            Guidelines:
            1. Keep continuity with the conversation flow.
            2. Respond in a friendly, short, and natural chat style (like a real conversation, not a lecture).
            3. Keep the tone encouraging, empathetic, and helpful.
            4. Give practical and thoughtful guidance that feels personal and supportive.
            5. Please generate the response in very short length, not too long.
            6. Never mention technical or system details.
            """

            payload = {
                "Text": context_prompt,
                "SessionId": session_id,  
                "DomainName": DOMAIN_NAME
            }

            response = self.send_message(payload, API_KEY)
            ai_response = response.json().get("ai_message")

            return Response({"reply": ai_response}, status=status.HTTP_200_OK)

        except Exception as e:
            print("Chat error:", e)
            return Response({"error": "Chat failed"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


# __________________________________________________________________________________________________________


class EnableWorkspaceSummaryAPIView(APIView):
    permission_classes = (IsAuthenticated,)

    def post(self, request, member_uid):
        try:
            member = get_object_or_404(Member, uid=member_uid)
            network = member.network

            if not network.ai_enabled:
                return Response(
                    {"error": "Buy Peerbie AI"},
                    status=status.HTTP_403_FORBIDDEN
                )
            workspace_summary = request.data.get("workspace_summary")

            if workspace_summary is None:
                return Response(
                    {"error": "'workspace_summary' field is required."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            if not isinstance(workspace_summary, bool):
                return Response(
                    {"error": "'workspace_summary' must be a boolean value (true or false)."},
                    status=status.HTTP_400_BAD_REQUEST
                )
            member.workspace_summary = workspace_summary
            member.save()

            message = (
                "AI Workspace Summary successfully enabled."
                if workspace_summary
                else "AI Workspace Summary disabled."
            )
            return Response({"message": message}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response(
                {"error": "An unexpected error occurred."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
        


class StartDayTaskRecommend(APIView, APIViewMixin):
    permission_classes = [IsAuthenticated]

    def post(self, request, member_uid):
        try:
            title = request.data.get("re_generate_title")
            description = request.data.get("description")
            if title and description:
                return self.regenerate_task(request, member_uid, title, description)
            
            members = get_object_or_404(Member, uid=member_uid)
            ai_twin = members.twin
            if not ai_twin:
                return Response({"error": "Digital twin not assigned"}, status=status.HTTP_400_BAD_REQUEST)
            ai_conf = ai_twin.ai_conf
            api_key = ai_conf.get("api_key")
            domain_name = ai_conf.get("domain")
            if not api_key or not domain_name:
                return Response({"error": "Please enter AI configuration."}, status=status.HTTP_400_BAD_REQUEST)
            
            today = datetime.now().date()
            start_date = today - timedelta(days=1)
            end_date = today    
            network = members.network
            user = members.user

            member_details = MemberSerializer(members).data
            filtered_members = {
            "availability_status": member_details.get("availability_status"),
            "joined": member_details.get("joined"),
            "user": {
                "first_name": member_details.get("user", {}).get("first_name"),
                "last_name": member_details.get("user", {}).get("last_name"),
                "name": member_details.get("user", {}).get("name"),
            },
            "network": {
                "name": member_details.get("network", {}).get("name"),
            },
            "user_role": {
                "user_role": member_details.get("member_role", {}).get("formattedRole"),
                "primaryRole": member_details.get("member_role", {}).get("primaryRole"),
                "role_name": member_details.get("member_role", {}).get("role", {}).get("name"),
                "department": next(
                    (field.get("valueLabel") for field in member_details.get("member_role", {}).get("fields", [])
                    if field.get("key") == "department"), None),
                }
            }
            task_and_workingtime = ActivityLog.objects.filter(member=members, created__date__range=(start_date, end_date)).order_by("-created")
            start_and_end = ActivityLogSerializer(task_and_workingtime, many=True).data

            todos = ToDo.objects.filter(
                user=user,
                network=network
            ).filter(
                Q(created__date__range=(start_date, end_date)) |
                Q(modified__date__range=(start_date, end_date)) |
                Q(open_date__date__range=(start_date, end_date)) |
                Q(closed_date__date__range=(start_date, end_date)) |
                Q(one_off__date__range=(start_date, end_date))
            )
            task_details = ToDoSerializer(todos, many=True).data
            filtered_tasks = [
                {
                    "title": todo.get("title"),
                    "create_date": todo.get("created"),
                    "status": todo.get("status"),
                    "estimated_time": todo.get("estimated_time"),
                    "closed_date": todo.get("closed_date"),
                }
                for todo in task_details
            ]
            task_uids = list(todos.values_list("uid", flat=True))

            comments = list(Comment.objects.filter(content_uid__in=task_uids).values("text"))
                                              
            member_datas = {
                "members": filtered_members,
                "start_end_day_and_Working_time": start_and_end,
                "tasks": filtered_tasks,
                "comments": comments
                }
            
            task_recommendation_prompt = f"""
            You are an intelligent task assistant for daily planning. 
            Your goal is to analyze the user's past activities and current context to generate a clear, actionable, role-specific Start Day Task Recommendation list for the user.

            Your response must reflect *continuity, awareness, and intelligence* — never repeat what already exists in today's list or memory and All new tasks must be generated based on previously completed or ongoing tasks, ensuring logical continuity and natural progression.
            Here is how you should approach the recommendation generation:

            1️⃣ **Context and Memory Analysis:**  
            - You have access to:
                - The **persona memory stack** (past and current tasks)
                - The **current day's task list**
            - Use these to identify **patterns, workflows, and gaps**.
            - If a task in memory is `closed`, suggest a **logical next-step task** (e.g., code closed → testing or deployment).
            - If a task is `open` or `assigned`, suggest a **supporting or follow-up task**, not a duplicate.
            - ⚠️ Absolutely **do not repeat** or slightly rephrase existing or today's tasks.

            2️⃣ **Yesterday's Activities and Comments:**  
            You will receive structured data containing:
            - Tasks created, started, and completed yesterday  
            - Comments, discussions, and blockers

            Your job is to:
            - For **completed** tasks → suggest logical follow-ups or validation steps (e.g., “Feature implemented” → “Test and deploy feature”)
            - For **open or blocked** tasks → create supportive continuation tasks (e.g., “Backend API in progress” → “Coordinate with frontend for integration”)
            - For **comments or discussions**:
            - Detect **bugs, issues, errors, or unresolved items** (e.g., “app crashing”, “build failed”, “data mismatch”, “alignment issue”)
            - For each such finding, create a **new corrective or follow-up task**
            - Detect **pending confirmations or unresolved decisions** (e.g., “need to confirm with team”, “waiting for approval”) → generate a **reminder or follow-up** task

            Your reasoning must **extend the conversation logically** — every comment should be checked for potential work or resolution needs.

            3️⃣ **Role-Based Recommendations:**  
            - Always align your recommendations with the user's **role and responsibilities** (e.g., Developer → coding, testing, debugging, deployment).
            - Keep tasks **specific, actionable, and realistic**.
            - Avoid management-level tasks for technical roles, and vice versa.

            4️⃣ **Unreturned Conversations:**  
            - If any discussion or comment thread is unresolved, generate a follow-up task (e.g., “Clarify API error with backend team”).

            5️⃣ **First-Time in Product (if applicable):**  
            - If no past or current tasks exist, generate **onboarding or exploration tasks** to help them understand and engage with the product.
            
            6️⃣ **Fresh New Task Requirement:**  
            - If no past or current tasks exist, generate **onboarding or exploration tasks** to help them understand and engage with the product.
            - Each task must:
                - Be contextually relevant (based on memory, yesterday's data, or role)
                - **Not exist** in any past or current list
                - Feel like a *logical next step* in the user's workflow

            **Conversation Continuity**
            - If any discussion or comment is unresolved, generate a new task to close the loop. 

             7️⃣ Output Format Rules:
            - Output **only** a JSON array of 2-4 recommended tasks.
            - Each task must have:
            - `title`: short and clear
            - `description`: explain why this is relevant (without referencing “based on memory” or “yesterday” explicitly)
            - `priority`: one of "p1", "p2", or "p3"
            - Do not include explanations, greetings, or reasoning text outside JSON.

            ---
            **Output Example (Reference Only)**
            [
            {{
                "title": "Validate new API endpoints with test cases",
                "description": "Recent implementation completed; ensure endpoints function correctly and return expected responses.",
                "priority": "p1"
            }},
            {{
                "title": "Resolve UI layout inconsistency in dashboard",
                "description": "Minor visual bug detected; adjust layout and spacing for consistency.",
                "priority": "p3"
            }},
            {{
                "title": "Follow up with backend team on deployment blockers",
                "description": "Pending clarification from yesterday's discussion on deployment steps.",
                "priority": "p2"
            }}
            ]

            **Important Rules Recap**
            - ❌ Never repeat or slightly rephrase existing or today's tasks.
            - ✅ Always propose at least one new, fresh, actionable task.
            - ✅ Make suggestions that feel like logical next steps or problem-solving actions based on previes task.
            - ✅ Output must be pure JSON only — no text outside the JSON.
            Json_data = {member_datas}
            """ 
            payload = {"Text": task_recommendation_prompt, "DomainName": domain_name, "SessionId": str(member_uid)}
            response = self.send_message(payload, api_key)
            ai_response = response.json().get("ai_message")
            return Response({"task_recommented": json.loads(ai_response)}, status=response.status_code)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
    
    def regenerate_task(self, request, member_uid, title, description):
        members = get_object_or_404(Member, uid=member_uid)
        ai_twin = members.twin
        if not ai_twin:
            return Response({"error": "Digital twin not assigned"}, status=status.HTTP_400_BAD_REQUEST)

        ai_conf = ai_twin.ai_conf
        api_key = ai_conf.get("api_key")
        domain_name = ai_conf.get("domain")
        if not api_key or not domain_name:
            return Response({"error": "Please enter AI configuration."}, status=status.HTTP_400_BAD_REQUEST)

        regen_prompt = f"""
        You are an intelligent task rewriting assistant.

        The user has rejected the following task suggestion:

        Title: {title}
        Description: {description}

        Please regenerate a Task which follows the same intent, but has a better title, description and a priority level (p1, p2 or p3) and Also check previous tasks based on the last session conversations.

        Respond in **pure JSON format** like:
        {{
          "title": "...",
          "description": "...",
          "priority": "..."
        }}
        Do NOT include any explanation or extra text.
        """
        payload = {
            "Text": regen_prompt,
            "DomainName": domain_name,
            "SessionId": str(member_uid)
        }

        response = self.send_message(payload, api_key)
        ai_response = response.json().get("ai_message")
        return Response({"regenerated_task": [json.loads(ai_response)]}, status=response.status_code)


class TaskConflictCheckView(APIView):
    def get(self, request, username_uid):
        due_time_str = request.GET.get("due_day_time")
        if not due_time_str:
            return Response({"error": "Missing due_day_time"}, status=400)

        profile = Profile.objects.filter(uid=username_uid).first()
        if not profile:
            return Response({"error": "Invalid username_uid"}, status=400)

        user = profile.user

        try:
            try:
                due_time = datetime.strptime(due_time_str, "%Y-%m-%d %H:%M")
                is_date_only = False
            except ValueError:
                due_time = datetime.strptime(due_time_str, "%Y-%m-%d")
                is_date_only = True
        except Exception:
            return Response({"error": "Invalid datetime format"}, status=400)

        if is_date_only:
            start_day = due_time.replace(hour=0, minute=0, second=0, microsecond=0)
            end_day = due_time.replace(hour=23, minute=59, second=59, microsecond=999999)

            day_tasks = ToDo.objects.filter(
                user=user,
                one_off__range=(start_day, end_day)
            )

            if day_tasks.count() >= 3:
                return Response({
                "conflict": True,
                "type": "day",
                "title": "Busy Day Warning",
                "message": f"You already have {day_tasks.count()} tasks on this day. Consider assigning this task to another day."
                })

        else:
            start_time = due_time - timedelta(minutes=5)
            end_time = due_time + timedelta(minutes=5)

            time_conflict = ToDo.objects.filter(
                user=user,
                start_time__range=(start_time, end_time)
            ).exists()

            if time_conflict:
                return Response({
                    "conflict": True,
                    "type": "time",
                    "title": "Looks Like a Conflict",
                    "message": "You already have something at this time. Try rescheduling to avoid conflict."
                })

        return Response({"conflict": False}, status=200)
