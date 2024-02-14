import os

# from django_replicated.settings import *

# MEDIA_ROOT = '/home/anoop/WORKSPACE/peerbie_upgrade/uploads/'
# MEDIA_URL = 'http://localhost:8000/'
MEDIA_URL = 'https://media.peerbie.com/'
STATIC_URL = 'http://localhost:8000/static/'
WEB_HOST_NAME = 'http://andoneapp.com/'
ADMIN_MEDIA_PREFIX = 'http://localhost:8000/admin/'


MEDIA_ROOT = os.path.join(BASE_DIR, 'uploads')

STATIC_ROOT = os.path.join(BASE_DIR, 'static')

# Thumbnails
THUMBNAIL_MEDIA_ROOT = ''
# Uploads
UPLOADS_URL = MEDIA_URL + 'uploads/'
# THUMBNAIL_MEDIA_URL = UPLOADS_URL + 'thumbnails/'
THUMBNAIL_SIZES = [112, 120]
# THUMBNAIL_BASEDIR = 'thumbnails'





DATABASES = {
    'default': {
        'ENGINE': 'django.contrib.gis.db.backends.postgis',
        'NAME': os.getenv('DB_NAME', 'peerbiedb'),
        'USER': os.getenv('DB_USER', 'peerbie'),                      # Not used with sqlite3.
        'PASSWORD': os.getenv('DB_PASSWORD', 'qwerty'),                  # Not used with sqlite3.
        'HOST': os.getenv('DB_HOST', 'localhost'),
        'PORT': os.getenv('DB_PORT', '5432'),
    },
    'reportdb': {
        'ENGINE': 'django.contrib.gis.db.backends.postgis',
        'NAME': os.getenv('DB_NAME', 'peerbiedb'),
        'USER': os.getenv('DB_USER', 'peerbie'),                      # Not used with sqlite3.
        'PASSWORD': os.getenv('DB_PASSWORD', 'qwerty'),                  # Not used with sqlite3.
        'HOST': os.getenv('DB_HOST', 'localhost'),
        'PORT': os.getenv('DB_PORT', '5432'),
    },
}

# REPLICATED_DATABASE_SLAVES = ['reportdb']
# DATABASE_ROUTERS = ['utils.router.ReplicationRouter']
# REPLICATED_DATABASE_DOWNTIME = 20



ADMINS = (
    ('Anoop PS', 'anoopforwork@gmail.com'),
)

MANAGERS = ADMINS
#
INTERNAL_IPS = ['127.0.0.1']

DEBUG = True
TEMPLATE_DEBUG = DEBUG

INSTALLED_APPS += ['django_extensions']

# MIDDLEWARE += ('django_replicated.middleware.ReplicationMiddleware',)
ENABLED_DEBUG = True
    
if ENABLED_DEBUG:
    INSTALLED_APPS += ['debug_toolbar']

    MIDDLEWARE += ['debug_toolbar.middleware.DebugToolbarMiddleware']
    # MIDDLEWARE += ('utils.middleware.debug.LoggingDebugger', )
    DEBUG_TOOLBAR_CONFIG = {
        # Toolbar options
        'RESULTS_CACHE_SIZE': 100,
        'SHOW_COLLAPSED': True,
        # Panel options
        'SQL_WARNING_THRESHOLD': 100,   # milliseconds
    }

    DEBUG_TOOLBAR_PANELS = [
    'debug_toolbar.panels.history.HistoryPanel',
    'debug_toolbar.panels.versions.VersionsPanel',
    'debug_toolbar.panels.timer.TimerPanel',
    'debug_toolbar.panels.settings.SettingsPanel',
    'debug_toolbar.panels.headers.HeadersPanel',
    'debug_toolbar.panels.request.RequestPanel',
    'debug_toolbar.panels.sql.SQLPanel',
    'debug_toolbar.panels.staticfiles.StaticFilesPanel',
    'debug_toolbar.panels.templates.TemplatesPanel',
    'debug_toolbar.panels.cache.CachePanel',
    'debug_toolbar.panels.signals.SignalsPanel',
    'debug_toolbar.panels.logging.LoggingPanel',
    'debug_toolbar.panels.redirects.RedirectsPanel',
    'debug_toolbar.panels.profiling.ProfilingPanel',
    ]

#     pass


LOGGING['loggers']['search']['handlers'] = ['logfile']
LOGGING['loggers']['thirdparties']['level'] = 'INFO'
LOGGING['loggers']['caching']['level'] = 'DEBUG'

LOGGING['loggers']['reports'] = { 
   'handlers': ['console'],
   'level': 'INFO',
}

# LOGGING['loggers'].update({'django.db.backends':{ 
#    'handlers': ['console'],
#    'level': 'DEBUG',
# }})




IMPORT_EMAIL_RECIPIENTS = ['anoopforwork@gmail.com']

