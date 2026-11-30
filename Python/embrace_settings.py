"""Per-workstation settings for the shared patient session directory."""
import json
import os
from pathlib import Path
import sys


DEFAULT_PATIENT_FOLDER=r'D:\OTP_DATA\Physics BT\Patient Treatment'

def default_folder():
    return Path(DEFAULT_PATIENT_FOLDER) if sys.platform=='win32' else None


def settings_path():
    base=Path(os.environ.get('APPDATA',Path.home())) if sys.platform=='win32' else Path.home()/'Library'/'Application Support' if sys.platform=='darwin' else Path.home()/'.config'
    return base/'EMBRACE EQD2'/'settings.json'


def shared_folder():
    override=os.environ.get('EMBRACE_PATIENT_FOLDER')
    if override:return Path(override).expanduser()
    try:
        value=json.loads(settings_path().read_text()).get('patient_folder')
        return Path(value).expanduser() if value else default_folder()
    except (OSError,ValueError,TypeError):return default_folder()


def set_shared_folder(path):
    path=Path(path).expanduser().resolve()
    if not path.is_dir():raise ValueError('Select an available shared patient folder.')
    config=settings_path();config.parent.mkdir(parents=True,exist_ok=True)
    temporary=config.with_suffix('.tmp');temporary.write_text(json.dumps({'patient_folder':str(path)}))
    os.replace(temporary,config)
    return path
