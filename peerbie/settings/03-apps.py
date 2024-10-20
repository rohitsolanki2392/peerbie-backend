# Configuration specific to the applications in the project
import os.path

FACEBOOK_APP_ID = '255230181172417'
FACEBOOK_API_SECRET = '46df24514a18fa5328c6209e456193f5'


# ACCOUNTS_PLAN_ACTIVATIONS = {0: 0, 1: 3, 2: 15, 3: 40}

# Devices
DEVICES_APNSCERT_PATH = '/etc/ssl/apns-cert.pem'
DEVICES_APNSCERT_MERCHANT_PATH = '/etc/ssl/apns-cert-merchant.pem'
DEVICES_FCM_KEY = 'ya29.c.c0ASRK0GYPlEYpPXMskpEGGC45eG-6R6ZxkcYUVfLp7fScbyhRzAZ16T5zGDxcU70_UjzuwFmH95RuU5X-NRYmG01CGrm9HCIofQQ_1zLeK4z8vlt_ViPugMVbcamJzH9H0_YyR6sPjKpJcUuYWUAMNzrZsXrRrxpmP7CqInbocTErDnH8I5B_2q8d4v13daHx7Ipndd1p3Mbg1bQesy7TxkWj7YPNQGyEhGgmITXvq3JeoLKIkxUu8f6pvVncX5VL3F37TkyJVjXmHbjg-cWkiLG8caXTQ12CWAv1Rhir7QpL2GGCWbS4IIg3BDj30M7QSLlLrFmSWoAEqFHndbJfnicPcP3xKiPoAfu-FC-Anu5IFxVX8T2lYBcaL385Dq11qkXcmy37_XiffiXOqqrOvo6wYjjYlt98xSunyMuVqg8SayaMg09BVmYxOUh3rg2Qsp93xbg7ll3uZrZqwmsJ7S2wXnQB79cBISsIg4sXmiku36-ZW0cBfQ1iIZhFFaJ1ZSWQsqnMc2gWjl4ZfoxR_B18xx_Qa7R6Xd-9OIrlJ80-gMws2Z9UQtJOudp4gvm-OV8r9nhB9StjthuYj9X1iVb77zSS5n8MYd1bReRX4Ycbx4dryJh6_gwoI9tvJwnbzY2aRilOS7IvpISRkjl6ge0nJx686zleB--X_18RqzUYWhz2RIul8-ugqBrathfckvs8SOnRXh5Ukmb4qM0XVbed_thW1ayiik9FQrOsYVJrj5FnaW7iSjwjkFyRQmQ2RcU3c4nrp-JzVY3-eU9khop-vJJw5Ft1-BQpU16JtotFyIXeIBs0-bQ-oZonFiw2dV1FVU1VUrn1rilfqaOIJ8Vgw73Yso8MlaRfk5aRQbw2mY6j1XI1Q6jgmqOf6lvR6Vsv6u3-0k7m4phBtx7riWJj9bSYXJxm6vOZ7XBwrB1-d4F6wBruQj5Md0XdxczRcw5aViOqqefx2ivdVac7nkkScQ5qeaU4QWz_fibkM66FfyfYj7dr6iI'


# AWS SES SMTP configuration
DEFAULT_FROM_EMAIL = 'noreply@peerbie.com'
EMAIL_HOST = 'email-smtp.us-west-2.amazonaws.com'
EMAIL_HOST_USER = 'AKIAIZBKGCDPTB72EB2Q'
EMAIL_HOST_PASSWORD = 'Asv6us7H649/+CzCPwKXUXoWeeemdHlnauCnEWHGEj4d'
EMAIL_PORT = 587
EMAIL_USE_TLS = True
AWS_SES_REGION_NAME = 'us-west-2'


GOOGLE_API_KEY = 'AIzaSyDOPUPYRaIEXWkLTSEzsK3pIfEMzLLQWxo'

