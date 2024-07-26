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
class Project_planAPIView(APIView):
    permission_classes = (IsAuthenticated,)

    def post(self, request):    
        """
        API endpoint to send a Write Post.
        """
        try:
            payload = json.loads(request.body)
            payload['DomainName'] = 'peerbieinfo36-mpyucv'
            print("Payload data:", payload)

            if 'Re_generate' in payload:
                response_text = self.re_generate(payload)
                payload['Text'] = response_text
                response = self.send_message(payload)
            else:
                response_text = self.create_project_request_text(payload)
                payload['Text'] = response_text
                response = self.send_message(payload)
            
            memory_payload = {
                "Text": json.dumps(response.json())
            }
            self.send_to_memory_api(memory_payload)

            return Response({
                "original_response": response.json()
            }, status=response.status_code)
        
        except json.JSONDecodeError:
            return Response({"error": "Invalid JSON provided."}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def create_project_request_text(self, payload):
        project_name = payload.get('Project_name', 'Unnamed Project')
        objective = payload.get('Objective', 'No objective provided')
        due_date = payload.get('Due_date', 'No Due_date provided')
        stockeholders = payload.get('stockeholders', 'No stakeholder provided')

        response_text = (

            f"Please create a project plan with the following details and don't create the key-point of this informtion :\n"
            f"Name: {project_name}\n"
            f"Objective: {objective}\n"
            f"Due Date: {due_date}\n"
            f"stockeholders: {stockeholders}\n"
            """
            Please provide a comprehensive project plan that includes:
            1. Project Name (Update Project name based on the given name)
            2. Project Assignee (Assignee is the active user)
            3. Project Due Date
            4. Sections or Tasks (with subtasks if applicable)

            For each task or section, include:
            - Description
            - Estimated duration
            - Dependencies (if any)
            - Responsible team member(s)

            Please format the output in a clear, easy-to-read structure.
            For Example :
            Project Plan:

            Project Update Name: Website Redesign Progress
            Project Assignee: John Doe (Project Manager)
            Project Due Date: September 30, 2024
            Sections and Tasks:

            Section Name: Initial Planning
            Due Date: July 15, 2024
            Assignee: John Doe
            Tasks:
            Task: Organize Kickoff Meeting
            Due Date: July 10, 2024
            Assignee: John Doe
            Task: Define Project Scope and Objectives
            Due Date: July 15, 2024
            Assignee: John Doe

            Section Name: User Research and Analysis
            Due Date: July 31, 2024
            Assignee: Emily Davis
            Tasks:
            Task: Conduct User Surveys
            Due Date: July 20, 2024
            Assignee: Emily Davis
            Task: Analyze Survey Data
            Due Date: July 31, 2024
            Assignee: Emily Davis
            
            Note:- Do not include any additional information, any comments, or extraneous details. Only send the Project plan is needed
            """
            )
        return response_text
    
    def re_generate(self, payload):
        response_text = f"Generate a new, unique name different from '{payload.get('Re_generate')} Form based on previous response'. Return only the new name without any additional text."
        # re_generate_data = {'Text': prompt}
        return response_text

    def send_message(self, payload):
        message_api_view = MessageAPIView()
        return message_api_view.send_request(payload)
    
    def send_to_memory_api(self, payload):
        memory_api_view = MemoryAPIView()
        return memory_api_view.send_to_memory_api(json.dumps(payload))


class Task_planAPIView(APIView):
    permission_classes = (IsAuthenticated,)

    def post(self, request):    
        """
        API endpoint to send a Write Post.
        """
        try:
            payload = json.loads(request.body)
            payload['DomainName'] = 'peerbieinfo36-mpyucv'
            print("Payload data:", payload)

            if 'Re_generate' in payload:
                response_text = self.re_generate(payload)
                payload['Text'] = response_text
                response = self.send_message(payload)
            elif 'Task_description' in payload:
                response_text = self.generate_description(payload)
                payload['Text'] = response_text
                response = self.send_message(payload)
            elif 'Task_sub_task' in payload:
                response_text = self.generate_sub_task(payload)
                payload['Text'] = response_text
                response = self.send_message(payload)
            else:
                response_text = self.create_task_request_text(payload)
                payload['Text'] = response_text
                response = self.send_message(payload)
            
            # memory_payload = {
            #     "Text": json.dumps(response.json())
            # }
            # self._send_to_memory_api(memory_payload)

            return Response({
                "original_response": response.json()}, status=response.status_code)
        
        except json.JSONDecodeError:
            return Response({"error": "Invalid JSON provided."}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def create_task_request_text(self, payload):
        task_name = payload.get('Task_name', 'Unnamed Task')
        objective = payload.get('Objective', 'No objective provided')
        response_text = (
            f"Create a task plan using these details:\n"        
            f"Task name: {task_name}\n"
            f"Objective: {objective}\n"
            "Provide only:\n"
            "- Updated task name (if needed)\n"
            "- Concise task description\n"
            "- 2-5 critical, high-impact subtasks\n"
            "Ensure all elements align with the objective."
            "-concisenessand do not add any additional comments or introductory statements "
            )

        return response_text
    
    def re_generate(self, payload):
        response_text = f"""Analyze and regenerate the following input:

        Task Name: {payload.get('Task_name', '')}
        Objective: {payload.get('Objective', '')}
        Re_generate: {payload.get('Re_generate', '')}

        Instructions:
        1. Analyze the 'Re_generate' field to determine if it contains a task name, objective, or sub-tasks.
        2. Using the provided Task Name, Objective, and your analysis of the Re_generate:
        - If the Re_generate is a task name: Generate a new, unique task name that aligns with the objective.
        - If the Re_generate is an objective: Rewrite the objective to be more specific or approach it from a different angle.
        - If the Re_generate contains sub-tasks: Create new, unique sub-tasks that support the main task and objective.
           a. Count the number of sub-tasks in the original Re_generate.
           b. Create the same number of new, unique sub-tasks that support the main task and objective.
           c. Ensure the structure and format of the regenerated sub-tasks match the original.
        3. Ensure the regenerated content is relevant to the project context and aligns with the task name and objective.
        4. Return only the regenerated Re_generate text without any explanations or additional comments.
        5. The output must maintain the same structure and number of items as the original Re_generate Text.

        Regenerated Text:
        """
        return response_text
    
    def generate_description(self, payload):
        response_text = f"""Please generate a concise and clear description based on the following
        Task_Name: {payload.get('Task_description', '')} and Do not include any additional information, comments, or extraneous details. Only the description is needed
        """
        return response_text
    def generate_sub_task(self, payload):
        response_text = f"""Please generate a concise and clear sub_task based on the following
        Task_Name: {payload.get('Task_sub_task', '')}, 
        Task Description: {payload.get('Objective', '')}. Create the 2-5 subtask based on this given infomation and Do not include any additional information, any comments, or extraneous details. Only send the Subtask is needed
        """
        return response_text

    def send_message(self, payload):
        message_api_view = MessageAPIView()
        return message_api_view.send_request(payload)
    
    # def _send_to_memory_api(self, payload):
    #     memory_api_view = MemoryAPIView()
    #     return memory_api_view.send_to_memory_api(json.dumps(payload))

class CombinedTeamDataView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request, channel_uid):
        try:
            # payload = json.loads(request.body)
            # domain_name = payload.get('DomainName')
            # print("DomainName:", domain_name)
            channel_detail_view = ChannelDetailView()
            channel_detail_view.user = request.user
            channel_detail_response = channel_detail_view.get(request, channel_uid)
            channel_details = channel_detail_response.data
            # List of fields to remove
            fields_to_remove = [
                'images', 'user_ids', 'membership', 'state', 'moderator', 'networkUid',
                'network', 'uid', 'postCount', 'requestCount', 'shareUrl'
            ]
            # Remove specified fields
            for field in fields_to_remove:
                channel_details.pop(field, None)
            if 'moderator' in channel_details and isinstance(channel_details['moderator'], dict):
                channel_details['moderator'].pop('images', None)

            channel_member_list_view = ChannelMemberListView()
            channel_member_list_view.request = request
            channel_member_list_view.user = request.user
            channel_members_response = channel_member_list_view.get(request, channel_uid=channel_uid)
            modified_members = channel_members_response.data.get('objects', [])
            for member in modified_members:
                member.pop('member_role', None)
                if 'user' in member and 'images' in member['user']:
                    member['user'].pop('images', None)

            combined_data = {
                "channel_details": channel_detail_response.data,
                "channel_members": {
                    "count": channel_members_response.data.get('count'),
                    "next": channel_members_response.data.get('next'),
                    "previous": channel_members_response.data.get('previous'),
                    "offset": channel_members_response.data.get('offset'),
                    "objects": modified_members
                }
            }

            analysis_Team = """
            Based on the provided Team data (given as a JSON response), please perform the following tasks:

            1. Create a comprehensive Team overview in paragraph form. This overview should include:
            - Team name 
            - Team purpose or main objective
            - Team members (list all members with their roles and responsibilities)
            - Team structure and hierarchy (if available)
            - Team's primary challenges and goals

            2. Extract and summarize 5-6 key points from the Team data, focusing on:
            - Team composition and expertise
            - Team planning and management strategies
            - Team dynamics and collaboration methods
            - Key achievements or milestones
            - Areas for improvement or growth

            Guidelines:
            - Present all information in clear, concise language suitable for both technical and non-technical readers.
            - Use complete sentences and avoid jargon unless absolutely necessary.
            - Before listing the key points, state: "The following key points are extracted and summarized from the provided Team data:"
            - If any requested information is not available in the team data, clearly indicate its absence.
            - Avoid using phrases like "Sure," "Certainly," or "Here's the information you requested." Instead, begin directly with the content.
            - Focus solely on providing the requested analysis without any additional commentary.

            Please analyze the following JSON response containing Team details and create a comprehensive overview of the Team:

            Team data:
            """ + str(combined_data)

            payload = {
                "Text": analysis_Team,
                # "DomainName" : domain_name
                "DomainName" : "peerbieinfo36-mpyucv"
            }
            response = self.send_message(payload)
            return Response({"original_response": response.json()}, status=response.status_code)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
    def send_message(self, payload):
        message_api_view = MessageAPIView()
        return message_api_view.send_request(payload)


class CombinedProjectDataView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request, project_uid):
        try:
            # payload = json.loads(request.body)
            # domain_name = payload.get('DomainName')
            # print("DomainName:", domain_name)

            project = get_object_or_404(Project.objects.filter(
                uid=project_uid, 
                visible_users__contains=[request.user.id]
            ).annotate_for_user(request.user))

            sections = Section.objects.filter(project=project)
            todo= ToDo.objects.filter(project=project)
            
            project_data = ProjectSerializer(project, user=request.user).data
            sections_data = SectionSerializer(sections, many=True, user=request.user).data
            todos_data = ToDoSerializer(todo, many=True).data

            # Combine all data
            combined_data = {
                "project": project_data,
                "sections": sections_data,
                "todos": todos_data
            }
            # analysis_project = """
            #    Based on the provided project data (given as a JSON response), please perform the following tasks:

            #     Create a comprehensive project overview in paragraph form. Include:
            #     Project name
            #     Username
            #     Due date
            #     Estimated time
            #     Actual time
            #     Team members (with roles if available)
            #     Project description or objectives
            #     List of all tasks with their status
            #     Any other relevant information

            #     Extract and summarize 5-6 key points from the project data, focusing on:
            #     Project planning and management
            #     Team dynamics and collaboration
            #     Challenges faced and solutions implemented
            #     Notable achievements or milestones
            #     Resource allocation and utilization

            #     Provide a clear, easy-to-read project plan that includes:
            #     Project Name
            #     Project Assignee (the active user)
            #     Project Due Date (send the only date)
            #     Sections or Tasks (with subtasks if applicable)

            #     For each task or section, include:
            #     Description
            #     Estimated duration
            #     Dependencies (if any)
            #     Responsible team member(s)

            #     Format the project plan as follows:
            #     Project Plan:
            #     Project Name: [Name]
            #     Project Assignee: [Name] ([Role])
            #     Project Due Date: [Date]
            #     Sections and Tasks:
            #     [Section Name]
            #     Assignee: [Name]
            #     Tasks:
            #     [Task Name]
            #     Due Date: [Date]
            #     Assignee: [Name]

            #     [Repeat for each section and task]
            #     Important notes:
            #     Present information clearly for both technical and non-technical users.
            #     Use complete sentences and avoid technical jargon unless necessary.
            #     If any requested information is not available, clearly state so.
            #     Provide only the requested information without additional comments or explanations.
            #     """ + str(combined_data)
            
            analysis_project = """
            Based on the provided project data (given as a JSON response), please perform the following tasks:

            1. Create a comprehensive project overview in paragraph form. Include:
            - Project name
            - Username
            - Due date
            - Estimated time
            - Actual time
            - Team members (with roles if available)
            - Project description or objectives
            - List of all tasks with their status
            - Any other relevant information

            2. Extract and summarize 5-6 key points from the project data, focusing on:
            - Project planning and management
            - Team dynamics and collaboration
            - Challenges faced and solutions implemented
            - Notable achievements or milestones
            - Resource allocation and utilization

            3. Provide a clear, easy-to-read project plan that includes:
            - Project Name
            - Project Assignee (the active user)
            - Project Due Date
            - Sections or Tasks (with subtasks if applicable)

            For each task or section, include:
            - Description
            - Estimated duration
            - Dependencies (if any)
            - Responsible team member(s)

            Format the project plan as follows:
            Project Plan:
            Project Name: [Name]
            Project Assignee: [Name] ([Role])
            Project Due Date: [Date]
            Sections and Tasks:
            [Section Name]
            - Assignee: [Name]
            - Tasks:
                - [Task Name]
                - Due Date: [Date]
                - Assignee: [Name]

            [Repeat for each section and task]

            Important notes:
            - Present information clearly for both technical and non-technical users.
            - Use complete sentences and avoid technical jargon unless necessary.
            - If any requested information is not available, clearly state so.
            - Provide only the requested information without additional comments or explanations.
            """
            analysis_project += str(combined_data)

            payload = {
                "Text": analysis_project,
                # "DomainName" : domain_name
                "DomainName" : "peerbieinfo36-mpyucv"
            }
            response = self.send_message(payload)
            return Response({
                "original_response": response.json()
            }, status=response.status_code)

        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def send_message(self, payload):
        message_api_view = MessageAPIView()
        return message_api_view.send_request(payload)
    
