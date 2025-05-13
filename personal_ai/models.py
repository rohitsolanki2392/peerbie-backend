import uuid
from django.db import models
from django.contrib.auth.models import User  # Use Django's built-in User model
from networks.models import Network,Member


class Conversation(models.Model):
    conversation_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    username = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Conversation {self.conversation_id} - User {self.username}"


class Message(models.Model):
    conversation = models.ForeignKey(Conversation, related_name="messages", on_delete=models.CASCADE)
    role = models.CharField(max_length=20)  # 'user' or 'AI agent'
    content = models.TextField()
    timestamp = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Message by {self.role} in Conversation {self.conversation.conversation_id}"
    
class Peerbie_ai_assistant(models.Model):
    network = models.ForeignKey(Network, on_delete=models.CASCADE)
    user_message = models.TextField()
    ai_message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    conversation_id = models.UUIDField(default=uuid.uuid4, null=True, blank=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)

    def __str__(self):
        return f"Conversation {self.user.username}for Network UID {self.network} at {self.created_at}"
    

class MyTwinConversation(models.Model):
    network = models.ForeignKey(Network, on_delete=models.CASCADE)
    member = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="conversations")
    user_message = models.TextField()
    ai_message = models.TextField()
    conversation_id = models.UUIDField(default=uuid.uuid4, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    save_message = models.CharField(max_length=50, blank=True, null=True)
    message_store_id = models.JSONField(blank=True, null=True)


    def __str__(self):
        return f"Conversation {self.conversation_id}: {self.user_message} -> {self.ai_message}"
    

class BucepAIConversation(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)
    user_message = models.TextField()
    ai_message = models.TextField()
    conversation_id = models.UUIDField(default=uuid.uuid4, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Conversation ({self.conversation_id}) - {self.user}"
    