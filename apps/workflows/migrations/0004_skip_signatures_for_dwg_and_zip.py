from django.db import migrations


def skip_unsupported_signatures(apps, schema_editor):
    approval = apps.get_model('workflows', 'Approval')
    approval.objects.using(schema_editor.connection.alias).filter(
        version__content_type__in=('application/octet-stream', 'application/zip'),
    ).update(signatures_required=False)


class Migration(migrations.Migration):
    dependencies = [('workflows', '0003_approval_signatures_required_approvaltask_role')]

    operations = [
        migrations.RunPython(skip_unsupported_signatures, migrations.RunPython.noop),
    ]
