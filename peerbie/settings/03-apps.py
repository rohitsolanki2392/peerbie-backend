# Configuration specific to the applications in the project
import os.path
import os

FACEBOOK_APP_ID = os.getenv("FACEBOOK_API_SECRET", "255230181172417")
FACEBOOK_API_SECRET = os.getenv("FACEBOOK_API_SECRET", "")


# ACCOUNTS_PLAN_ACTIVATIONS = {0: 0, 1: 3, 2: 15, 3: 40}

# Devices
DEVICES_APNSCERT_PATH = "/etc/ssl/apns-cert.pem"
DEVICES_APNSCERT_MERCHANT_PATH = "/etc/ssl/apns-cert-merchant.pem"
DEVICES_FCM_KEY = "ya29.c.c0ASRK0GYPlEYpPXMskpEGGC45eG-6R6ZxkcYUVfLp7fScbyhRzAZ16T5zGDxcU70_UjzuwFmH95RuU5X-NRYmG01CGrm9HCIofQQ_1zLeK4z8vlt_ViPugMVbcamJzH9H0_YyR6sPjKpJcUuYWUAMNzrZsXrRrxpmP7CqInbocTErDnH8I5B_2q8d4v13daHx7Ipndd1p3Mbg1bQesy7TxkWj7YPNQGyEhGgmITXvq3JeoLKIkxUu8f6pvVncX5VL3F37TkyJVjXmHbjg-cWkiLG8caXTQ12CWAv1Rhir7QpL2GGCWbS4IIg3BDj30M7QSLlLrFmSWoAEqFHndbJfnicPcP3xKiPoAfu-FC-Anu5IFxVX8T2lYBcaL385Dq11qkXcmy37_XiffiXOqqrOvo6wYjjYlt98xSunyMuVqg8SayaMg09BVmYxOUh3rg2Qsp93xbg7ll3uZrZqwmsJ7S2wXnQB79cBISsIg4sXmiku36-ZW0cBfQ1iIZhFFaJ1ZSWQsqnMc2gWjl4ZfoxR_B18xx_Qa7R6Xd-9OIrlJ80-gMws2Z9UQtJOudp4gvm-OV8r9nhB9StjthuYj9X1iVb77zSS5n8MYd1bReRX4Ycbx4dryJh6_gwoI9tvJwnbzY2aRilOS7IvpISRkjl6ge0nJx686zleB--X_18RqzUYWhz2RIul8-ugqBrathfckvs8SOnRXh5Ukmb4qM0XVbed_thW1ayiik9FQrOsYVJrj5FnaW7iSjwjkFyRQmQ2RcU3c4nrp-JzVY3-eU9khop-vJJw5Ft1-BQpU16JtotFyIXeIBs0-bQ-oZonFiw2dV1FVU1VUrn1rilfqaOIJ8Vgw73Yso8MlaRfk5aRQbw2mY6j1XI1Q6jgmqOf6lvR6Vsv6u3-0k7m4phBtx7riWJj9bSYXJxm6vOZ7XBwrB1-d4F6wBruQj5Md0XdxczRcw5aViOqqefx2ivdVac7nkkScQ5qeaU4QWz_fibkM66FfyfYj7dr6iI"


# AWS SES SMTP configuration
DEFAULT_FROM_EMAIL = "noreply@peerbie.com"
EMAIL_HOST = "email-smtp.us-west-2.amazonaws.com"
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "AKIAIZBKGCDPTB72EB2Q")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_PORT = 587
EMAIL_USE_TLS = True
AWS_SES_REGION_NAME = "us-west-2"


GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")

# Stripe keys
STRIPE_LIVE_KEY = os.getenv("STRIPE_LIVE_KEY", "")


# twilio credentials for sending sms
TWILIO_NO = "+14159410512"
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "AC263a8a636bdf0c31a3fd82587a8ff07b")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "")


# FOURSQUARE keys

FOUR_SQ_CLIENT_ID = "YQQ4GSTIHB0IO3M42U4VOMTJLHNKFUR1WZWWMK53RTY1NXIQ"
FOUR_SQ_CLIENT_SECRET = os.getenv("FOUR_SQ_CLIENT_SECRET", "")


# ZOOM KEYS
ZOOM_API_KEY = os.getenv("ZOOM_API_KEY", "")
ZOOM_SECRET_KEY = os.getenv("ZOOM_SECRET_KEY", "")