class CombinedEmployeeDataView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request, network_uid, member_uid):
        try :
             # Get membership details
            membership_detail_view = MembershipDetailView()
            membership_detail_view.request = request
            membership_detail_view.user = request.user
            response = membership_detail_view.get(request, network_uid, member_uid)
        
            # Get member activities
            member = get_object_or_404(Member, pk=member_uid)
            activity_detail_view = ActivityLog.objects.filter(member=member)
            activity_data = ActivityLogSerializer(activity_detail_view, many=True).data

            # Get post details
            posts = Post.objects.filter(member=member)
            post_count = posts.count()
            post_ids = posts.values_list('uid', flat=True)
            like_count = Like.objects.filter(post_id__in=post_ids).count()
            comment_count = Comment.objects.filter(post_id__in=post_ids).count()

            # Get project and task details
            projects = Project.objects.filter(
                        network_id=network_uid,
                        visible_users__contains=[request.user.id]
                    ).annotate_for_user(request.user)
            
            project_ids = projects.values_list('uid', flat=True)
            combined_projects = []
            for project, uid in zip(projects, project_ids):
                combined_projects.append({
                    'project': project,
                    'uid': uid
                })
            tasks = ToDo.objects.filter(project_id__in=project_ids)
            task_details = tasks.values('uid','title', 'created','priority','due_time','one_off','in_progress_date','number_of_opens','open_date','estimated_time','project_id','development_time','status')
            
            combined_response = {
                "membership_details": response.data,
                "activity_log": activity_data,
                "Project Names": combined_projects,
                "Task_details" : task_details,
                "post_count" : post_count,
                "like_count" : like_count,
                "comment_count" : comment_count
                }
            analysis_team = """
                To evaluate the employee's performance, please provide the following details based solely on the JSON data:

                Title:
                Department:
                Daily Working Hours Throughout the Week(Only Monday,Tuesday,etc not send the dates):
                Weekly Task Change:
                - Average Number of Tasks Started Each Day:
                - Average Number of Tasks Completed Each Day:
                - Daily Average Task Difference:
                Tasks Worked on During the Week(Only Monday,Tuesday,etc) and Time Spent (including on-time or overdue status):
                Please filter the Project and task information in this json and create the all Projects overviews
                For all project:
                Example like this 
                Project Mercury:
                - Total Tasks: 20
                - Planning: 5 tasks
                - Execution: 10 tasks
                - Closing: 5 tasks
                - Tasks Assigned to Employee: 10 tasks
                - Completed: 7 tasks
                Tasks
                - Client Kickoff Meeting Preparation: Due 01/01/2024, Priority: High (Completed)
                - Team Stand-up Meeting: Due 02/01/2024, Priority: Medium (Completed)
                - Develop Project Charter: Due 03/01/2024, Priority: High (Completed)
                - Internal Project Review Meeting: Due 04/01/2024, Priority: Medium (Completed)
                - Review and Approve Deliverables: Due 05/01/2024, Priority: High (Completed)
                - Project Plan Development: Due 06/01/2024, Priority: High (Completed)
                - Define Project Milestones: Due 07/01/2024, Priority: High (Completed)
                - *Overdue: 2 tasks
                    - Resource Allocation Planning: Due 08/01/2024, Priority: Medium (Overdue)
                    - Risk Mitigation Planning: Due 09/01/2024, Priority: High (Overdue)
                - On-time: 1 task
                    - Stakeholder Communication Planning:** Due 10/01/2024, Priority: Medium (On-time)

                - Tasks Assigned to Others: 10 tasks
                - Completed: 8 tasks
                - Overdue: 1 task
                - On-time: 1 task
                - Overall Project Progress: 75% (please full-fill all this requirement)

                Number of Overdue Tasks:
                Number of Posts Shared on the App:
                Engagement Metrics for Posts (Not send in the decimal):
                - Average Likes per Post:
                - Average Comments per Post:
                Messaging Activity with Team Members:
                - Average Message Exchanges per Week:

                Important notes:
                - Include only information present in the JSON data.
                - Do not invent or assume any details not explicitly provided.
                - Omit any fields that are empty or undefined in the data.
                - Present the data in a clear, structured format.
                - For tasks, include due date and priority level when available.

                After providing this information, I'll offer a brief analysis of the employee's performance based on the data presented.

                """ + str(combined_response)
            
            payload = {
                "Text": analysis_team,
                "DomainName" : "peerbieinfo36-mpyucv"
            }
            response = self.send_message(payload)

            return Response({
                "original_response": response.json()}, status=response.status_code)
            # return response
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def send_message(self, payload):
        message_api_view = MessageAPIView()
        return message_api_view.send_request(payload)
    

class SuggestProjectTask(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request, project_uid):
        try:
            project = get_object_or_404(Project.objects.filter(
                uid=project_uid, 
                visible_users__contains=[request.user.id]
            ).annotate_for_user(request.user))

            project_data = ProjectSerializer(project, user=request.user).data
            
            analysis_project = """
            Create new tasks based on the project information provided. Do not use any tasks that are already defined in the project. 
            For each new task, include the task name and due date. 
            Please ensure that the tasks are relevant and accurately reflect the project data.
            Task Name:
            Due Date:            
            Provide only the Task details without any additional comments or introductory statements:

            Project Information:
            """ + str(project_data)


            payload = {
                "Text": analysis_project,
                "DomainName" : "peerbieinfo36-mpyucv"
            }
            response = self.send_message(payload)
            return Response({"original_response": response.json()}, status=response.status_code)

        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def send_message(self, payload):
        message_api_view = MessageAPIView()
        return message_api_view.send_request(payload)