import io
from datetime import datetime
from PyPDF2 import PdfReader
from openpyxl import load_workbook
from docx import Document
# from PIL import Image
# import pytesseract
import requests
from datetime import timedelta
from django.conf import settings
from django.db import models
from django.contrib.auth.models import User
import peerbie.celery as peerbie_celery
from manageable_apps.models import CustomApp, TableItem
from manageable_apps.serializers import TableItemSerializer, AiSourceSerializer
from rest_framework_simplejwt.tokens import RefreshToken


@peerbie_celery.app.task
def update_table_items(app_uid):
    app = CustomApp.objects.get(uid=app_uid)
    app.update_table_items()



def read_file_from_url(value):
    """
    Read and extract text from various file types (PDF, Excel, Word, Images)
    Returns extracted text content as string
    """
    if len(value['preview_images']) == 0:
        return ""
    url = value['preview_images'][0]['url']
    file_type = value['preview_images'][0]['type']
    
    try:
        response = requests.get(url)
        response.raise_for_status()
        file_content = io.BytesIO(response.content)
        
        # PDF files
        if file_type == 'application/pdf':
            try:
                pdf_reader = PdfReader(file_content)
                text = ""
                for page in pdf_reader.pages:
                    text += page.extract_text() + "\n"
                return text.strip()
            except Exception as e:
                print(f"Error reading PDF: {e}")
                return f"[PDF file - could not extract text: {str(e)}]"
        
        # Excel files
        elif file_type in ['application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 
                          'application/vnd.ms-excel']:
            try:
                workbook = load_workbook(file_content, data_only=True)
                text = ""
                for sheet_name in workbook.sheetnames:
                    sheet = workbook[sheet_name]
                    text += f"\n--- Sheet: {sheet_name} ---\n"
                    for row in sheet.iter_rows(values_only=True):
                        row_text = "\t".join([str(cell) if cell is not None else "" for cell in row])
                        if row_text.strip():
                            text += row_text + "\n"
                return text.strip()
            except Exception as e:
                print(f"Error reading Excel: {e}")
                return f"[Excel file - could not extract text: {str(e)}]"
        
        # Word documents
        elif file_type in ['application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                          'application/msword']:
            try:
                doc = Document(file_content)
                text = ""
                for paragraph in doc.paragraphs:
                    text += paragraph.text + "\n"
                # Also extract text from tables
                for table in doc.tables:
                    for row in table.rows:
                        row_text = "\t".join([cell.text for cell in row.cells])
                        text += row_text + "\n"
                return text.strip()
            except Exception as e:
                print(f"Error reading Word document: {e}")
                return f"[Word document - could not extract text: {str(e)}]"
        
        # Text files (plain text, CSV, etc.)
        elif file_type.startswith('text/') or file_type in ['text/plain', 'text/csv', 'application/csv']:
            try:
                # Try to decode as UTF-8, fallback to latin-1 if that fails
                try:
                    text = file_content.read().decode('utf-8')
                except UnicodeDecodeError:
                    file_content.seek(0)
                    text = file_content.read().decode('latin-1')
                return text.strip()
            except Exception as e:
                print(f"Error reading text file: {e}")
                return f"[Text file - could not extract text: {str(e)}]"
        
        # # Image files (using OCR)
        # elif file_type.startswith('image/'):
        #     try:
        #         image = Image.open(file_content)
        #         # Use OCR to extract text from image
        #         text = pytesseract.image_to_string(image)
        #         return text.strip() if text.strip() else "[Image file - no text detected]"
        #     except Exception as e:
        #         print(f"Error reading image: {e}")
        #         return f"[Image file - could not extract text: {str(e)}]"
        
        # Unsupported file type
        else:
            return f"[Unsupported file type: {file_type}]"
            
    except Exception as e:
        print(f"Error reading file from URL: {e}")
        return f"[Error reading file: {str(e)}]"



def get_mapped_field_data(data, mapped_field):
    """
    Get the value of a mapped field from the data dictionary.
    """
    for item in data:
        if item['name'] == mapped_field:
            return item['value']
    return None


@peerbie_celery.app.task
def call_ai_agent_api(table_item_uid, token):
    """
    Call the agent API using requests module pass the instance description and in header pass x-api-key
    """

    API_KEY = settings.AUTH_AGENT_API_KEY
    table_item = TableItem.objects.get(uid=table_item_uid)
    app = table_item.app

    instructions = table_item.action.get('aiInstructions', '')

    instructions += """\n\nFor your reference: The actual state(s) available for this task: """
    for state in table_item.action.get('states', []):
        instructions += f"**'{state['state']}' and the UID of the state is '{state['uid']}'**" + "\n"

    profile = None
    if table_item.action and "assignedUser" in table_item.action and table_item.action["assignedUser"]:
        user = User.objects.filter(profile__uid=table_item.action["assignedUser"]["username"]).first()
        profile = user.profile

    if not profile:
        print(f"No profile found for Agent {table_item.action}")
        return

    ai_agent_config = profile.ai_agent_config
    if not ai_agent_config:
        print(f"No AI agent config found for Agent {profile.user}")
        return

    # if ai_agent_config.ai_instruction_required:
    #     if not instructions:
    #         print("No instructions provided")
    #         return
    # else:
    #     instructions = ""
    
   
    serializer = TableItemSerializer(instance=table_item)
    data = serializer.data

    item_data = ""
    for item in data['data']:
        if item['type'] != 'attachment':
            item_data += f"{item['name']}\n: {item['value']}\n\n"
        else:
            value = read_file_from_url(item['value'])
            if value:
                item_data += f"{item['name']}\n: {value}\n\n"

    sources = app.ai_sources.filter(state_uid=table_item.action['uid'])
    serializered_source_str = ''
    if sources:
        for source in sources:
            if source.title.lower().strip() == get_mapped_field_data(data['data'], source.mapped_field).lower().strip():
                serializered_source_str += f"{source.title}:\n {source.description}\n\n"


    token = None
    refresh = RefreshToken.for_user(profile.user)
    token = refresh.access_token
    # set expiry time for token to 10 min
    token.set_exp(lifetime=timedelta(minutes=10))

    payload = {
        "instruction": instructions,
        "item_data": item_data,
        "reference": serializered_source_str,
        "token": str(token),
        "table_item_uid": str(table_item.uid),
        "current_date_time": str(datetime.now()),
    }

    # Load additional fields from config
    try:
        for field_str in ai_agent_config.fields_required.split(','):
            field_names = [field.strip() for field in field_str.split('__')]
            obj = table_item
            value = None
            for field_name in field_names:
                if hasattr(obj, field_name):
                    obj = getattr(obj, field_name)
            if not isinstance(obj, models.Model):
                value = obj
            if value is not None:
                payload['_'.join(field_names)] = value
    except AttributeError:
        print(f"Invalid field path: {field_str}")
        return


    print(payload)
    api_url = ai_agent_config.api_url
    api_key = ai_agent_config.api_key

    headers = {
        "Content-Type": "application/json",
        "x-api-key": api_key,
    }

    response = requests.post(
        api_url,
        json=payload,
        headers=headers,
    )

    if response.status_code == 200:
        print(f"Agent API called successfully for TableItem {table_item.uid}")
    else:
        print(f"Agent API response error: {response.text}")
