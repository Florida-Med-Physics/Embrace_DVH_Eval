import io
import os
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PIL import Image
from reportlab.pdfgen import canvas
import pypdfium2 as pdfium
from embrace_core import Course, PlanComparison
from embrace_session import save_session,load_session,encode,patient_filename
from embrace_documents import read_attachment,attachment_thumbnail
from embrace_pdf import export_pdf
from embrace_export import export_cylinder_workbook

TEXT='Patient: Synthetic QA\nPatient Id: QA-SESSION\nPlan: Test\nDose [Gy]\nVolume [cc]\nCumulative mode\nROI: CTV_HR\n0 10\n5 9\n10 0\nROI: Custom\n0 20\n7 18\n14 0\n'

def pdf_text(path):
    with pdfium.PdfDocument(path) as doc:
        output=[]
        for page in doc:
            text=page.get_textpage();output.append(text.get_text_range());text.close();page.close()
    return output

class SessionTests(unittest.TestCase):
    def test_portable_round_trip_and_rematch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'source.txt';source.write_text(TEXT)
            c=Course();c.load(0,source);c.select_fraction(2);c.set_fx_date(1,'2026-11-30')
            c.set_points(0,[{'group':'QA','name':'A_L','target':'point_a_left','dose':4.92431}],'2026-11-28')
            c.ct_dates[0]='2026-11-27';c.rp_names[0]='QA plan';c.rp_dates[0]='2026-11-28';c.rd_dates[0]='2026-11-28'
            image=root/'test.png';Image.new('RGB',(50,40),'blue').save(image)
            c.attachments[2]=[read_attachment(image)]
            model=PlanComparison();model.load(0,source,c)
            payload={'active_mode':'GYN','active_tab':2,'courses':{'GYN':c,'Cylinder':Course.for_mode('Cylinder')},'comparisons':{'GYN':[model,'4 Fx',7.]}}
            path=root/patient_filename(c);save_session(path,payload)
            source.unlink();image.unlink()
            restored=load_session(path)
            self.assertEqual(encode(restored),encode(payload))
            loaded=restored['courses']['GYN'];loaded.rematch_structures(0,{'CTV_HR':None,'Custom':'ctvhr'})
            self.assertEqual(loaded.values[1]['ctvhr_D90'],7)
            self.assertIs(loaded.effective_dvh(2),loaded.dvhs[0])
            self.assertEqual(loaded.point_doses[2]['point_a_left'],4.92431)
            export_pdf(loaded,root/'report.pdf',fraction=2)
            pages=pdf_text(root/'report.pdf')
            self.assertIn('test.png',pages[0]);self.assertIn('Custom',' '.join(pages))
            restored['comparisons']['GYN'][0].rematch_structures(0,{'CTV_HR':None,'Custom':'gtvres'},loaded)
            self.assertIn('gtvres_D98',restored['comparisons']['GYN'][0].plans[0].metrics)

    def test_invalid_files_and_atomic_failure(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'patient.session.json';c=Course()
            payload={'active_mode':'GYN','courses':{'GYN':c}}
            save_session(path,payload);before=path.read_bytes()
            with patch('embrace_session.os.replace',side_effect=OSError('disk error')):
                with self.assertRaises(OSError):save_session(path,payload)
            self.assertEqual(path.read_bytes(),before)
            for change in ('version','count','values','current_fraction'):
                doc=json.loads(before)
                if change=='version':doc['version']=999
                else:doc['session']['courses']['GYN']['fields'][change]={'count':8,'values':[],'current_fraction':9}[change]
                path.write_text(json.dumps(doc))
                with self.assertRaises(ValueError):load_session(path)

    def test_dates_and_fraction_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'source.txt';path.write_text(TEXT)
            c=Course();c.load(0,path);date=c.dvhs[0].source_date
            c.rp_dates[0]=date;c.rd_dates[0]='2000-01-01'
            self.assertEqual(len(c.date_mismatches(0)),1)
            self.assertIn('RD',c.date_mismatches(0)[0])
            c.rp_dates[1]='2000-01-01';self.assertEqual(len(c.date_mismatches(1)),1)
            for fx in (-1,4,None,True):
                with self.assertRaises(ValueError):c.select_fraction(fx)
            c.set_count(5);c.select_fraction(4);c.set_count(3);self.assertIsNone(c.current_fraction)

class AttachmentTests(unittest.TestCase):
    def test_pdf_forms_images_order_and_selected_fraction(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);form=root/'form.pdf'
            pdf=canvas.Canvas(str(form));pdf.drawString(40,700,'QA ATTACHED FORM');pdf.acroForm.textfield(name='test',value='Filled QA',x=40,y=650);pdf.showPage();pdf.drawString(40,700,'FORM PAGE TWO');pdf.save()
            png=root/'image.png';Image.new('RGB',(120,80),'green').save(png)
            source=root/'dvh.txt';source.write_text(TEXT)
            c=Course();c.load(0,source)
            c.attachments[1]=[read_attachment(form),read_attachment(png)]
            self.assertGreater(attachment_thumbnail(c.attachments[1][0]).width,0)
            export_pdf(c,root/'report.pdf',fraction=1)
            pages=pdf_text(root/'report.pdf')
            self.assertIn('QA ATTACHED FORM',pages[0]);self.assertIn('FORM PAGE TWO',pages[1]);self.assertIn('image.png',pages[2])
            self.assertIn('RELATIVE DVH',pages[3])
            export_pdf(c,root/'other.pdf',fraction=0)
            self.assertNotIn('QA ATTACHED FORM',' '.join(pdf_text(root/'other.pdf')))
            export_pdf(c,root/'worksheet.pdf',fraction=1,worksheet_only=True)
            self.assertNotIn('QA ATTACHED FORM',' '.join(pdf_text(root/'worksheet.pdf')))

    def test_cylinder_points_export(self):
        import zipfile
        c=Course.for_mode('Cylinder')
        c.set_points(0,[{'group':'QA','name':'A_L','target':'point_a_left','dose':4.5}],'2026-11-30')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);export_pdf(c,root/'cylinder.pdf')
            self.assertIn('Point A LT',' '.join(pdf_text(root/'cylinder.pdf')))
            export_cylinder_workbook(c,root/'cylinder.xlsx')
            with zipfile.ZipFile(root/'cylinder.xlsx') as archive:
                text=archive.read('xl/worksheets/sheet1.xml').decode()
            self.assertIn('REFERENCE POINTS',text);self.assertIn('4.5',text)


