from django.contrib import admin
from .models import Conversation, Message,Peerbie_ai_assistant,MyTwinConversation

# admin.site.register(ChatConversation)
admin.site.register(Conversation)
admin.site.register(Message)
admin.site.register(Peerbie_ai_assistant)
admin.site.register(MyTwinConversation)