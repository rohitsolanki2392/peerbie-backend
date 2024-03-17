from django.db import migrations, models
import django.contrib.postgres.fields.array
from folders.models import Folder

def transfer_visible_users_to_array(apps, schema_editor):
    # Retrieve the Folder model using the apps.get_model() method
    # Folder = apps.get_model('folders', 'Folder')

    # Iterate through all Folder instances
    for folder in Folder.objects.all():
        print ("============", folder)
        visible_user_ids = list(folder.visible_users.values_list('id', flat=True))
        folder.visible_users_array = visible_user_ids
        folder.save()


class Migration(migrations.Migration):
    dependencies = [
        ('folders', '0013_auto_20220405_0451'),  # Update with the correct dependency
    ]

    operations = [
        migrations.AddField(
            model_name='folder',
            name='visible_users_array',
            field=django.contrib.postgres.fields.ArrayField(base_field=models.IntegerField(), blank=True, null=True,
                                                            size=None),
        ),
        migrations.RunPython(transfer_visible_users_to_array),
        migrations.RemoveField(
            model_name='folder',
            name='visible_users',
        ),
        migrations.RenameField(
            model_name='folder',
            old_name='visible_users_array',
            new_name='visible_users',
        ),
    ]