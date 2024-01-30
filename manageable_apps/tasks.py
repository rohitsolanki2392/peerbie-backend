from celery.decorators import task
from manageable_apps.models import CustomApp


@task
def update_table_items(app_uid):
    app = CustomApp.objects.get(uid=app_uid)
    app.update_table_items()
