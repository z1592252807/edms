import hashlib
from io import BytesIO
from PIL import Image
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
from django.core.files.base import ContentFile
from django.db import transaction
from rest_framework.exceptions import ValidationError
from apps.documents.access import require_manager
from apps.documents.models import Document
from apps.storage.services import open_object,store,cleanup
from apps.audit.services import record
from .models import SealAsset, SealedArtifact

def upload_seal(actor, name, upload):
    if not name or len(name)>100: raise ValidationError('请输入 1–100 字的印章名称。')
    if not upload or upload.size>2*1024*1024: raise ValidationError('请选择小于 2 MB 的 PNG 印章。')
    try:
        image=Image.open(upload)
        if image.format!='PNG' or max(image.size)>2000: raise ValueError()
        image.verify(); upload.seek(0)
    except Exception: raise ValidationError('印章必须是尺寸不超过 2000 像素的有效 PNG 图片。')
    key=store(upload,f'seals/{actor.pk}','.png')
    try:
        with transaction.atomic():
            asset=SealAsset.objects.create(owner=actor,name=name,object_key=key)
            record(actor,'seal.upload',seal=str(asset.pk)); return asset
    except Exception:
        cleanup(key); raise

def render_approved_pdf(source, approval_id, seal_bytes=None, signatures=None, *, watermark=True):
    try:
        reader=PdfReader(source)
        if reader.is_encrypted or not 1<=len(reader.pages)<=300:
            raise ValidationError('PDF 无法处理：不支持加密、损坏或超过 300 页的文件。')
        writer=PdfWriter()
        for number,page in enumerate(reader.pages,1):
            page.transfer_rotation_to_content()
            page.cropbox=page.mediabox
            page_signatures=[item for item in signatures or [] if item.get('placement',{}).get('page')==number]
            if not (watermark or seal_bytes or page_signatures):
                writer.add_page(page)
                continue
            width,height=float(page.mediabox.width),float(page.mediabox.height)
            layer=BytesIO(); c=canvas.Canvas(layer,pagesize=(width,height))
            if watermark:
                c.saveState(); c.translate(width/2,height/2); c.rotate(35)
                c.setFillColorRGB(.8,.83,.86); c.setFillAlpha(.25); c.setFont('Helvetica-Bold',38)
                c.drawCentredString(0,0,'APPROVED'); c.restoreState()
                c.setFillColorRGB(.3,.35,.4); c.setFont('Helvetica',8)
                c.drawString(18,18,'EDMS approval: '+str(approval_id))
            if seal_bytes:
                c.drawImage(ImageReader(BytesIO(seal_bytes)),max(18,width-118),35,width=90,height=90,preserveAspectRatio=True,mask='auto')
            for item in page_signatures:
                pos=item['placement']
                c.drawImage(ImageReader(BytesIO(item['image'])),pos['x']*width,height*(1-pos['y']-pos['height']),width=pos['width']*width,height=pos['height']*height,preserveAspectRatio=False,mask='auto')
                if item.get('date'):
                    from .date_layout import date_font_size
                    font=date_font_size(width,height,pos,item['date']);gap=font*.25
                    c.setFillColorRGB(.15,.2,.25);c.setFont('Helvetica',font);c.drawCentredString((pos['x']+pos['width']/2)*width,max(2,height*(1-pos['y']-pos['height'])-gap-font),item['date'])
            c.save(); layer.seek(0)
            page.merge_transformed_page(PdfReader(layer).pages[0],(1,0,0,1,float(page.mediabox.left),float(page.mediabox.bottom))); writer.add_page(page)
        if not watermark:
            signatures=[item for item in signatures or [] if not item['placement']]
        for offset in range(0,len(signatures or []),3):
            sheet=BytesIO();c=canvas.Canvas(sheet);c.setFont('Helvetica-Bold',18);c.drawString(40,800,'EDMS Approval Signatures');c.setFont('Helvetica',8);c.drawString(40,775,'Approval: '+str(approval_id))
            for i,item in enumerate(signatures[offset:offset+3]):
                y=710-i*190
                c.setFont('Helvetica',10);c.drawString(40,y,item['role']+' / '+item['username']);c.setFont('Helvetica',8);c.drawString(40,y-18,item['time']);c.drawString(40,y-36,'SHA256: '+item['hash'])
                c.drawImage(ImageReader(BytesIO(item['image'])),40,y-140,width=160,height=90,preserveAspectRatio=True,mask='auto')
                if item.get('date'):
                    c.setFont('Helvetica',9);c.drawCentredString(120,y-154,item['date'])
            c.save();sheet.seek(0);writer.add_page(PdfReader(sheet).pages[0])
        result=BytesIO(); writer.write(result); return result.getvalue()
    except ValidationError: raise
    except Exception as exc:
        import logging
        logging.getLogger(__name__).exception('Failed to render signed PDF for approval %s', approval_id)
        raise ValidationError('生成签名 PDF 失败，请联系管理员查看日志。') from exc

