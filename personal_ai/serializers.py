from api.serializers import BaseModelSerializer  

class PeerbieAiAssistantSerializer(BaseModelSerializer):
    def base_data(self, obj):
        return {
            "id": obj.id,
            "conversation_id": str(obj.conversation_id),
            "user": str(obj.user),
            "network": str(obj.network_id),
            "user_message": obj.user_message,
            "ai_message": obj.ai_message,
            "created_at": str(obj.created_at),
        }

    def _summarized(self, obj):
        data = {
            "id": obj.id,
            "conversation_id": str(obj.conversation_id),
            "user": str(obj.user),
            "network": str(obj.network_id),
            "user_message": obj.user_message,
            "ai_message": obj.ai_message,
            "created_at": obj.created_at,
        }
        return data

    def _simplified(self, obj):
        return self._summarized(obj)
    

class MyTwinConversationSerializer(BaseModelSerializer):
    def base_data(self, obj):
        return {
            "id": obj.id,
            "conversation_id": str(obj.conversation_id),
            "member": str(obj.member_id),
            "network": str(obj.network_id),
            "user_message": obj.user_message,
            "ai_message": obj.ai_message,
            "created_at": str(obj.created_at),
            "save_message": obj.save_message
        }

    def _summarized(self, obj):
        return {
            "id": obj.id,
            "conversation_id": str(obj.conversation_id),
            "member": str(obj.member_id),
            "network": str(obj.network_id),
            "user_message": obj.user_message,
            "ai_message": obj.ai_message,
            "created_at": obj.created_at,
            "save_message": obj.save_message
        }

    def _simplified(self, obj):
        return self._summarized(obj)
    
class BucepAiAssistantSerializer(BaseModelSerializer):
    def base_data(self, obj):
        return {
            "id": obj.id,
            "conversation_id": str(obj.conversation_id),
            "user": str(obj.user),
            "user_message": obj.user_message,
            "ai_message": obj.ai_message,
            "created_at": str(obj.created_at),
        }

    def _summarized(self, obj):
        data = {
            "id": obj.id,
            "conversation_id": str(obj.conversation_id),
            "user": str(obj.user),
            "user_message": obj.user_message,
            "ai_message": obj.ai_message,
            "created_at": obj.created_at,
        }
        return data

    def _simplified(self, obj):
        return self._summarized(obj)
    