ZOOM_CLIENT_ID = os.getenv("ZOOM_CLIENT_ID", "")
ZOOM_CLIENT_SECRET_KEY = os.getenv("ZOOM_CLIENT_SECRET_KEY", "")

# ZOOM_VARIFICATION = 'Sc71v7BrSpKkFDaTFwWWNQ'
ZOOM_VARIFICATION = os.getenv("ZOOM_VARIFICATION", "")

BRANCH_IO = {
    "university": "key_live_mpOUMcC2dXVfFWW2OCK7johcqxg4CTQI",
    "enterprise": "key_live_nnRTMhyc6m4tzB10XZTNUkkhsulN3ZZt",
    "8e41ca150430462fa44a0092272cef32": "key_live_biINPfDWeZC5YMs07xPAdbeiztnXjBYC",
    "d4a83e5557114c38b03a282e363e36b8": "key_live_agQKTvfUyi0PeaH0wuenBnhbwyjXXPQz",
    "43c71bff-19bb-42fa-bbdc-eb2bdb46d7cb": "key_live_eeZgEZ0seDxB9TZQtrS16abdvAmUOjgz",
    "9405571b-8df0-4ea6-80cf-5a4ff294874b": "key_live_cd9OGvOr70Y6YJXTDyFSFhbgEujQjPIH",
}


PAYMENTS_SCRIPTS_SECRET = os.getenv("PAYMENTS_SCRIPTS_SECRET", "")


GOOGLE_OAUTH_REDIRECT_URI = os.getenv("GOOGLE_OAUTH_REDIRECT_URI", "https://my.peerbie.com/oauth")
GOOGLE_OAUTH_CLIENT_ID = os.getenv("GOOGLE_OAUTH_CLIENT_ID", "")
GOOGLE_OAUTH_CLIENT_SECRET = os.getenv("GOOGLE_OAUTH_CLIENT_SECRET", "")

GOOGLE_OAUTH_SCOPE = ["https://www.googleapis.com/auth/admin.directory.user"]
GOOGLE_WEBHOOK_URL = os.getenv("GOOGLE_WEBHOOK_URL", "https://api.peerbie.com/alpha/gd-notifications/")


SOCIAL_AUTH_GOOGLE_OAUTH2_KEY = GOOGLE_OAUTH_CLIENT_ID
SOCIAL_AUTH_GOOGLE_OAUTH2_SECRET = GOOGLE_OAUTH_CLIENT_SECRET

# GOOGLE_OAUTH_AUTHORIZE_URL = ""

AZURE_OAUTH_REDIRECT_URI = os.getenv("AZURE_OAUTH_REDIRECT_URI", "https://my.peerbie.com/oauth")
# AZURE_CLIENT_ID = "0a0e83e5-af1f-4997-80f0-d3ee0739214f"
# AZURE_OBJECT_ID = "b273132d-8cfd-4c59-b3a3-b05114f1e83e"
# AZURE_SCOPE = ["https://graph.microsoft.com/Directory.Read.All"]
# AZURE_TENANT_ID = "e85c6c72-0f18-4845-9085-93907e35a230"
# AZURE_CLIENT_SECRET = "aaJ7Q~y.uiyMtDq6iRoM4oYkFgeiDhhN9nh7O"


AZURE_CLIENT_ID = os.getenv("AZURE_CLIENT_ID", "")
AZURE_OBJECT_ID = os.getenv("AZURE_OBJECT_ID", "")
AZURE_SCOPE = ["https://graph.microsoft.com/Directory.Read.All"]
AZURE_SCOPE_2 = ["https://graph.microsoft.com/Calendars.ReadWrite", "https://graph.microsoft.com/Calendars.Read"]#, "offline_access", "openid", "profile"]
AZURE_TENANT_ID = os.getenv("AZURE_TENANT_ID", "")
AZURE_CLIENT_SECRET = os.getenv("AZURE_CLIENT_SECRET", "")

ACS_URL = os.getenv("ACS_URL", "https://api.peerbie.com/complete/saml/")
IDENTITY_URL = os.getenv("IDENTITY_URL", "https://my.peerbie.com/network")


