"""Convert Word attachments locally, preserving originals and document layout."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def word_pdf(path):
    path=Path(path)
    if path.suffix.lower() not in ('.doc','.docx'):raise ValueError('Choose a .doc or .docx Word document.')
    with tempfile.TemporaryDirectory(prefix='embrace-word-') as tmp:
        root=Path(tmp);source=root/('attachment'+path.suffix.lower());shutil.copyfile(path,source)
        output=root/'attachment.pdf'
        office=shutil.which('soffice') or shutil.which('libreoffice')
        if not office:
            candidates=[Path('/Applications/LibreOffice.app/Contents/MacOS/soffice')]
            if sys.platform=='win32':
                candidates += [Path(os.environ.get(key,'C:/Program Files'))/'LibreOffice/program/soffice.exe' for key in ('PROGRAMFILES','PROGRAMFILES(X86)')]
            office=next((str(p) for p in candidates if p.is_file()),None)
        try:
            if office:
                subprocess.run([office,'-env:UserInstallation='+ (root/'profile').as_uri(),'--headless','--convert-to','pdf','--outdir',str(root),str(source)],check=True,capture_output=True,timeout=120)
            elif sys.platform=='darwin':
                script='''on run argv
set sourcePath to POSIX file (item 1 of argv) as text
set targetPath to POSIX file (item 2 of argv) as text
tell application "Microsoft Word"
    set previousSecurity to automation security
    set automation security to 3
    try
        open file name sourcePath read only true
        set importedDocument to active document
        save as importedDocument file name targetPath file format format PDF
        close importedDocument saving no
        set automation security to previousSecurity
    on error errorMessage number errorNumber
        try
            close importedDocument saving no
        end try
        set automation security to previousSecurity
        error errorMessage number errorNumber
    end try
end tell
end run'''
                subprocess.run(['osascript','-',str(source),str(output)],input=script,text=True,check=True,capture_output=True,timeout=120)
            elif sys.platform=='win32':
                script='''$ErrorActionPreference = 'Stop'
$word = $null; $doc = $null
try {
  $word = New-Object -ComObject Word.Application
  $word.Visible = $false; $word.DisplayAlerts = 0; $word.AutomationSecurity = 3
  $doc = $word.Documents.Open($env:EMBRACE_WORD_INPUT, $false, $true)
  $doc.ExportAsFixedFormat($env:EMBRACE_WORD_OUTPUT, 17)
} finally {
  if ($doc) { $doc.Close(0); [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($doc) }
  if ($word) { $word.Quit(); [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($word) }
}'''
                env=dict(os.environ,EMBRACE_WORD_INPUT=str(source),EMBRACE_WORD_OUTPUT=str(output))
                subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',script],env=env,check=True,capture_output=True,timeout=120,creationflags=subprocess.CREATE_NO_WINDOW)
            else:raise ValueError('Word attachments need Microsoft Word or LibreOffice installed on this computer.')
        except (subprocess.SubprocessError,OSError) as error:
            raise ValueError('Could not convert this Word document. Check that Microsoft Word or LibreOffice is installed and that document access is allowed. You can also attach a PDF exported from Word.') from error
        if not output.is_file():raise ValueError('Word did not produce a PDF. Open the document in Word to check it, or attach its exported PDF.')
        return output.read_bytes()
