import firebase_admin
from firebase_admin import credentials, messaging
from django.conf import settings

# Initialize the Firebase Admin SDK only once
try:
    if not firebase_admin._apps:
        cred = credentials.Certificate(settings.FCM_SERVER_KEY_PATH)
        firebase_admin.initialize_app(cred)
        print("Firebase Admin SDK initialized successfully.")
    else:
        print("Firebase Admin SDK is already initialized.")
except Exception as e:
    print(f"Error initializing Firebase Admin SDK: {e}")

def send_individual_message(device, data):
    platform = device.os
    token = device.token
    notification = messaging.Notification(title=data.get("message_title"), body=data.get("message_body"))

    if platform == 0:
        message = messaging.Message(
            notification=notification,
            token=token,
            android=messaging.AndroidConfig(
                priority='high',
            )
        )
    elif platform == 1:
        message = messaging.Message(
            notification=notification,
            token=token,
            apns=messaging.APNSConfig(
                headers={'apns-priority': '10'},
                payload=messaging.APNSPayload(
                    aps=messaging.Aps(
                        alert=messaging.ApsAlert(
                            title=data.get("message_title"),
                            body=data.get("message_body"),
                        ),
                        content_available=True,
                        badge=1,
                        sound='default',
                    ),
                    custom_data=data
                ),
            )
        )
    elif platform == 2:
        message = messaging.Message(
            notification=notification,
            token=token,
            webpush=messaging.WebpushConfig(
                headers={'Urgency': 'high'},
                notification=messaging.WebpushNotification(
                    title=data.get("message_title"),
                    body=data.get("message_body"),
                ),
                data=data
            )
        )
    else:
        print(f"Unknown platform: {platform}")
        return

    try:
        response = messaging.send(message)
        print(f'Successfully sent message: {response}')
    except Exception as e:
        print(f"Error sending message to {platform}: {e}")