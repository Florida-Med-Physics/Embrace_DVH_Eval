"""The ordered attachment list is the source of truth for report contents."""
from pathlib import Path
import io
import os
import tempfile
import hashlib
from collections import Counter
import pypdfium2 as pdfium

DVH_ID='generated:dvh'
WORKSHEET_ID='generated:worksheet'


def worksheet_available(course):
    return any(value is not None for values in course.values[:course.count]+course.point_doses[:course.count] for value in values.values())


def report_items(course, fx):
    if not 0<=fx<course.count:return []
    available={}
    duplicates=Counter()
    for original in course.all_attachments(fx):
        item=dict(original)
        digest=hashlib.sha256(item['name'].encode('utf-8')+item['data']).hexdigest()
        duplicates[digest]+=1
        item.setdefault('id',f'attachment:{digest}:{duplicates[digest]}')
        available[item['id']]=item
    parsed=course.effective_dvh(fx)
    if parsed is not None and parsed.curves:
        available[DVH_ID]={'id':DVH_ID,'kind':'generated','name':f'DVH · Fx {fx+1}','component':'dvh'}
    if worksheet_available(course):
        available[WORKSHEET_ID]={'id':WORKSHEET_ID,'kind':'generated','name':f'{course.title}'+(' EQD2' if course.mode=='GYN' else '')+' worksheet','component':'worksheet'}
    order=list(course.report_order[fx])
    for identifier,item in available.items():
        if identifier in order:continue
        if item['kind']!='generated':
            position=next((i for i,key in enumerate(order) if key.startswith('generated:')),len(order))
            order.insert(position,identifier)
        else:order.append(identifier)
    return [available[identifier] for identifier in order if identifier in available and identifier not in course.report_hidden[fx]]


def report_item_pdf(item, course, fx):
    if item['kind']=='pdf':return item['data']
    if item['kind']=='image':
        from reportlab.pdfgen import canvas
        from reportlab.lib.utils import ImageReader
        stream=io.BytesIO();page=canvas.Canvas(stream,pagesize=(792,612))
        page.setFont('Helvetica-Bold',12);page.drawString(36,581,f'Fx {fx+1} · {item["name"]}')
        page.setFont('Helvetica',9);page.drawString(36,564,f'Patient: {course.patient or "—"} | ID: {course.patient_id or "—"}')
        image=ImageReader(io.BytesIO(item['data']));w,h=image.getSize();scale=min(720/w,500/h)
        page.drawImage(image,(792-w*scale)/2,36+(500-h*scale)/2,width=w*scale,height=h*scale)
        page.save();return stream.getvalue()
    if item['kind']!='generated':raise ValueError('Unsupported report attachment.')
    with tempfile.TemporaryDirectory(prefix='embrace-report-item-') as tmp:
        path=Path(tmp)/'item.pdf'
        if item['component']=='worksheet':
            from embrace_pdf import export_pdf
            export_pdf(course,path,fraction=fx,worksheet_only=True)
        elif item['component']=='dvh':
            from reportlab.platypus import SimpleDocTemplate,PageBreak
            from embrace_dvh_report import appendix
            story=appendix(course,fx)
            if story and isinstance(story[0],PageBreak):story=story[1:]
            if not story:raise ValueError('No DVH is available for this fraction.')
            SimpleDocTemplate(str(path),pagesize=(792,612),leftMargin=36,rightMargin=36,topMargin=24,bottomMargin=36,title=f'Fx {fx+1} DVH').build(story)
        else:raise ValueError('Unknown generated report.')
        return path.read_bytes()


def export_attachment_report(course, output, fx):
    items=report_items(course,fx)
    if not items:raise ValueError('Add attachments or load data to generate a report.')
    output=Path(output)
    fd,temp=tempfile.mkstemp(prefix='.embrace-report-',suffix='.pdf',dir=output.parent);os.close(fd)
    result=pdfium.PdfDocument.new()
    try:
        for item in items:
            with pdfium.PdfDocument(report_item_pdf(item,course,fx)) as source:result.import_pages(source)
        result.save(temp);os.replace(temp,output)
    finally:
        result.close()
        if os.path.exists(temp):os.unlink(temp)
