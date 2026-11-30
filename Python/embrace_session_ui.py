"""Session and explicit current-fraction controls for the desktop app."""
from pathlib import Path
import sys
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from embrace_core import Course, fmt
from embrace_session import save_session, load_session, patient_filename, encode
from embrace_theme import BG, INK, MUTED, FONT
from embrace_settings import shared_folder,set_shared_folder


class SessionUI:
    def setup_session_actions(self):
        self.session_path=None
        self.saved_session=None
        self.fraction_dialog=None
        menu=tk.Menu(self)
        file=tk.Menu(menu,tearoff=False)
        file.add_command(label='Shared patient folder…',command=self.configure_patient_folder)
        file.add_separator()
        file.add_command(label='New session',command=self.new_session)
        file.add_command(label='Open session…',command=self.open_session,accelerator='Ctrl+O')
        file.add_command(label='Save session',command=self.save_current_session,accelerator='Ctrl+S')
        file.add_command(label='Save session as…',command=lambda:self.save_current_session(True))
        menu.add_cascade(label='File',menu=file);self.configure(menu=menu)
        bindings=[('<Control-s>',self.save_current_session),('<Control-o>',self.open_session)]
        if sys.platform=='darwin':bindings += [('<Command-s>',self.save_current_session),('<Command-o>',self.open_session)]
        for key,callback in bindings:self.bind(key,lambda event,fn=callback:fn())
        self.protocol('WM_DELETE_WINDOW',self.close_session)

    def configure_patient_folder(self):
        current=shared_folder()
        path=filedialog.askdirectory(parent=self,title='Select the shared patient session folder',initialdir=str(current) if current else None)
        if not path:return None
        try:return set_shared_folder(path)
        except (OSError,ValueError) as error:messagebox.showerror('Shared patient folder',str(error),parent=self);return None

    def session_payload(self):
        courses=dict(self.mode_courses);courses[self.course.mode]=self.course
        comparisons=dict(self.mode_comparisons)
        comparisons[self.course.mode]=[self.comparison.model,self.comparison.count.get(),self.comparison.prescription_gy]
        return {'active_mode':self.course.mode,'courses':courses,'comparisons':comparisons,
                'active_tab':self.notebook.index(self.notebook.select())}

    def save_current_session(self,save_as=False):
        if not self.commit_inputs() or not self.comparison.commit_prescription():return False
        if not (self.course.patient_id or self.course.patient):
            known=next((p for p in self.comparison.model.plans if p),None)
            if known:self.course.patient=known.patient;self.course.patient_id=known.patient_id;self.refresh()
        if not (self.course.patient_id or self.course.patient):
            identity=simpledialog.askstring('Patient session','Patient ID for this session:',parent=self)
            if not identity or not identity.strip():return False
            self.course.patient_id=identity.strip();self.refresh()
        root=shared_folder() or self.configure_patient_folder()
        if root is None:return False
        if not root.is_dir():
            if not messagebox.askyesno('Shared patient folder',f'The patient folder is unavailable:\n{root}\n\nSelect a different folder?',parent=self):return False
            root=self.configure_patient_folder()
            if root is None:return False
        name=patient_filename(self.course)
        directory=root/name.removesuffix('_EMBRACE.session.json')
        try:directory.mkdir(exist_ok=True)
        except OSError as error:messagebox.showerror('Save session',str(error),parent=self);return False
        path=directory/name
        if save_as:
            selected=filedialog.asksaveasfilename(parent=self,title='Save another session in the patient folder',initialdir=str(directory),initialfile=name,defaultextension='.session.json',filetypes=[('EMBRACE session','*.session.json')])
            if not selected:return False
            path=Path(selected)
            if not path.resolve().is_relative_to(root.resolve()):
                messagebox.showerror('Save session','Save sessions inside the configured shared patient folder.',parent=self);return False
        elif self.session_path and Path(self.session_path).resolve().is_relative_to(directory.resolve()):path=Path(self.session_path)
        if path.exists() and str(path)!=self.session_path:
            if not messagebox.askyesno('Existing patient session','A saved session already exists for this patient. Replace it with the current session?',default='no',parent=self):return False
        try:
            payload=self.session_payload();save_session(path,payload)
            self.session_path=str(path);self.saved_session=encode(payload)
            self.status_text.set(f'Session saved: {Path(path).name}')
            return True
        except Exception as error:messagebox.showerror('Save session',str(error),parent=self);return False

    def confirm_discard(self):
        if not self.commit_inputs():return False
        payload=self.session_payload()
        populated=any(c.patient or c.patient_id or any(c.values) or any(c.point_records) or any(c.point_doses) or any(c.attachments) or any(c.screenshots)
                      for c in payload['courses'].values()) or any(any(v[0].plans) for v in payload['comparisons'].values())
        if not populated or encode(payload)==self.saved_session:return True
        answer=messagebox.askyesnocancel('Unsaved session','Save this patient session before continuing?',parent=self)
        return self.save_current_session() if answer else answer is False

    def open_session(self):
        path=filedialog.askopenfilename(parent=self,title='Open patient session',initialdir=str(shared_folder()) if shared_folder() else None,filetypes=[('EMBRACE session','*.session.json'),('JSON','*.json')])
        if not path:return False
        try:payload=load_session(path)
        except Exception as error:messagebox.showerror('Open session',str(error),parent=self);return False
        if not self.confirm_discard():return False
        self.mode_courses=payload['courses'];self.mode_comparisons=payload.get('comparisons',{})
        self.course=self.mode_courses[payload['active_mode']];self.mode_var.set(self.course.mode)
        self.notebook.unbind('<<NotebookTabChanged>>');self.notebook.destroy();del self.comparison
        self.build_pages();self.restore_comparison()
        self.refresh()
        self.notebook.select(payload.get('active_tab',0))
        self.session_path=str(path);self.saved_session=encode(self.session_payload())
        self.status_text.set(f'Loaded session: {Path(path).name}')
        # Require confirmation even when the session remembers the last fraction.
        self.after_idle(self.prompt_fraction)
        return True

    def restore_comparison(self):
        state=self.mode_comparisons.get(self.course.mode)
        if state:
            model,count,rx=state
            self.comparison.model=model;self.comparison.count.set(count)
            self.comparison.prescription_gy=rx;self.comparison.prescription_var.set(fmt(rx))
            self.comparison.prescription_displayed=fmt(rx);self.comparison.refresh()

    def new_session(self):
        if not self.confirm_discard():return
        self.course=Course.for_mode(self.course.mode)
        self.mode_courses={self.course.mode:self.course};self.mode_comparisons={}
        self.notebook.unbind('<<NotebookTabChanged>>');self.notebook.destroy();del self.comparison
        self.build_pages();self.session_path=None;self.saved_session=None
        self.after_idle(self.prompt_fraction)

    def close_session(self):
        if self.confirm_discard():self.destroy()

    def prompt_fraction(self):
        if self.fraction_dialog is not None and self.fraction_dialog.winfo_exists():return
        dialog=self.fraction_dialog=tk.Toplevel(self,bg=BG)
        dialog.title('Choose current fraction');dialog.transient(self);dialog.grab_set();dialog.resizable(False,False)
        tk.Label(dialog,text='Which fraction are you working on?',bg=BG,fg=INK,font=(FONT,12,'bold')).pack(padx=24,pady=(20,8))
        if self.course.current_fraction is not None:
            tk.Label(dialog,text=f'Last selected: Fx {self.course.current_fraction+1}',bg=BG,fg=MUTED).pack(pady=(0,8))
        selection=tk.StringVar(value='')
        combo=ttk.Combobox(dialog,textvariable=selection,values=[f'Fx {i+1}' for i in range(5)],state='readonly',width=18,justify='center')
        combo.pack(padx=24,pady=8)
        actions=tk.Frame(dialog,bg=BG);actions.pack(fill='x',padx=24,pady=(10,20))
        def accept():
            fx=int(selection.get().split()[-1])-1
            if fx>=self.course.count:
                if not messagebox.askyesno('Fraction count',f'Expand this course to {fx+1} fractions?',parent=dialog):return
                self.course.set_count(fx+1);self.count.set(f'{fx+1} Fx')
            self.course.select_fraction(fx)
            self.image_fx.set(selection.get());self.refresh();self.invalidate_preview()
            dialog.destroy();self.fraction_dialog=None
        proceed=ttk.Button(actions,text='Continue',style='Primary.TButton',state='disabled',command=accept)
        proceed.pack(side='right',padx=(12,0))
        combo.bind('<<ComboboxSelected>>',lambda event:proceed.configure(state='normal'))
        def open_saved():
            if self.open_session():dialog.destroy();self.fraction_dialog=None;self.after_idle(self.prompt_fraction)
        ttk.Button(actions,text='Open session…',command=open_saved).pack(side='left')
        dialog.protocol('WM_DELETE_WINDOW',self.close_session)
        dialog.update_idletasks()
        dialog.geometry(f'+{max(0,self.winfo_rootx()+(self.winfo_width()-dialog.winfo_reqwidth())//2)}+{max(30,self.winfo_rooty()+100)}')
        combo.focus_set()

    def require_fraction(self):
        if self.course.current_fraction is None:
            self.prompt_fraction();return None
        return self.course.current_fraction

    def fraction_changed(self,event=None):
        value=self.image_fx.get()
        if not value:return
        self.course.select_fraction(int(value.split()[-1])-1)
        self.refresh();self.invalidate_preview()
