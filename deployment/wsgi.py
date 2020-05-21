import os
import os.path
import sys
import site

USER_ROOT = '/home/peerbie/'
PROJECT_ROOT = os.path.join(USER_ROOT, 'peerbie_upgrade/peerbie')
VIRTUAL_ENV_DIR = os.path.join(USER_ROOT, '.venv/lib/python3.8/site-packages')

site.addsitedir(VIRTUAL_ENV_DIR)

# include the project in the path before calling the handler
for path in [USER_ROOT, PROJECT_ROOT]:
    if path not in sys.path:
        sys.path.append(path)

os.environ['DJANGO_SETTINGS_MODULE'] = 'peerbie.settings'
# needs to remain after the inclusion using site
from django.core.wsgi import get_wsgi_application
application = get_wsgi_application()
