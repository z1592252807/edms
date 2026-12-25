from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("system", "0003_mailconfiguration_and_more")]
    operations = [migrations.AlterField(model_name="directoryconfiguration", name="start_tls", field=models.BooleanField(default=False))]