ACCESS_LOG_EMAIL_RECIPIENTS = ['anoopforwork@gmail.com']
ACCESS_LOG_FILE = '/home/anoop/WORKSPACE/logs/api.log'

DEFAULT_REQUEST_TIME = 2


USE_TZ = False  # in local settings after timezone setting

DEBUG_TOOLBAR_PATCH_SETTINGS = False

TWILIO_NO = "+1234567890"
TWILIO_ACCOUNT_SID = "NULL"
TWILIO_AUTH_TOKEN = "NULL"

POINT_CONVERSION_RATE = 100

TRANSLATABLE_MODEL_MODULES = []


CSRF_COOKIE_SECURE = False

CACHES = {  
    'default': {
        'BACKEND': os.getenv('CACHE_BACKEND', 'django.core.cache.backends.memcached.MemcachedCache'),
        'LOCATION': [os.getenv('CACHE_LOC', '127.0.0.1:11211')],
    }
}



REPLICATED_VIEWS_OVERRIDES = {
    'circles-search': 'master',
}

# Session cookie
CSRF_COOKIE_DOMAIN = '127.0.0.1'
SESSION_COOKIE_DOMAIN = CSRF_COOKIE_DOMAIN


FAB_CONF = {
    "servers": {
        'production': ['172.105.92.59:30199', '172.104.251.46:30199', '172.104.143.192:30199',
        '172.104.225.160:30199', '172.104.229.187:30199'],
        'staging': ['172.105.89.246'],
    },
    "prod_passwords": {'172.105.92.59': '6PE2t$4@*g^tX%$77aggC+Neyyappam1',
                       '172.104.251.46': '6PE2t$4@*g^tX%$77aggC+Neyyappam1',
                       '172.104.143.192': '6PE2t$4@*g^tX%$77aggC+Neyyappam1',
                       '172.104.225.160': '6PE2t$4@*g^tX%$77aggC+Neyyappam1',
                       '172.104.229.187': '6PE2t$4@*g^tX%$77aggC+Neyyappam1'},
    "staging_passwords": {'172.105.89.246': '6(UG]M5Z2fq_w)g/PeerBie!01'},
    "prod_password": 'peerbie',
    "staging_password": 'peerbie'
}

WEBUSERNAME = "910000000000"


DATA_SELECTION_PERIOD = 24
DAILY_DIAGET_EMAIL_TIME = 16


JWT_EXPIRATION_DELTA = timedelta(seconds=2592000)

DEFAULT_FROM_EMAIL = 'noreply@peerbie.com'

ZOOM_CALLBACK_URL = 'http://localhost:4200/zoom-auth'


CELERY_BROKER_URL = os.getenv('CELERY_BROCKER_URL', 'amqp://guest:guest@localhost:5672/')

CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'


MONGO_MESSAGE_URI = "mongodb://localhost/PeerbieChatDB"


ZOOM_CALLBACK_URL = 'http://localhost:4200/zoom-auth'

# SESSION_COOKIE_SECURE = False

INTERNAL_IPS = ['127.0.0.1']


ALLOWED_HOSTS = ['127.0.0.1', 'localhost', '192.168.1.101', "e261-150-129-102-101.ngrok.io"]

USE_X_FORWARDED_HOST = True
USE_X_FORWARDED_PORT = True

SOCIAL_AUTH_LOGIN_REDIRECT_URL = 'http://localhost:4200'

GOOGLE_WEBHOOK_URL = "http://127.0.0.1:8000/alpha/gd-notifications/"

BASE_URL = "http://127.0.0.1:8000"
WEB_URL = "http://localhost:4200"

SOCIAL_AUTH_SAML_SP_ENTITY_ID = "http://localhost:4200/network"


SECURE_SSL_REDIRECT = False
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False

SLAVE_DB_NAME = "reportdb"


STRIPE_PUBLISHABLE_KEY = 'pk_test_RCVWkTcOu4rB5cYwa9m0EFTV00x7qlD735'  # test mode peer
STRIPE_SECRET_KEY = 'sk_test_tOBHIv9X9rXXFgY2R20UIzeD00myRvDFdG'



REPLICATED_VIEWS_OVERRIDES = {
    'networks-search': 'master',
    #'circle-messages-root': 'master',
    #'user-messages-root': 'master',
    #'user-posts': 'master',
    #'network-posts': 'master',
    'django.contrib.admin.options.delete_view': 'master',
    '/admin/*': 'master',
    'payment_validate': 'master',
    'subscriptions': 'master',
    'user_transactions': 'master',
    #'user-networks-root': 'master',
    'role-details': 'master',
    #'networks-detail': 'master',
    '/staff/*': 'master',
    'stripe_customer': 'master',
    'email-verification': 'master',
    '/complete/google-oauth2/': 'master',
}