# Yelp
YELP_CONSUMER_KEY = 'gKCBhHxe-q4uV1-G24l-2Q'
YELP_CONSUMER_SECRET = '7seMZb-w97xuszc0D8T1zgBpH2k'
YELP_TOKEN = 'hsCGCUIa6IT763k286g7g1ww-lxaGpvr'
YELP_TOKEN_SECRET = 'muYTEFbyzSX33Gugedq1Gi5qpuQ'

# Stripe keys
STRIPE_LIVE_KEY = 'sk_live_oOZr8M5BlymjatbOTT2DQHJe'

# Bitly credentials
BITLY_USERNAME = 'peerbie'
BITLY_KEY = 'R_567bbbc9cd1a47f8b6f1b470998c942c'


# twilio credentials for sending sms
TWILIO_NO = "+14159410512"
TWILIO_ACCOUNT_SID = "AC263a8a636bdf0c31a3fd82587a8ff07b"
TWILIO_AUTH_TOKEN = "2c6350cec9634af30a056d5db3368886"

# FOURSQUARE keys

FOUR_SQ_CLIENT_ID = 'YQQ4GSTIHB0IO3M42U4VOMTJLHNKFUR1WZWWMK53RTY1NXIQ'
FOUR_SQ_CLIENT_SECRET = 'KMPPG5M5FWKEJYNHGR1W2VFCMWWNQZEFS0K2YDROPLOFGU5E'

# ZOOM KEYS
ZOOM_API_KEY = 'fzV5pylNROm-oIa9PEa7jg'
ZOOM_SECRET_KEY = 'mp19WVgJSNKFLFoyVaocO5GqYnXEQ8ZH0jrX'

ZOOM_CLIENT_ID = "qo3tdCn3QOy15qk3gExBOQ"
ZOOM_CLIENT_SECRET_KEY = "9lBqln1YJRE7uEYzIWzaLBikwq2R5zsr"

# ZOOM_VARIFICATION = 'Sc71v7BrSpKkFDaTFwWWNQ'
ZOOM_VARIFICATION = 'jPwB46tWT3ClwQiG_Dknbg'

BRANCH_IO = {
    'university': 'key_live_mpOUMcC2dXVfFWW2OCK7johcqxg4CTQI',
    'enterprise': 'key_live_nnRTMhyc6m4tzB10XZTNUkkhsulN3ZZt',
    '8e41ca150430462fa44a0092272cef32': 'key_live_biINPfDWeZC5YMs07xPAdbeiztnXjBYC',
    'd4a83e5557114c38b03a282e363e36b8': 'key_live_agQKTvfUyi0PeaH0wuenBnhbwyjXXPQz',
    '43c71bff-19bb-42fa-bbdc-eb2bdb46d7cb': 'key_live_eeZgEZ0seDxB9TZQtrS16abdvAmUOjgz',
    '9405571b-8df0-4ea6-80cf-5a4ff294874b': 'key_live_cd9OGvOr70Y6YJXTDyFSFhbgEujQjPIH'
}


PAYMENTS_SCRIPTS_SECRET = '41e027c946a0437b8eb0978976800289'


GOOGLE_OAUTH_REDIRECT_URI = "https://my.peerbie.com/oauth"
GOOGLE_OAUTH_CLIENT_ID = "799824477656-jqj5s16vqlcv91nd0c3sh3orohhbfpee.apps.googleusercontent.com"
GOOGLE_OAUTH_CLIENT_SECRET = "HugwRn-UuOttpsLw3zBonGsL"
GOOGLE_OAUTH_SCOPE = ['https://www.googleapis.com/auth/admin.directory.user']
GOOGLE_WEBHOOK_URL = "https://api.peerbie.com/alpha/gd-notifications/"


SOCIAL_AUTH_GOOGLE_OAUTH2_KEY = GOOGLE_OAUTH_CLIENT_ID
SOCIAL_AUTH_GOOGLE_OAUTH2_SECRET = GOOGLE_OAUTH_CLIENT_SECRET

