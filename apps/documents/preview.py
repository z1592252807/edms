"""Authenticated preview of the frozen review version, entirely inside the LAN."""
from io import BytesIO
import hashlib,subprocess,tempfile,threading
from pathlib import Path
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.http import HttpResponse
from rest_framework.exceptions import ValidationError
from pypdf import PdfReader,PdfWriter
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
from PIL import Image
from apps.storage.services import open_object,supports_page_signatures

OFFICE={'.doc','.docx','.xls','.xlsx','.ppt','.pptx'}
pdf_lock=threading.Lock()

def preview_pdf(version):
    with open_object(version.object_key) as stream: data=stream.read()
    if hashlib.sha256(data).hexdigest()!=version.sha256: raise ValidationError('文件哈希校验失败。')
    suffix=Path(version.filename).suffix.lower()
    if suffix in OFFICE:
        key=f'previews/{version.pk}/{version.sha256}.pdf'
        if default_storage.exists(key):
            with open_object(key) as stream: data=stream.read()
        else:
            with tempfile.TemporaryDirectory(prefix='edms-preview-') as folder:
                root=Path(folder);profile=root/'profile';(profile/'user').mkdir(parents=True);(profile/'user'/'registrymodifications.xcu').write_text('<oor:items xmlns:oor="http://openoffice.org/2001/registry"><item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop></item></oor:items>');source=root/('source'+suffix);source.write_bytes(data)
                try:
                    result=subprocess.run(['libreoffice','-env:UserInstallation='+ (root/'profile').as_uri(),'--headless','--convert-to','pdf','--outdir',folder,str(source)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=90,check=False)
                except (FileNotFoundError,subprocess.TimeoutExpired): raise ValidationError('Office 预览服务暂不可用，请稍后重试。')
                target=root/'source.pdf'
                if result.returncode or not target.exists(): raise ValidationError('此 Office 文件无法转换为预览，请检查文件是否加密或损坏。')
                data=target.read_bytes();default_storage.save(key,ContentFile(data))
    elif version.content_type.startswith('image/'):
        with Image.open(BytesIO(data)) as source:
            source.load();image=source.convert('RGB');w,h=image.size
            out=BytesIO();c=canvas.Canvas(out,pagesize=(w,h));c.drawImage(ImageReader(image),0,0,width=w,height=h);c.save();data=out.getvalue()
    elif version.content_type=='text/plain':
        text=data.decode('utf-8-sig',errors='replace')[:100000]
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.cidfonts import UnicodeCIDFont
        pdfmetrics.registerFont(UnicodeCIDFont('STSong-Light'))
        out=BytesIO();c=canvas.Canvas(out);y=800;c.setFont('STSong-Light',10)
        for line in text.splitlines():
            for offset in range(0,max(1,len(line)),80):
                if y<40:c.showPage();c.setFont('STSong-Light',10);y=800
                c.drawString(30,y,line[offset:offset+80]);y-=15
        c.save();data=out.getvalue()
    elif version.content_type!='application/pdf':
        raise ValidationError('该格式暂不支持在线预览，支持 PDF、Office、图片与 TXT。')
    try:
        reader=PdfReader(BytesIO(data))
        if reader.is_encrypted or not 1<=len(reader.pages)<=300: raise ValueError()
        writer=PdfWriter()
        for page in reader.pages:
            page.transfer_rotation_to_content();page.cropbox=page.mediabox;writer.add_page(page)
        out=BytesIO();writer.write(out);return out.getvalue()
    except Exception as exc: raise ValidationError('文件不能预览：不支持加密、损坏或超过 300 页的文件。') from exc

def review_pdf_key(version):
    return f'review-pdfs/{version.pk}/{version.sha256}.pdf'

def prepare_review_pdf(version):
    key=review_pdf_key(version)
    if not default_storage.exists(key):
        data=preview_pdf(version)
        saved=default_storage.save(key,ContentFile(data))
        if saved!=key and not default_storage.exists(key):
            raise ValidationError('审批 PDF 保存失败，请重试。')

def review_pdf(version):
    key=review_pdf_key(version)
    if default_storage.exists(key):
        with open_object(key) as stream:
            return stream.read()
    return preview_pdf(version)

def page_response(version,number,*,review=False):
    data=review_pdf(version) if review else preview_pdf(version)
    import pypdfium2 as pdfium
    with pdf_lock, pdfium.PdfDocument(data) as pdf:
        pdf.init_forms()
        if not 1<=number<=len(pdf): raise ValidationError('预览页码无效。')
        page=pdf[number-1]
        try:
            w,h=page.get_size();bitmap=page.render(scale=min(2,1600/max(w,h)))
            try:
                out=BytesIO();bitmap.to_pil().save(out,format='PNG')
            finally: bitmap.close()
        finally: page.close()
    response=HttpResponse(out.getvalue(),content_type='image/png');response['Cache-Control']='private, no-store';response['X-Content-Type-Options']='nosniff';return response

def preview_metadata(version,*,review=False):
    data=review_pdf(version) if review else preview_pdf(version)
    reader=PdfReader(BytesIO(data))
    return {'filename':version.filename,'version':str(version.pk),'sha256':version.sha256,'signable':supports_page_signatures(version),'pages':[{'width':float(p.mediabox.width),'height':float(p.mediabox.height)} for p in reader.pages]}
