from django.db import migrations, models
import django.db.models.deletion

def assign_legacy(apps, schema_editor):
    Document=apps.get_model('documents','Document')
    Project=apps.get_model('documents','Project')
    db=schema_editor.connection.alias
    if Document.objects.using(db).filter(project__isnull=True).exists():
        project=Project.objects.using(db).create(code='LEGACY-UNASSIGNED',name='历史文档待归档',description='升级前的文档暂归此项目，请管理员核对实际项目归属。')
        Document.objects.using(db).filter(project__isnull=True).update(project=project)

class Migration(migrations.Migration):
    dependencies=[('documents','0001_initial')]
    operations=[
        migrations.CreateModel(name='Project',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('code',models.CharField(max_length=80,unique=True)),('name',models.CharField(max_length=200)),('description',models.TextField(blank=True))],options={'ordering':['code','id']}),
        migrations.AddField(model_name='document',name='project',field=models.ForeignKey(null=True,on_delete=django.db.models.deletion.PROTECT,related_name='documents',to='documents.project')),
        migrations.RunPython(assign_legacy,migrations.RunPython.noop),
        migrations.AlterField(model_name='document',name='project',field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,related_name='documents',to='documents.project')),
    ]
