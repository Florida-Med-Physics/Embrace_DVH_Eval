"""Side-by-side plan iteration comparison against the existing course constraints."""
from copy import deepcopy
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from embrace_core import PlanComparison, STRUCTURES, fmt, status, positive_dose

from embrace_import import import_with_volumes
from embrace_brand import brand_label
from embrace_theme import BG, SURFACE, ALT, HEADER, INK, MUTED, BLUE, INPUT_INK, COLORS, FONT, TITLE_FONT


FRAME = '#202326'


class ComparisonTab(tk.Frame):
    def __init__(self,parent,app):
        super().__init__(parent,bg=FRAME)
        self.app=app
        self.model=PlanComparison()
        self.results={}
        self.volumes={}
        self.physical={}
        self.headings=[]
        self.cylinder=app.course.mode=='Cylinder'
        top=tk.Frame(self,bg=FRAME)
        top.pack(fill='x',padx=12,pady=(12,10))
        brand_label(top).pack(side='right',padx=(12,0))
        self.patient=tk.Label(top,bg=FRAME,fg='white',font=(FONT,10))
        self.patient.pack(side='right')
        tk.Label(top,text='Plan Comparison',bg=FRAME,fg='white',font=(TITLE_FONT,14,'bold'),anchor='w').pack(side='left')
        control=tk.Frame(self,bg=BG,padx=8,pady=6)
        control.pack(fill='x',padx=12,pady=3)
        tk.Label(control,text='Repeat each plan for',bg=BG,fg=INK,font=(FONT,10)).pack(side='left')
        self.count=tk.StringVar(value=app.count.get())
        count=ttk.Combobox(control,textvariable=self.count,style='Editable.TCombobox',values=['3 Fx','4 Fx','5 Fx'],state='readonly',width=5)
        count.pack(side='left',padx=6)
        count.bind('<<ComboboxSelected>>',self.commit_prescription)
        tk.Label(control,text='Prescription',bg=BG,fg=INK,font=(FONT,10)).pack(side='left',padx=(12,0))
        self.prescription_gy=7.0
        self.prescription_var=tk.StringVar(value='7.0')
        self.prescription_displayed='7.0'
        rx=tk.Entry(control,textvariable=self.prescription_var,bg=BLUE,fg=INPUT_INK,
                    width=5,justify='center',relief='flat',borderwidth=0,highlightthickness=1,
                    highlightbackground=BLUE,highlightcolor='#327ca5',font=(FONT,10))
        rx.pack(side='left',padx=(8,3))
        rx.bind('<Return>',self.commit_prescription)
        rx.bind('<FocusOut>',self.commit_prescription)
        tk.Label(control,text='Gy / Fx',bg=BG,fg=INK,font=(FONT,10)).pack(side='left')
        self.summary=tk.Label(control,bg=BG,fg=INK,font=(FONT,10))
        self.summary.pack(side='left',padx=10)
        ttk.Button(control,text='Clear comparison',command=self.clear_all).pack(side='right')
        self.instructions=tk.Label(self,text='One TXT per plan. Each dose distribution is repeated for the selected fraction count, then prior RT is added.',bg=FRAME,fg='white',font=(FONT,10),anchor='w')
        if app.course.mode=='Cylinder': self.instructions.configure(text='One TXT per plan. Each dose distribution is repeated for the selected fraction count; BT only.')
        self.instructions.pack(fill='x',padx=12,pady=3)
        cards=tk.Frame(self,bg=FRAME)
        cards.pack(fill='x',padx=12,pady=4)
        self.names=[]
        self.match_buttons=[]
        for slot in range(4):
            frame=tk.Frame(cards,bg='white',padx=6,pady=5,highlightthickness=1,highlightbackground='#d8dde2')
            frame.grid(row=0,column=slot,sticky='nsew',padx=(0,5))
            cards.columnconfigure(slot,weight=1,uniform='plans')
            buttons=tk.Frame(frame,bg='white')
            buttons.pack(fill='x')
            ttk.Button(buttons,text=f'Load Plan{slot+1} DVH.txt',style='Load.TButton',command=lambda i=slot:self.load(i)).pack(side='left')
            ttk.Button(buttons,text='Clear',width=5,command=lambda i=slot:self.clear(i)).pack(side='right')
            name=tk.Label(frame,text='No DVH loaded',bg='white',fg=INK,font=(FONT,10),justify='left',anchor='w',wraplength=235,height=3)
            name.pack(fill='x')
            self.names.append(name)
            review=ttk.Button(frame,text="Review structure matches",command=lambda i=slot:app.review_structure_matches(i,comparison=True))
            self.match_buttons.append(review)
        frame=tk.Frame(self,bg=FRAME)
        frame.pack(fill='both',expand=True,padx=12,pady=4)
        tk.Label(frame,text='PLAN DOSE / EQD2',bg=FRAME,fg='white',font=(FONT,12,'bold'),anchor='w').pack(fill='x',pady=(3,3))
        self.header=tk.Frame(frame,bg=HEADER)
        self.header.pack(fill='x')
        self.head_grid=tk.Frame(self.header,bg=HEADER)
        self.head_grid.pack(side='left',fill='x',expand=True)
        outer=tk.Frame(frame,bg='white')
        outer.pack(fill='both',expand=True)
        self.canvas=tk.Canvas(outer,bg='white',highlightthickness=0,yscrollincrement=22)
        scrollbar=ttk.Scrollbar(outer,orient='vertical',command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side='right',fill='y')
        self.canvas.pack(side='left',fill='both',expand=True)
        tk.Frame(self.header,bg=HEADER,width=scrollbar.winfo_reqwidth()).pack(side='right',fill='y')
        self.grid_frame=tk.Frame(self.canvas,bg='#d3d8dc')
        win=self.canvas.create_window((0,0),window=self.grid_frame,anchor='nw')
        def resize(event):
            self.canvas.itemconfigure(win,width=event.width)
            proportions=[240,130,130,130,130,100,110]
            if self.cylinder: proportions=[240,130,130,130,130,0,0]
            widths=[int(event.width*w/sum(proportions)) for w in proportions]
            widths[0]+=event.width-sum(widths)
            for grid in (self.grid_frame,self.head_grid):
                for col,width in enumerate(widths):
                    grid.columnconfigure(col,minsize=width,weight=0)
            for col,label in enumerate(self.headings):
                label.configure(wraplength=max(30,widths[col]-12),justify='center' if col else 'left')
        self.canvas.bind('<Configure>',resize)
        self.grid_frame.bind('<Configure>',lambda e:self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        for col,text in enumerate(['Structure / dose parameter','Plan 1','Plan 2','Plan 3','Plan 4','Goal / soft\nconstraint','Tolerance / hard\nconstraint']):
            self.headings.append(self.cell(self.head_grid,0,col,text,HEADER,True))
        row=0
        for title,key,metrics in self.app.course.structures:
            header=tk.Label(self.grid_frame,text=title,bg=HEADER,fg=INK,font=(FONT,10,'bold'),anchor='w',padx=7,pady=0)
            header.grid(row=row,column=0,columnspan=7,sticky='nsew',pady=(8 if row else 0,2))
            row+=1
            for metric in metrics:
                k=f'{key}_{metric.key}'
                self.cell(self.grid_frame,row,0,metric.label,'white').configure(padx=36)
                for slot in range(4):
                    label=self.cell(self.grid_frame,row,slot+1,'',BLUE if metric.ab else 'white')
                    if metric.ab:
                        self.physical[k,slot]=label
                    else:
                        self.volumes[k,slot]=label
                for col in (5,6):
                    self.cell(self.grid_frame,row,col,'','white')
                row+=1
                if metric.ab:
                    self.cell(self.grid_frame,row,0,f'Total {metric.label.replace("[Gy]", "EQD2 [Gy]")}', '#fafbfc').configure(padx=36)
                    for slot in range(4):
                        self.results[k,slot]=self.cell(self.grid_frame,row,slot+1,'','white',True)
                    self.cell(self.grid_frame,row,5,metric.goal,'#fafbfc')
                    self.cell(self.grid_frame,row,6,metric.hard,'#fafbfc')
                    row+=1
        if self.cylinder:
            for grid in (self.head_grid,self.grid_frame):
                for child in grid.winfo_children():
                    if int(child.grid_info().get('column',0))>=5: child.grid_remove()
        def bind_wheel(widget):
            def scroll(event):
                self.canvas.yview_scroll(-1 if event.delta>0 or event.num==4 else 1,'units')
                return 'break'
            for event in ('<MouseWheel>','<Button-4>','<Button-5>'):
                widget.bind(event,scroll)
            for child in widget.winfo_children():
                bind_wheel(child)
        bind_wheel(outer)
        footer=tk.Frame(self,bg=BG)
        footer.pack(fill='x',padx=12,pady=(3,8))
        ttk.Button(footer,text='Export comparison PDF',command=self.export_report).pack(side='right')

    @staticmethod
    def cell(parent,row,col,text,bg,bold=False):
        label=tk.Label(parent,text=text,bg=bg,fg=INK,font=(FONT,10,'bold' if bold else 'normal'),anchor='w' if col==0 else 'center',padx=5,pady=0,width=1)
        label.grid(row=row,column=col,sticky='nsew',padx=(0,1),pady=(0,1))
        return label

    def commit_prescription(self,event=None):
        try:
            if self.prescription_var.get()!=self.prescription_displayed:
                self.prescription_gy=positive_dose(self.prescription_var.get())
            self.prescription_var.set(fmt(self.prescription_gy))
            self.prescription_displayed=self.prescription_var.get()
            self.refresh()
            return True
        except ValueError as error:
            self.app.status_text.set(str(error))
            messagebox.showerror('Prescription',str(error),parent=self)
            return False

    def settings(self):
        course=deepcopy(self.app.course)
        course.count=int(self.count.get()[0])
        course.prescription_gy=self.prescription_gy
        return course

    def refresh(self):
        for slot,button in enumerate(self.match_buttons):
            if self.model.plans[slot]:button.pack(fill="x",pady=(3,0))
            else:button.pack_forget()
        c=self.settings()
        summary=f'Total BT: {fmt(c.prescription_gy*c.count)} Gy | BT EQD2₁₀: {fmt(c.prescription_eqd2())} Gy'
        if c.mode!='Cylinder':summary+=f' | EBRT: {fmt(c.dose_per_fx)} Gy × {c.prior_fractions} Fx'
        self.summary.configure(text=summary)
        first=next((p for p in self.model.plans if p),None)
        identity=first or self.app.course
        self.patient.configure(text=f'Patient: {identity.patient or "—"} | ID: {identity.patient_id or "—"}')
        for slot,parsed in enumerate(self.model.plans):
            self.names[slot].configure(text=self.model.files[slot] if parsed else 'No DVH loaded')
            self.headings[slot+1].configure(text=f'Plan {slot+1}: {self.model.files[slot]}' if parsed else f'Plan {slot+1}',wraplength=max(30,self.headings[slot+1].winfo_width()-12))
            scenario=self.model.scenario(slot,c)
            for _,key,metrics in self.app.course.structures:
                for metric in metrics:
                    k=f'{key}_{metric.key}'
                    value=scenario.values[0].get(k) if scenario else None
                    label=self.physical[k,slot] if metric.ab else self.volumes[k,slot]
                    label.configure(text=fmt(value))
                    if metric.ab:
                        total=scenario.total(k) if scenario else None
                        result=status(total,metric)
                        self.results[k,slot].configure(text=fmt(total),bg='white' if result=='neutral' else COLORS[result],fg=INPUT_INK)


    def load(self,slot):
        if not self.commit_prescription() or not self.app.commit_inputs():
            return
        path=self.app.choose_dvh_file(f'Load plan {slot+1} DVH')
        if not path:
            return
        try:
            parsed=import_with_volumes(self,lambda volumes:self.model.load(slot,path,self.settings(),volumes))
            if parsed is None:
                return
            self.refresh();self.app.refresh()
        except (ValueError,OSError) as error:
            messagebox.showerror('Plan comparison import',str(error),parent=self)

    def clear(self,slot):
        self.model.clear(slot)
        self.app.refresh()

    def clear_all(self):
        if messagebox.askyesno('Clear comparison','Clear all four comparison plans?',default='no',parent=self):
            self.model=PlanComparison()
            self.app.refresh()

    def export_report(self):
        if not self.commit_prescription() or not self.app.commit_inputs():
            return
        from embrace_pdf import export_comparison_pdf
        path=filedialog.asksaveasfilename(parent=self,title='Export plan comparison',initialfile=('PORTEC4' if self.app.course.mode=='Cylinder' else 'EMBRACE2')+'_Plan_Comparison.pdf',defaultextension='.pdf',filetypes=[('PDF report','*.pdf')])
        if path:
            try:
                export_comparison_pdf(self.model,self.settings(),path)
            except Exception as error:
                messagebox.showerror('PDF Export Error',str(error),parent=self)
