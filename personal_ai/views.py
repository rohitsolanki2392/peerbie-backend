from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from .config import API_KEY, MM_API_URL,MS_API_URL,AIMS_API_URL,UU_API_URL
import requests
from PyPDF2 import PdfReader
import json
import docx
import markdown
from django.shortcuts import get_object_or_404
from issues.models import Project, ToDo
from generic.models import Section
from issues.serializers import ProjectSerializer, ToDoSerializer
from generic.serializers import SectionSerializer
from networks.views.channels import ChannelDetailView,ChannelMemberListView
from networks.views.members import Member,MembershipDetailView
from posts.models import Post
from users.models import ActivityLog
from users.serializers import ActivityLogSerializer
from generic.models import Like,Comment
class MemoryAPIView(APIView):
    permission_classes = (IsAuthenticated,)
    """ API endpoint to process files and extract text to be stored in memory. """

    def post(self, request):
        try:
            file = request.FILES.get('file')
            file_text = self.extract_text_from_file(file)
            payload = json.dumps({"Text": file_text}) if file_text else json.dumps(json.loads(request.body))
            response = self.send_to_memory_api(payload)
            return Response(response.json(), status=response.status_code)
        except Exception as e:
            return Response({"error": "A file (PDF, DOCX, MD, or TXT) or 'Text' field is required"}, status=status.HTTP_400_BAD_REQUEST)

    def extract_text_from_file(self, file):
        """Extract text from a file (PDF, DOCX, MD, or TXT)."""
        if not file:
            return None

        file_extension = file.name.split('.')[-1].lower()
        if file_extension == 'pdf':
            pdf_text = ""
            with file as pdf_file:
                pdf_reader = PdfReader(pdf_file)
                for page in pdf_reader.pages:
                    pdf_text += page.extract_text()
            return pdf_text

        elif file_extension == 'docx':
            doc = docx.Document(file)
            docx_text = ""
            for para in doc.paragraphs:
                docx_text += para.text + "\n"
            return docx_text

        elif file_extension == 'md':
            md_text = file.read().decode('utf-8')
            html_text = markdown.markdown(md_text)
            return html_text

        elif file_extension == 'txt':
            txt_text = file.read().decode('utf-8')
            return txt_text
        else:
            return None

    def send_to_memory_api(self, payload):
        """ Send data to the Memory API endpoint. """
        url = MM_API_URL
        headers = {
            'Content-Type': 'application/json',
            'x-api-key': API_KEY
        }
        response = requests.post(url, headers=headers, data=payload)
        return response


class MessageAPIView(APIView):
    permission_classes = (IsAuthenticated,)
    def post(self, request):
        """
        API endpoint to send messages.
        """
        try:
            payload = json.loads(request.body)
            response = self.send_request(payload)
            return Response(response.json(), status=response.status_code)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    def send_request(self, payload):
        url = MS_API_URL
        headers = {
            'Content-Type': 'application/json',
            'x-api-key': API_KEY
        }
        response = requests.post(url, headers=headers, json=payload)
        return response
class AIMessageAPIView(APIView):
    permission_classes = (IsAuthenticated,)
    def post(self, request):
        """
        API endpoint to send messages.
        """
        try:
            payload = json.loads(request.body)
            response = self.send_request(payload)
            return Response(response.json(), status=response.status_code)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    def send_request(self, payload):

        url = AIMS_API_URL
        headers = {
            'Content-Type': 'application/json',
            'x-api-key': API_KEY
        }
        response = requests.post(url, headers=headers, json=payload)
        return response

class UrlAPIView(APIView):
    permission_classes = (IsAuthenticated,)
    """
        API endpoint to upload the URL.
    """ 
    def post(self, request):
        try:
            payload = json.loads(request.body)
            response = self.send_to_upload_api(payload)
            return Response(response.json(), status=response.status_code)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    def send_to_upload_api(self, payload):
        url = UU_API_URL
        headers = {
            'Content-Type': 'application/json',
            'x-api-key': API_KEY  
        }
        response = requests.post(url, headers=headers, json=payload)
        return response
        
class SummarizeAPIView(APIView):
    permission_classes = (IsAuthenticated,)

    def post(self, request):    
        """
        API endpoint to send Summarize [Text,store=True].
        """
        try:
            payload = json.loads(request.body)
            payload['DomainName'] = 'peerbieinfo36-mpyucv'

            if payload.get('store', False):
                response = self.memory_store(payload)
            else:
                payload['Text'] = 'Summarize the following text concisely, focusing on key points. Provide only the summary without any additional comments or introductory statements:' + payload['Text']
                response = self.send_message(payload)

            return Response(response.json(), status=response.status_code)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def memory_store(self, payload):
        memory_api_view = MemoryAPIView()
        json_payload = json.dumps(payload)
        return memory_api_view.send_to_memory_api(json_payload)

    def send_message(self, payload):
        message_api_view = MessageAPIView()
        return message_api_view.send_request(payload)

class Better_textAPIView(APIView):
    permission_classes = (IsAuthenticated,)

    def post(self, request):    
        """
        API endpoint to send Better_text [Text,store=True].
        """
        try:
            payload = json.loads(request.body)
            payload['DomainName'] = 'peerbieinfo36-mpyucv'
            if payload.get('store', False):
                response = self.memory_store(payload)
            else:
                payload['Text'] = 'Please better this text, focusing on grammar, clarity, and conciseness. Do not add any additional comments or introductory statements. Provide only the improved text: ' + payload['Text']
                response = self.send_message(payload)

            return Response(response.json(), status=response.status_code)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def memory_store(self, payload):
        memory_api_view = MemoryAPIView()
        json_payload = json.dumps(payload)
        return memory_api_view.send_to_memory_api(json_payload)

    def send_message(self, payload):
        message_api_view = MessageAPIView()
        return message_api_view.send_request(payload)
        
class Write_postAPIView(APIView):
    permission_classes = (IsAuthenticated,)

    def post(self, request):    
        """
        API endpoint to send Write Post.
        """
        try:
            payload = json.loads(request.body)
            payload['DomainName'] = 'peerbieinfo36-mpyucv'
            if payload.get('store', False):
                response = self.memory_store(payload)
            else:
                payload['Text'] = 'Generate a brief description suitable for a post on the following topic. Focus solely on the topic, providing relevant information and key points. Do not include any introductory statements, questions, or concluding remarks: ' + payload['Text']
                response = self.send_message(payload)

            return Response(response.json(), status=response.status_code)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def memory_store(self, payload):
        memory_api_view = MemoryAPIView()
        json_payload = json.dumps(payload)
        return memory_api_view.send_to_memory_api(json_payload)

    def send_message(self, payload):
        message_api_view = MessageAPIView()
        return message_api_view.send_request(payload)
