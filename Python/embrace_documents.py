"""Embedded PDF/image attachments shared by the dashboard and PDF preview."""
import io
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from PIL import Image, ImageTk
import pypdfium2 as pdfium
from embrace_theme import BG, INK, MUTED, FONT, TEXT_SIZE


def read_attachment(path):
    path=Path(path)
    data=path.read_bytes()
    if not data:raise ValueError(f'{path.name} is empty.')
    if path.suffix.lower() in ('.doc','.docx'):
        from embrace_word import word_pdf
        pdf=word_pdf(path)
        with pdfium.PdfDocument(pdf) as document:
            if not len(document):raise ValueError('Word document contains no pages.')
        return {'name':path.name,'kind':'pdf','data':pdf,'original_data':data}
    if data.lstrip().startswith(b'%PDF-'):
        with pdfium.PdfDocument(data) as document:
            if not len(document):raise ValueError('PDF contains no pages.')
        return {'name':path.name,'kind':'pdf','data':data}
    with Image.open(io.BytesIO(data)) as image:
        image.load()
        output=io.BytesIO();image.convert('RGB').save(output,format='PNG')
    return {'name':path.name,'kind':'image','data':output.getvalue()}


def attachment_thumbnail(attachment):
    if attachment['kind']=='pdf':
        with pdfium.PdfDocument(attachment['data']) as doc:
            page=doc[0];bitmap=page.render(scale=min(1,600/page.get_height()))
            try:image=bitmap.to_pil().copy()
            finally:bitmap.close();page.close()
    else:
        with Image.open(io.BytesIO(attachment['data'])) as source:image=source.copy()
    image.thumbnail((600,420))
    return image


def merge_report_attachments(path, attachments, course, fx):
    """Prepend originals to the report; PDF form pages are not rasterized."""
    if not attachments:return
    from reportlab.pdfgen import canvas
    from reportlab.lib.utils import ImageReader
    result=pdfium.PdfDocument.new()
    try:
        for attachment in attachments:
            data=attachment['data']
            if attachment['kind']=='image':
                stream=io.BytesIO();page=canvas.Canvas(stream,pagesize=(792,612))
                page.setFont('Helvetica-Bold',12);page.drawString(36,581,f'Fx {fx+1} · {attachment["name"]}')
                page.setFont('Helvetica',9);page.drawString(36,564,f'Patient: {course.patient or "—"} | ID: {course.patient_id or "—"}')
                image=ImageReader(io.BytesIO(data));w,h=image.getSize();scale=min(720/w,500/h)
                page.drawImage(image,(792-w*scale)/2,36+(500-h*scale)/2,width=w*scale,height=h*scale)
                page.save();data=stream.getvalue()
            with pdfium.PdfDocument(data) as source:result.import_pages(source)
        with pdfium.PdfDocument(Path(path).read_bytes()) as report:result.import_pages(report)
        result.save(str(path))
    finally:result.close()


def manage_attachments(app):
    fx=app.require_fraction()
    if fx is None or not app.commit_inputs():return
    course=app.course
    # Migrate legacy screenshots in memory; no original files are changed.
    course.attachments[fx]=course.all_attachments(fx);course.screenshots[fx]=None
    attachments=course.attachments[fx]
    dialog=tk.Toplevel(app,bg=BG);dialog.title(f'Fx {fx+1}: Manage Attachments');dialog.transient(app)
    dialog.geometry('820x620');dialog.minsize(600,400)
    tk.Label(dialog,text=f'Manage Attachments · Fx {fx+1}',bg=BG,fg=INK,font=(FONT,12,'bold'),anchor='w').pack(fill='x',padx=16,pady=(14,3))
    tk.Label(dialog,text=f'Patient: {course.patient or "—"}  |  ID: {course.patient_id or "—"}',bg=BG,fg=MUTED,anchor='w').pack(fill='x',padx=16,pady=(0,10))
    footer=tk.Frame(dialog,bg=BG);footer.pack(side='bottom',fill='x',padx=16,pady=12)
    body=tk.Frame(dialog,bg=BG);body.pack(fill='both',expand=True,padx=16)
    listing=tk.Listbox(body,width=28,exportselection=False,font=(FONT,TEXT_SIZE))
    listing.pack(side='left',fill='y')
    preview=tk.Label(body,bg=BG,fg=MUTED,text='Add PDFs, images, or Word documents.');preview.pack(side='left',fill='both',expand=True,padx=12)
    def show(event=None):
        selected=listing.curselection()
        if not selected:preview.configure(image='',text='Add PDFs, images, or Word documents.');preview.image=None;return
        try:
            photo=ImageTk.PhotoImage(attachment_thumbnail(attachments[selected[0]]),master=dialog)
            preview.configure(image=photo,text='');preview.image=photo
        except Exception as error:preview.configure(image='',text=f'Preview unavailable: {error}')
    def populate(index=0):
        app.course.attachments[fx]=list(attachments)
        app.course.screenshots[fx]=None
        listing.delete(0,'end')
        for attachment in attachments:listing.insert('end',attachment['name'])
        if attachments:listing.selection_set(min(index,len(attachments)-1))
        show();app.refresh();app.invalidate_preview()
    def add():
        paths=filedialog.askopenfilenames(parent=dialog,title='Add attachments',filetypes=[('PDF, Word, and images','*.pdf *.doc *.docx *.png *.jpg *.jpeg *.bmp *.tif *.tiff'),('All files','*')])
        if not paths:return
        from concurrent.futures import ThreadPoolExecutor
        worker=ThreadPoolExecutor(max_workers=1)
        add_button.configure(state='disabled');preview.configure(image='',text='Preparing attachments…')
        pending=worker.submit(lambda:[read_attachment(path) for path in paths])
        def complete():
            if not dialog.winfo_exists():worker.shutdown(wait=False);return
            if not pending.done():dialog.after(100,complete);return
            worker.shutdown(wait=False);add_button.configure(state='normal')
            try:
                loaded=pending.result();first=len(attachments);attachments.extend(loaded);populate(first)
            except Exception as error:messagebox.showerror('Attachment',str(error),parent=dialog);show()
        dialog.after(100,complete)
    def remove():
        selected=listing.curselection()
        if selected:attachments.pop(selected[0]);populate(selected[0])
    def move(delta):
        selected=listing.curselection()
        if not selected:return
        i=selected[0];j=i+delta
        if 0<=j<len(attachments):attachments[i],attachments[j]=attachments[j],attachments[i];populate(j)
    listing.bind('<<ListboxSelect>>',show)
    add_button=ttk.Button(footer,text='Add files…',command=add)
    add_button.pack(side='left')
    ttk.Button(footer,text='Remove',command=remove).pack(side='left',padx=6)
    ttk.Button(footer,text='↑',width=3,command=lambda:move(-1)).pack(side='left')
    ttk.Button(footer,text='↓',width=3,command=lambda:move(1)).pack(side='left',padx=4)
    ttk.Button(footer,text='Done',style='Primary.TButton',command=dialog.destroy).pack(side='right')
    populate();dialog.grab_set()
