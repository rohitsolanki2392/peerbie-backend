# Configuration specific to the applications in the project
import os.path

FACEBOOK_APP_ID = '255230181172417'
FACEBOOK_API_SECRET = '46df24514a18fa5328c6209e456193f5'


# ACCOUNTS_PLAN_ACTIVATIONS = {0: 0, 1: 3, 2: 15, 3: 40}

# Devices
DEVICES_APNSCERT_PATH = '/etc/ssl/apns-cert.pem'
DEVICES_APNSCERT_MERCHANT_PATH = '/etc/ssl/apns-cert-merchant.pem'
DEVICES_FCM_KEY = 'AIzaSyDq9ocwuanqUA3yEcarR9EursRAFFYoFKc'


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

ZOOM_VARIFICATION = 'Sc71v7BrSpKkFDaTFwWWNQ'

BRANCH_IO = {
    'university': 'key_live_mpOUMcC2dXVfFWW2OCK7johcqxg4CTQI',
    'enterprise': 'key_live_nnRTMhyc6m4tzB10XZTNUkkhsulN3ZZt',
    '8e41ca150430462fa44a0092272cef32': 'key_live_biINPfDWeZC5YMs07xPAdbeiztnXjBYC',
    'd4a83e5557114c38b03a282e363e36b8': 'key_live_agQKTvfUyi0PeaH0wuenBnhbwyjXXPQz',
    '43c71bff-19bb-42fa-bbdc-eb2bdb46d7cb': 'key_live_eeZgEZ0seDxB9TZQtrS16abdvAmUOjgz'
}


PAYMENTS_SCRIPTS_SECRET = '41e027c946a0437b8eb0978976800289'


GOOGLE_OAUTH_REDIRECT_URI = "https://my.peerbie.com/oauth"
GOOGLE_OAUTH_CLIENT_ID = "799824477656-jqj5s16vqlcv91nd0c3sh3orohhbfpee.apps.googleusercontent.com"
GOOGLE_OAUTH_CLIENT_SECRET = "HugwRn-UuOttpsLw3zBonGsL"
GOOGLE_OAUTH_SCOPE = ['https://www.googleapis.com/auth/admin.directory.user']

# GOOGLE_OAUTH_AUTHORIZE_URL = ""
