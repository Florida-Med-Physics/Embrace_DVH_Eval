import sys,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from embrace_core import Course
from embrace_session_ui import SessionUI
from embrace_session import load_session

class PatientFolderTests(unittest.TestCase):
    def test_patient_folder_choice_is_reused_and_save_as_changes_it(self):
        app=Mock()
        course=Course(patient='QA',patient_id='QA-123')
        app.course=course;app.session_path=None
        app.commit_inputs.return_value=True
        app.comparison.commit_prescription.return_value=True
        app.session_payload.return_value={'active_mode':'GYN','courses':{'GYN':course},'comparisons':{},'active_tab':0}
        with tempfile.TemporaryDirectory() as tmp:
            first=Path(tmp)/'Existing patient folder';first.mkdir()
            second=Path(tmp)/'Alternate';second.mkdir()
            with patch('embrace_session_ui.shared_folder',return_value=Path(tmp)),patch('embrace_session_ui.filedialog.askdirectory',return_value=str(first)) as choose:
                self.assertTrue(SessionUI.save_current_session(app))
                saved=Path(app.session_path);self.assertEqual(saved.parent,first)
                self.assertTrue(saved.is_file());self.assertEqual(load_session(saved)['courses']['GYN'].patient_id,'QA-123')
                self.assertTrue(SessionUI.save_current_session(app));self.assertEqual(choose.call_count,1)
                choose.return_value=str(second)
                self.assertTrue(SessionUI.save_current_session(app,True))
                self.assertEqual(Path(app.session_path).parent,second)
                self.assertEqual(choose.call_args.kwargs['initialdir'],str(first))
                self.assertTrue(saved.is_file())

    def test_cancel_keeps_existing_session_path(self):
        app=Mock();app.course=Course(patient_id='QA');app.session_path='/existing/patient/QA.session.json'
        with patch('embrace_session_ui.filedialog.askdirectory',return_value=''):
            self.assertFalse(SessionUI.save_current_session(app,True))
            self.assertEqual(app.session_path,'/existing/patient/QA.session.json')