SOCIAL_AUTH_APPLE_ID_CLIENT = os.getenv("SOCIAL_AUTH_APPLE_ID_CLIENT", "")  # Your client_id com.application.your, aka "Service ID"
SOCIAL_AUTH_APPLE_ID_TEAM = os.getenv("SOCIAL_AUTH_APPLE_ID_TEAM", "")  # Your Team ID, ie K2232113
SOCIAL_AUTH_APPLE_ID_KEY = os.getenv("SOCIAL_AUTH_APPLE_ID_KEY", "")  # Your Key ID, ie Y2P99J3N81K
SOCIAL_AUTH_APPLE_ID_SECRET = """
-----BEGIN PRIVATE KEY-----
MIGTAgEAMBMGByqGSM49AgEGCCqGSM49AwEHBHkwdwIBAQQgrkrT9RZV8rX/jaq+
/Wi56mZW8DSmXImXDcphMEPUVdigCgYIKoZIzj0DAQehRANCAAQx27YpYoXtk2dO
CYkk9GZNepwT5tRB9yJLY3xs8m1Y+whwKWE7aeSHf4twdSrhLlToCL1CiF+YC5zQ
sCmyv7Gk
-----END PRIVATE KEY-----"""

BC_SOCIAL_AUTH_APPLE_ID_CLIENT = os.getenv("BC_SOCIAL_AUTH_APPLE_ID_CLIENT", "")  # Your client_id com.application.your, aka "Service ID"
BC_SOCIAL_AUTH_APPLE_ID_TEAM = os.getenv("BC_SOCIAL_AUTH_APPLE_ID_TEAM", "")              # Your Team ID, ie K2232113
BC_SOCIAL_AUTH_APPLE_ID_KEY = os.getenv("BC_SOCIAL_AUTH_APPLE_ID_KEY", "")               # Your Key ID, ie Y2P99J3N81K
BC_SOCIAL_AUTH_APPLE_ID_SECRET = """
-----BEGIN PRIVATE KEY-----
MIGHAgEAMBMGByqGSM49AgEGCCqGSM49AwEHBG0wawIBAQQgr8oj1a/zb/2FRxoI
7lTJsP4gpnaODwBTzUU0nhKSoGehRANCAASbIuZsf4zYHdcWfbz93QxVG12HAWqH
U5Q2NgM5//7HU+oDhpMLQlvQFTE3kFHniiQNOv0w3E/YXmgr9EQtPtLc
-----END PRIVATE KEY-----"""


CM_SOCIAL_AUTH_APPLE_ID_CLIENT = os.getenv("CM_SOCIAL_AUTH_APPLE_ID_CLIENT", "")  # Your client_id com.application.your, aka "Service ID"
CM_SOCIAL_AUTH_APPLE_ID_TEAM = os.getenv("CM_SOCIAL_AUTH_APPLE_ID_TEAM", "")              # Your Team ID, ie K2232113
CM_SOCIAL_AUTH_APPLE_ID_KEY = os.getenv("CM_SOCIAL_AUTH_APPLE_ID_KEY", "")               # Your Key ID, ie Y2P99J3N81K
CM_SOCIAL_AUTH_APPLE_ID_SECRET = """
-----BEGIN PRIVATE KEY-----
MIGTAgEAMBMGByqGSM49AgEGCCqGSM49AwEHBHkwdwIBAQQgsk6W/2wVa1LgRnUc
ecC+GRl0NJF7QbWKpsehL/aN3AigCgYIKoZIzj0DAQehRANCAARPio8YowPFc7l1
iV4Zavk6LBof2KdIycBM2crcOqiutBtAuc6KljtLh3dw38H2L/60z0ckLKTpAd9N
WqUGnf8T
-----END PRIVATE KEY-----"""


SOCIAL_AUTH_APPLE_ID_SCOPE = ["email", "name"]
SOCIAL_AUTH_APPLE_ID_EMAIL_AS_USERNAME = True  # If you want to use email as username


ALBATO_TOKEN = os.getenv("ALBATO_TOKEN", "")
MAILCHIMP_API_KEY = os.getenv("MAILCHIMP_API_KEY", "")

VEMIO_ACCESS_TOKEN = os.getenv("VEMIO_ACCESS_TOKEN", "")
VEMIO_CLIENT_ID = os.getenv("VEMIO_CLIENT_ID", "")
VEMIO_CLIENT_SECRET = os.getenv("VEMIO_CLIENT_SECRET", "")

BC_USERNAME = os.getenv("BC_USERNAME", "")
BC_PASSWORD = os.getenv("BC_PASSWORD", "")

AUTH_AGENT_API_KEY = os.getenv("AUTH_AGENT_API_KEY","IGAAJKZATkB2ZC1BZAFB6b0JRV0MtM")
AI_AGENT_API_URL = os.getenv("AI_AGENT_API_URL", "http://peerbie-agent-service/")