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


def manage_attachments(app):
    fx=app.require_fraction()
    if fx is None or not app.commit_inputs():return
    from embrace_report_items import report_items,report_item_pdf
    course=app.course
    course.attachments[fx]=[item for item in report_items(course,fx) if item['kind']!='generated'];course.screenshots[fx]=None
    items=[]
    dialog=tk.Toplevel(app,bg=BG);dialog.title(f'Fx {fx+1}: Manage Attachments');dialog.withdraw()
    dialog.geometry('900x660');dialog.minsize(640,440)
    tk.Label(dialog,text=f'Manage Attachments · Fx {fx+1}',bg=BG,fg=INK,font=(FONT,12,'bold'),anchor='w').pack(fill='x',padx=16,pady=(14,3))
    tk.Label(dialog,text='The PDF preview and report follow this list in order.',bg=BG,fg=MUTED,anchor='w').pack(fill='x',padx=16,pady=(0,4))
    tk.Label(dialog,text=f'Patient: {course.patient or "—"}  |  ID: {course.patient_id or "—"}',bg=BG,fg=MUTED,anchor='w').pack(fill='x',padx=16,pady=(0,10))
    footer=tk.Frame(dialog,bg=BG);footer.pack(side='bottom',fill='x',padx=16,pady=12)
    body=tk.Frame(dialog,bg=BG);body.pack(fill='both',expand=True,padx=16)
    listing=tk.Listbox(body,width=30,exportselection=False,font=(FONT,TEXT_SIZE))
    listing.pack(side='left',fill='y')
    preview=tk.Label(body,bg=BG,fg=MUTED,text='Add PDFs, images, or Word documents.');preview.pack(side='left',fill='both',expand=True,padx=12)
    def show(event=None):
        selected=listing.curselection()
        if not selected:preview.configure(image='',text='Add PDFs, images, or Word documents.');preview.image=None;return
        try:
            item=items[selected[0]]
            if item['kind']=='generated':item={'kind':'pdf','data':report_item_pdf(item,app.course,fx)}
            photo=ImageTk.PhotoImage(attachment_thumbnail(item),master=dialog)
            preview.configure(image=photo,text='');preview.image=photo
        except Exception as error:preview.configure(image='',text=f'Preview unavailable: {error}')
    def populate(index=0):
        nonlocal items
        items=report_items(app.course,fx)
        listing.delete(0,'end')
        for item in items:listing.insert('end',item['name'])
        if items:listing.selection_set(min(index,len(items)-1))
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
                loaded=pending.result();first=len(items);app.course.attachments[fx].extend(loaded);populate(first)
            except Exception as error:messagebox.showerror('Attachment',str(error),parent=dialog);show()
        dialog.after(100,complete)
    def remove():
        selected=listing.curselection()
        if not selected:return
        item=items[selected[0]]
        if item['kind']=='generated':app.course.report_hidden[fx].append(item['id'])
        else:app.course.attachments[fx]=[a for a in report_items(app.course,fx) if a['kind']!='generated' and a['id']!=item['id']]
        populate(selected[0])
    def move(delta):
        selected=listing.curselection()
        if not selected:return
        i=selected[0];j=i+delta
        if 0<=j<len(items):
            items[i],items[j]=items[j],items[i]
            order=[item['id'] for item in items]
            app.course.report_order[fx]=order+[identifier for identifier in app.course.report_order[fx] if identifier not in order]
            populate(j)
    def restore():
        app.course.report_hidden[fx]=[];populate()
    listing.bind('<<ListboxSelect>>',show)
    add_button=ttk.Button(footer,text='Add files…',command=add);add_button.pack(side='left')
    ttk.Button(footer,text='Remove',command=remove).pack(side='left',padx=6)
    ttk.Button(footer,text='↑',width=3,command=lambda:move(-1)).pack(side='left')
    ttk.Button(footer,text='↓',width=3,command=lambda:move(1)).pack(side='left',padx=4)
    ttk.Button(footer,text='Restore generated reports',command=restore).pack(side='left',padx=4)
    ttk.Button(footer,text='Done',style='Primary.TButton',command=dialog.destroy).pack(side='right')
    populate()
    from embrace_dialogs import show_dialog
    show_dialog(dialog,app,width=900,height=660)
