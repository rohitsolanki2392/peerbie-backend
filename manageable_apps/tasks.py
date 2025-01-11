import peerbie.celery as peerbie_celery
from manageable_apps.models import CustomApp


@peerbie_celery.app.task
def update_table_items(app_uid):
    app = CustomApp.objects.get(uid=app_uid)
    app.update_table_items()
