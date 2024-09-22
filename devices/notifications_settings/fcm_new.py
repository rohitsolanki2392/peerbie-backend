import firebase_admin
from firebase_admin import credentials, messaging
from django.conf import settings

# Initialize the Firebase Admin SDK
if not firebase_admin._apps:
    try:
        cred = credentials.Certificate(settings.FCM_SERVER_KEY_PATH)
        firebase_admin.initialize_app(cred, name='default')
        print("Firebase Admin SDK initialized successfully.")
    except Exception as e:
        print(f"Error initializing Firebase Admin SDK: {e}")
else:
    print("Firebase Admin SDK is already initialized.")


def send_batch_data_messages(devices, data):
    data = {key: value if value is not None else 'null' for key, value in data.items()}
    notification = messaging.Notification(title=data["message_title"], body=data["message_body"])

    for platform in devices:
        tokens = devices[platform]
        if platform == 'android':
            messages = [
                messaging.Message(
                    notification=notification,
                    token=token,
                    android=messaging.AndroidConfig(
                        priority='high',
                    )
                ) for token in tokens
            ]
        elif platform == 'ios':
            messages = [
                messaging.Message(
                    notification=notification,
                    token=token,
                    apns=messaging.APNSConfig(
                        headers={'apns-priority': '10'},
                        payload=messaging.APNSPayload(
                            aps=messaging.Aps(
                                alert=messaging.ApsAlert(
                                    title=data["message_title"],
                                    body=data["message_body"],
                                ),
                                content_available=True,
                                badge=1,
                                sound='default',
                            ),
                            custom_data=data
                        ),
                    )
                ) for token in tokens
            ]
        elif platform == 'web':
            messages = [
                messaging.Message(
                    notification=notification,
                    token=token,
                    webpush=messaging.WebpushConfig(
                        headers={'Urgency': 'high'},
                        notification=messaging.WebpushNotification(
                            title=data["message_title"],
                            body=data["message_body"],
                        ),
                        data=data
                    )
                ) for token in tokens
            ]
        else:
            raise ValueError(f"Unknown platform: {platform}")

        try:
            response = messaging.send_all(messages)
            print(f'Successfully sent messages: {response.success_count}')
            print(f'Failed messages: {response.failure_count}')
            for resp in response.responses:
                if resp.success:
                    print('Successfully sent message:', resp.message_id)
                else:
                    print('Failed to send message:', resp.exception)
        except Exception as e:
            print(f"Error sending messages: {e}")