# GOOGLE_OAUTH_AUTHORIZE_URL = ""

AZURE_OAUTH_REDIRECT_URI = "https://my.peerbie.com/oauth"
# AZURE_CLIENT_ID = "0a0e83e5-af1f-4997-80f0-d3ee0739214f"
# AZURE_OBJECT_ID = "b273132d-8cfd-4c59-b3a3-b05114f1e83e"
# AZURE_SCOPE = ["https://graph.microsoft.com/Directory.Read.All"]
# AZURE_TENANT_ID = "e85c6c72-0f18-4845-9085-93907e35a230"
# AZURE_CLIENT_SECRET = "aaJ7Q~y.uiyMtDq6iRoM4oYkFgeiDhhN9nh7O"


AZURE_CLIENT_ID = "69ea8cde-afc9-44a6-8e2f-98822b061c37"
AZURE_OBJECT_ID = "59f8740e-0907-46d7-920a-728440b30627"
AZURE_SCOPE = ["https://graph.microsoft.com/Directory.Read.All"]
AZURE_TENANT_ID = "e85c6c72-0f18-4845-9085-93907e35a230"
AZURE_CLIENT_SECRET = "SZX7Q~rrrcBvn5rr0WfRkqgPQrZAN1ZokDcfM"

ACS_URL = "https://api.peerbie.com/complete/saml/"
IDENTITY_URL = "https://my.peerbie.com/network"


SOCIAL_AUTH_APPLE_ID_CLIENT = 'com.andone.peerbie.mywork'             # Your client_id com.application.your, aka "Service ID"
SOCIAL_AUTH_APPLE_ID_TEAM = '83R7B6MEHQ'               # Your Team ID, ie K2232113
SOCIAL_AUTH_APPLE_ID_KEY = '7WWR2CRMLT'                # Your Key ID, ie Y2P99J3N81K
SOCIAL_AUTH_APPLE_ID_SECRET = """
-----BEGIN PRIVATE KEY-----
MIGTAgEAMBMGByqGSM49AgEGCCqGSM49AwEHBHkwdwIBAQQgrkrT9RZV8rX/jaq+
/Wi56mZW8DSmXImXDcphMEPUVdigCgYIKoZIzj0DAQehRANCAAQx27YpYoXtk2dO
CYkk9GZNepwT5tRB9yJLY3xs8m1Y+whwKWE7aeSHf4twdSrhLlToCL1CiF+YC5zQ
sCmyv7Gk
-----END PRIVATE KEY-----"""

BC_SOCIAL_AUTH_APPLE_ID_CLIENT = 'com.andone.peerbie.buyukcekmece'             # Your client_id com.application.your, aka "Service ID"
BC_SOCIAL_AUTH_APPLE_ID_TEAM = '83R7B6MEHQ'               # Your Team ID, ie K2232113
BC_SOCIAL_AUTH_APPLE_ID_KEY = '6SXBG42DFU'                # Your Key ID, ie Y2P99J3N81K
BC_SOCIAL_AUTH_APPLE_ID_SECRET = """
-----BEGIN PRIVATE KEY-----
MIGTAgEAMBMGByqGSM49AgEGCCqGSM49AwEHBHkwdwIBAQQgp937b5+AUJ0qBlL+
OorBXyc0VWD8wBQnIkpjJdyLhFKgCgYIKoZIzj0DAQehRANCAAQ2dHeHNS54ZN79
mVBQMULXwGn+PSQKJZ/yvp0+Jg2611cA29HnKecOa8WaJCXzrTit3tmQPZV4dyT3
7ZDjrsbY
-----END PRIVATE KEY-----"""

SOCIAL_AUTH_APPLE_ID_SCOPE = ['email', 'name']
SOCIAL_AUTH_APPLE_ID_EMAIL_AS_USERNAME = True   # If you want to use email as username