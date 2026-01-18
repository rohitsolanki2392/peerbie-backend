import sys
import json
import redis
import os

from django.conf import settings

def publish_notification(user_id: str, network_id: str, message: str):
    """Publish a notification to a user's Redis channel"""
    
    # Connect to Redis
    redis_host = settings.BRAIN_REDIS_HOST
    redis_port = int(settings.BRAIN_REDIS_PORT)
    
    redis_client = redis.Redis(host=redis_host, port=redis_port, decode_responses=True)
    
    try:
        channel_name = f"notifications:{network_id}:{user_id}"
        
        # Publish the message
        subscribers = redis_client.publish(channel_name, message)
        
        print(f"✅ Published to channel: {channel_name}")
        print(f"📊 Active subscribers: {subscribers}")
        print(f"📨 Message: {message}")
        
        if subscribers == 0:
            print("⚠️  Warning: No active subscribers for this user")
        
    finally:
        redis_client.close()