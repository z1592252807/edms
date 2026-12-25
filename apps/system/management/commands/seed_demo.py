import os
from io import BytesIO
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand,CommandError
from reportlab.pdfgen import canvas
from apps.organizations.models import Department
from apps.catalogs.models import Catalog
from apps.tags.models import Tag
from apps.documents.models import Project,Document
from apps.documents.services import upload_version,transition
from apps.workflows.services import submit,decide

class Command(BaseCommand):
    help='Create isolated preview accounts and sample documents; only config.settings.demo is allowed.'
    def handle(self,*args,**options):
        if not getattr(settings,'EDMS_DEMO_MODE',False): raise CommandError('Demo seed is disabled outside demo settings.')
        password=os.environ.get('EDMS_DEMO_PASSWORD')
        if not password: raise CommandError('Set EDMS_DEMO_PASSWORD in the environment (not in command arguments).')
        try: validate_password(password)
        except ValidationError as exc: raise CommandError('; '.join(exc.messages))
        department,_=Department.objects.get_or_create(code='RD',defaults={'name':'研发设计中心'})
        catalog,_=Catalog.objects.get_or_create(name='设计规范',defaults={'description':'工程设计规范与标准'})
        label,_=Tag.objects.get_or_create(name='研发')
        users={}
        for username,name,staff in [('demo.admin','文控管理员',True),('demo.owner','设计工程师',False),('demo.reviewer','审核工程师',False),('demo.reader','团队成员',False)]:
            user,created=get_user_model().objects.get_or_create(username=username,defaults={'first_name':name,'department':department,'is_staff':staff,'is_superuser':staff})
            if created: user.set_password(password); user.save()
            users[username]=user
        owner=users['demo.owner']; reviewer=users['demo.reviewer']
        examples=[('RD-2026-001','研发设计文件编制规范','released'),('RD-2026-002','结构设计校核记录','in_review'),('RD-2026-003','产品设计计算书','draft')]
        for code,title,status in examples:
            if Document.objects.filter(code=code).exists(): continue
            doc=Document.objects.create(project=Project.objects.get_or_create(code='DEMO-RD',defaults={'name':'研发设计演示项目'})[0],code=code,title=title,owner=owner,department=department,catalog=catalog,visibility='department',description='演示文档，用于体验版本、审批与发布流程。')
            doc.tags.add(label)
            stream=BytesIO(); c=canvas.Canvas(stream); c.setFont('Helvetica',16); c.drawString(50,750,'EDMS engineering document'); c.setFont('Helvetica',11);c.drawString(50,710,code);c.drawString(50,685,'Demonstration file. No production data.');c.save()
            upload_version(doc,owner,SimpleUploadedFile(code+'.pdf',stream.getvalue()),'首次编制')
            if status!='draft':
                approval=submit(doc,owner,[reviewer.pk])
                if status=='released':
                    decide(approval,reviewer,'approved','核查通过')
                    from PIL import Image,ImageDraw
                    from apps.signatures.services import upload_seal
                    from apps.signatures.approval_signing import sign_approval
                    image=Image.new('RGBA',(240,70),(255,255,255,0));ImageDraw.Draw(image).text((15,20),'DEMO REVIEWER',(20,40,60,255));buffer=BytesIO();image.save(buffer,format='PNG')
                    seal=upload_seal(reviewer,'演示签名',SimpleUploadedFile('signature.png',buffer.getvalue()))
                    sign_approval(approval,reviewer,seal.pk,True)
                    transition(doc,owner,'release')
        self.stdout.write(self.style.SUCCESS('Demo accounts and documents ready. Passwords are never printed; existing passwords are unchanged.'))
