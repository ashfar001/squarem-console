from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('accounts', '0004_worker_admin_access_enabled_and_more')]
    operations = [migrations.AddField(model_name='worker', name='archived_at', field=models.DateTimeField(blank=True, null=True))]