class ImportAndSettingsTests(unittest.TestCase):
    def test_windows_shared_folder_default_and_remembered_choice(self):
        from unittest.mock import patch
        import embrace_settings
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);config=root/'settings.json'
            with patch('embrace_settings.settings_path',return_value=config),patch.dict(os.environ,{},clear=True):
                with patch.object(embrace_settings.sys,'platform','win32'):
                    self.assertEqual(str(embrace_settings.shared_folder()),r'D:\OTP_DATA\Physics BT\Patient Treatment')
                embrace_settings.set_shared_folder(root)
                self.assertEqual(embrace_settings.shared_folder(),root.resolve())

    def test_word_original_and_pdf_are_embedded(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);path=root/'form.docx';path.write_bytes(b'synthetic original')
            stream=io.BytesIO();pdf=canvas.Canvas(stream);pdf.drawString(40,700,'Converted form');pdf.save()
            with patch('embrace_word.word_pdf',return_value=stream.getvalue()):attachment=read_attachment(path)
            self.assertEqual(attachment['original_data'],b'synthetic original')
            self.assertEqual(attachment['kind'],'pdf')
            c=Course();c.attachments[0]=[attachment]
            save_session(root/'case.json',{'active_mode':'GYN','courses':{'GYN':c}})
            self.assertEqual(load_session(root/'case.json')['courses']['GYN'].attachments[0][0],attachment)

    def test_date_confirmation_can_cancel_and_remembers_acknowledgment(self):
        from unittest.mock import patch
        from EMBRACE2_EQD2_Excel_Autogenerator import App
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'source.txt';path.write_text(TEXT)
            c=Course();c.load(0,path);c.rp_dates[0]='2000-01-01'
            with patch('EMBRACE2_EQD2_Excel_Autogenerator.messagebox.askyesno',return_value=False):
                self.assertFalse(App.confirm_source_dates(object(),c,0))
            self.assertEqual(c.date_acknowledgments[0],'')
            with patch('EMBRACE2_EQD2_Excel_Autogenerator.messagebox.askyesno',return_value=True) as prompt:
                self.assertTrue(App.confirm_source_dates(object(),c,0));self.assertEqual(prompt.call_count,1)
                self.assertTrue(App.confirm_source_dates(object(),c,0));self.assertEqual(prompt.call_count,1)
            c.set_points(0,[{'group':'QA','name':'A_L','target':'point_a_left','dose':4.5}],'2000-01-01')
            self.assertFalse(any('RD' in item for item in c.date_mismatches(1)))
            self.assertTrue(any('RD' in item for item in c.date_mismatches(0)))
            c.rd_dates[1]='2000-01-01'
            self.assertTrue(any('RD' in item for item in c.date_mismatches(1)))

    def test_patient_names_accept_dicom_separators(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'source.txt';path.write_text(TEXT)
            c=Course(patient='Synthetic^QA',patient_id='QA-SESSION');c.load(0,path)
            self.assertEqual(c.patient_id,'QA-SESSION')

if __name__=='__main__':unittest.main()
