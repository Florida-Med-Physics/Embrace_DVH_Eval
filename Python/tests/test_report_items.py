import io
from pathlib import Path
import sys
import tempfile
from copy import deepcopy
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PIL import Image
from embrace_core import Course
from embrace_pdf import export_pdf
from embrace_session import save_session,load_session
from embrace_report_items import report_items,DVH_ID,WORKSHEET_ID
from test_sessions_attachments import TEXT,pdf_text

class ReportItemTests(unittest.TestCase):
    def test_generated_items_and_preview_order_survive_sessions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'source.txt';source.write_text(TEXT)
            c=Course();self.assertEqual(report_items(c,0),[])
            c.load(0,source)
            self.assertEqual([a['id'] for a in report_items(c,1)],[DVH_ID,WORKSHEET_ID])
            image=io.BytesIO();Image.new('RGB',(80,60),'blue').save(image,format='PNG')
            c.attachments[1]=[{'name':'Isodose Fx2.png','kind':'image','data':image.getvalue()}]
            items=report_items(c,1)
            self.assertEqual([i['kind'] for i in items],['image','generated','generated'])
            c.report_order[1]=[WORKSHEET_ID,items[0]['id'],DVH_ID]
            before=deepcopy(c);export_pdf(c,root/'report.pdf',fraction=1)
            self.assertEqual(c,before)
            pages=pdf_text(root/'report.pdf')
            self.assertIn('PHYSICAL - BIOLOGICAL',pages[0]);self.assertIn('Isodose Fx2',pages[1]);self.assertIn('RELATIVE DVH',pages[2])
            save_session(root/'session.json',{'active_mode':'GYN','courses':{'GYN':c}})
            restored=load_session(root/'session.json')['courses']['GYN']
            self.assertEqual([a['id'] for a in report_items(restored,1)],c.report_order[1])
            restored.report_hidden[1]=[WORKSHEET_ID]
            export_pdf(restored,root/'without-worksheet.pdf',fraction=1)
            self.assertNotIn('PHYSICAL - BIOLOGICAL',' '.join(pdf_text(root/'without-worksheet.pdf')))
            self.assertEqual(len(pdf_text(root/'without-worksheet.pdf')),2)
            restored.report_hidden[1]=[]
            self.assertEqual(len(report_items(restored,1)),3)

    def test_image_only_report_and_unavailable_generated_items(self):
        c=Course();image=io.BytesIO();Image.new('RGB',(80,60),'red').save(image,format='PNG')
        c.screenshots[0]=image.getvalue()
        self.assertEqual(len(report_items(c,0)),1)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'image-only.pdf';export_pdf(c,path)
            self.assertEqual(len(pdf_text(path)),1)
        c.report_order[0]=[DVH_ID,WORKSHEET_ID,'legacy-screenshot-0']
        self.assertEqual([a['kind'] for a in report_items(c,0)],['image'])

if __name__=='__main__':unittest.main()
