# # import djcelery
# # djcelery.setup_loader()

# import django
# django.setup()
GOOGLE_OAUTH_REDIRECT_URI = "http://localhost:4200/oauth"
AZURE_OAUTH_REDIRECT_URI = "http://localhost:4200/oauth"

GOOGLE_WEBHOOK_URL = "http://staging.peerbie.com/alpha/gd-notifications/"

STRIPE_PUBLISHABLE_KEY = 'pk_test_RCVWkTcOu4rB5cYwa9m0EFTV00x7qlD735'  # test mode peer
STRIPE_SECRET_KEY = 'sk_test_tOBHIv9X9rXXFgY2R20UIzeD00myRvDFdG'


ZOOM_CLIENT_ID = "ggqZuz7jR2itz9G52aNyOA"
ZOOM_CLIENT_SECRET_KEY = "3YbvKRv7Yh7P3rcfPzNLrotZ5Nr7NXd1"

ACS_URL = "http://127.0.0.1:8000/complete/saml/"
IDENTITY_URL = "http://localhost:4200/network"