def approved_pdf(approval, seal_bytes=None, *, watermark=True):
    from django.utils import timezone
    signatures=[]
    for task in approval.tasks.filter(signature__isnull=False).select_related('reviewer','signature__seal'):
        with open_object(task.signature.seal.object_key) as stream: image=stream.read()
        if hashlib.sha256(image).hexdigest()!=task.signature.seal_sha256: raise ValidationError('签名图片校验失败。')
        signatures.append({'role':task.role,'username':task.reviewer.username,'time':task.signature.signed_at.isoformat(),'hash':task.signature.file_sha256,'image':image,'placement':task.signature.placement,'date':(task.signature.approved_on or timezone.localdate(task.decided_at)).isoformat() if task.decision=='approved' and task.decided_at else None})
    version=approval.version
    if version.content_type=='application/pdf':
        with open_object(version.object_key) as stream:
            source=stream.read()
        if hashlib.sha256(source).hexdigest()!=version.sha256:
            raise ValidationError('原文件哈希校验失败。')
    else:
        from apps.documents.preview import review_pdf
        source=review_pdf(version)
    return render_approved_pdf(BytesIO(source),approval.pk,seal_bytes,signatures,watermark=watermark)

def create_artifact(document, actor, seal_id=None):
    key=None
    try:
        with transaction.atomic():
            doc=Document.objects.select_for_update().get(pk=document.pk)
            version=doc.versions.first()
            approval=doc.approvals.filter(state='approved',version=version).first()
            if doc.status not in ['approved','released'] or not approval or version.content_type!='application/pdf':
                raise ValidationError('仅当前已批准的 PDF 可生成批准版。')
            from .approval_signing import signatures_complete
            from apps.documents.access import can_manage
            if not can_manage(actor,doc) and not approval.tasks.filter(reviewer=actor,signature__isnull=False).exists(): require_manager(actor,doc)
            if approval.signatures_required and not signatures_complete(approval): raise ValidationError('请先完成所有参与人的电子签名。')
            seal=None; seal_bytes=None
            if seal_id:
                seal=SealAsset.objects.filter(pk=seal_id,owner=actor,active=True).first()
                if not seal: raise ValidationError('请选择自己的有效印章。')
                with open_object(seal.object_key) as stream: seal_bytes=stream.read()
            rendered=approved_pdf(approval,seal_bytes)
            key=store(ContentFile(rendered),f'approved/{doc.pk}','.pdf')
            artifact=SealedArtifact.objects.create(version=version,approval=approval,seal=seal,created_by=actor,
                object_key=key,sha256=hashlib.sha256(rendered).hexdigest())
            record(actor,'document.approved_pdf',doc,artifact=str(artifact.pk),approval=str(approval.pk),sha256=artifact.sha256)
            return artifact
    except Exception:
        if key: cleanup(key)
        raise
