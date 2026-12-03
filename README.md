# EMBRACE-2 EQD2 Dashboard

[![Download Mac](https://img.shields.io/badge/Download-Mac_Apple_Silicon-005b83?style=for-the-badge)](https://github.com/Florida-Med-Physics/Embrace_DVH_Eval/releases/latest/download/EMBRACE-EQD2-macOS-arm64.zip)
[![Download Windows](https://img.shields.io/badge/Download-Windows_64--bit-005b83?style=for-the-badge)](https://github.com/Florida-Med-Physics/Embrace_DVH_Eval/releases/latest/download/EMBRACE-EQD2-Windows-x64.zip)
[![Build executables](https://img.shields.io/badge/GitHub_Actions-Build_executables-354d60?style=for-the-badge)](https://github.com/Florida-Med-Physics/Embrace_DVH_Eval/actions/workflows/build-apps.yml)

Download and unzip the build for your computer, then open the app. No Python installation is needed.

> **Not validated for clinical use.** This software has not been validated or commissioned for clinical use. Every calculation, export, and report it produces — including the EMBRACE-2 and Cylinder (PORTEC-4) modes, α/β values, and dose constraints — must be reviewed by a qualified medical physicist before it informs any clinical decision.

A Python desktop port of `EMBRACE2_EQD2_Excel_Autogenerator (19).m` supplied September 16, 2026. The Python interface follows the MATLAB dashboard: patient and plan details, prior RT, targets, organs at risk, editable physical doses and read-only volumes, calculated EQD2 rows, colored totals, and Excel export.

## Launch

- **macOS:** double-click `Python/Launch_EMBRACE.command`. On the development Mac this selects the compatible Python runtime bundled with Codex; elsewhere it uses `python3`.
- **Windows:** double-click `Python/Launch_EMBRACE.bat`.
- **Terminal:** `python3 Python/EMBRACE2_EQD2_Excel_Autogenerator.py`.

Requires Python 3.10+ with working Tkinter. For source-code execution, install PDF support with `python3 -m pip install -r Python/requirements.txt`. Packaged applications include all dependencies. MATLAB and Excel are not required to run the dashboard. Excel is needed to recalculate the exported template formulas. The macOS system Python/Tk on the development machine crashes during window creation; the launcher avoids that installation when the bundled runtime is available.

## Workflow

1. Choose the current fraction when the app starts or a session is reopened. Set the adjacent prescription dose and fraction controls (default: 7 Gy × 4 Fx; 3–5 fractions supported).
2. Load each fraction's cumulative DVH TXT using its Upload button in the dark strip above its Fx column. The button determines the fraction; ROI suffixes do not select it.
3. Each import fills that fraction and later fractions not explicitly loaded. Explicit later imports are protected. Manual edits affect only the edited cell and do not protect the fraction from subsequent carry-forward.
4. Edit blue physical-dose cells and prior RT values. Structure names are neutral and volumes are read-only. Press Enter or leave the cell to calculate. Prior RT defaults to 1.8 Gy × 25 fractions.
5. Export the current course. The app finds `EQD2_with_tolerances_090126.xlsx` beside the script or in `Matlab`, or prompts for a template. It updates every sheet whose name contains `FX1-4`.

Green totals meet the planning goal / soft constraint. Yellow totals miss that goal but meet the tolerance / hard constraint. Red totals fail the tolerance. Blank constraints have no color. Comparisons retain MATLAB's strict `<` and `>` operators and inclusive `90–95` range.

## Patient sessions and attachments

Use **File → Save session** to save imports, structure and point matches, edited values and dates, comparison plans, current fraction, and attachments together. **File → Open session** resumes the saved case; choose the current fraction again before continuing. Imported DVH text and parsed DICOM point/date information are embedded, so a session can be reloaded on another computer without finding each TXT or DICOM again.

On Windows the shared patient-folder default is `D:\OTP_DATA\Physics BT\Patient Treatment\`. **File → Shared patient folder** lets you select a different location, remembered on that workstation. On macOS, select the mounted shared folder. The first save prompts you to choose the patient folder and writes the patient-specific `.session.json` directly there. Later saves reuse that exact file path, including after reopening a session. **Save session as…** lets you choose another patient folder. Administrators can override the folder with `EMBRACE_PATIENT_FOLDER`.

**Manage Attachments** is available on the Course Dashboard and PDF Preview. The list automatically includes captured isodose images, the generated DVH, and the EQD2 worksheet when available. Add PDFs, images, or Word documents, and reorder or remove any item. The PDF preview and exported report follow exactly this list. Removed generated reports can be restored; worksheet-only export remains separate. Word conversion uses a locally installed Microsoft Word or LibreOffice; sessions retain both the original Word file and its converted PDF. PDF/image attachments need no additional software. Screenshots can still be captured directly with **Snip Screen**.

Structure-match changes update the worksheet, carried DVH curves, and the generated PDF preview immediately. Plan Comparison also has a structure-match review for each imported plan. Imported point doses carry forward to later fractions without their own points, and replacing a DVH preserves points, DICOM dates, and attachments. Cylinder mode includes reference points in its worksheet and exports.

When RP or RD dates differ from the imported DVH source date, the app asks for confirmation and keeps a visible warning. This comparison uses source dates, including carried DVHs, rather than the editable treatment date. Existing patient and RP/RD identity checks remain enforced.

The worksheet divider previews its new position during dragging and resizes on release. It cannot hide the top controls. Horizontal window resizing has no application-defined maximum.

## Calculation parity

- Dose contribution: `d × (1 + d/(α/β)) / (1 + 2/(α/β))`.
- α/β = 10 Gy for targets, 3 Gy for OARs. Prior RT contribution uses its dose per fraction and fraction count.
- Target metrics: GTV_res D98; CTV_HR D98/D90/D50; CTV_IR D98/D90. OAR metrics: bladder, rectum, sigmoid and bowel D0.1cc/D2cc. Each structure has a per-fraction volume.
- Structure aliases, dose-sorted linear interpolation, nearest-volume fallback and maximum cumulative volume follow the supplied MATLAB code.
- Imported and edited physical values are stored to two decimal places before EQD2 calculation, matching MATLAB's table behavior. Totals sum unrounded EQD2 contributions, then display one decimal. Constraint colors retain the original two-decimal comparison precision; display rounding does not change the stored doses or calculations.
- Shortening the course clears inactive fractions. Expanding it copies the most recent explicitly loaded fraction into new columns. Clear All preserves the selected course length and resets prior RT.
- As in MATLAB, metrics absent from a subsequent DVH import retain existing values; clear the dashboard when beginning a new case. Duplicate recognized ROIs use the last matching ROI in file order.

## Deliberate safeguards in the Python port

Patient name and ID are checked together before changing course state. Nonfinite numeric input and ambiguous dose units are rejected. Relative-volume exports require a total structure volume in cc, read from metadata or requested during import. The source template cannot be overwritten. Export clears missing/inactive physical inputs, including the template's sixth-fraction column, so its sample values and physical carry formulas cannot contribute. Calculated formulas, formatting and other archive contents remain intact. Stale formula caches in updated sheets are removed and full Excel recalculation is requested on open. The exporter expects the supplied template's existing cell layout.

The template contains additional sections beyond the dashboard; those remain unchanged. Export is a populated template, not a screenshot of the dashboard. Blank metrics can display differently after Excel recalculates the template's existing formulas.

## Verification

Run `python3 -m unittest discover -s Python/tests -v`. Synthetic tests cover unit conversion, metrics, interpolation boundaries, invalid input, carry protection, course resizing, atomic patient mismatch handling, prior RT/EQD2, rounding, constraint boundaries and export preservation. No patient DVH data is included.

A live Tkinter smoke test verified window construction, the displayed EQD2 result and fraction controls. The port was checked against the MATLAB source; MATLAB execution and native Excel recalculation have not been performed. Clinical commissioning against approved cases remains separate from these software tests.

The earlier `Python/DVH_to_EQD2.py` single-fraction utility is retained but is not used by this dashboard.

## Standalone applications

Packaged builds include Python, Tkinter, and the Excel template. End users do not need to install Python.

- **Apple Silicon Mac:** unzip `EMBRACE-EQD2-macOS-arm64.zip`, then open `EMBRACE EQD2.app`. You may drag it to Applications.
- **64-bit Windows:** unzip `EMBRACE-EQD2-Windows-x64.zip`, then double-click `EMBRACE EQD2.exe`.

The Mac build targets Apple Silicon (M-series), not Intel Macs. These builds have no publisher certificate or Apple notarization; another computer may display an operating-system security prompt. Organization-managed computers may require IT approval.

The download buttons above point to the latest published release. Release downloads remain available without the 30-day Actions artifact limit.

To build both executables on GitHub, click **Build executables** above, then **Run workflow**, select `main`, leave `release_tag` blank, and click **Run workflow** again (repository write access required). After both jobs succeed, open the run and download the Mac or Windows ZIP under **Artifacts**. These build artifacts are retained for 30 days. The optional `release_tag` is for maintainers publishing to an existing draft release. Patient files are not included or sent to the build service.

To rebuild locally, create a virtual environment on the target operating system, install `packaging/requirements.txt`, and run `python packaging/build.py`. The script builds the app, launches the packaged executable for GUI/calculation/template-export checks, then creates the ZIP in `dist`. Windows executables must be built on Windows. The build smoke-test report is stored in `build/packaged-smoke-test.json`.


## Compact dashboard and PDF reports

The dashboard uses one decimal place for displayed dose/volume values, retains input precision for calculation, keeps fraction headers visible during scrolling, and reserves blue for editable dose inputs. Structure names and read-only DVH volumes use neutral backgrounds. Source filenames are always visible.

**Export PDF** creates a printable report of the current course, with separate target and OAR pages, prior RT, per-fraction physical doses and EQD2, totals, constraints, color coding and source-file details. PDF generation does not require Excel. The Excel exporter continues to preserve the supplied template's styles and formulas.

## Plan comparison tab

Load one TXT into each of up to four plan slots. Each slot is an independent scenario: the same DVH doses are repeated for the selected 3, 4, or 5 fractions, then the shared prior RT contribution is added. Physical-dose rows show one fraction; total EQD2 rows show the entire scenario. Planning goals and soft/hard constraints are the same as the course dashboard. The comparison has its own fraction-count selector so exploring a shorter course does not erase imported fractions in the dashboard. Changing the comparison count or shared prior RT updates every loaded comparison plan.

Plans must refer to the same patient. The comparison and dashboard keep their DVH inputs separate. A plan reload fully replaces that comparison slot, including clearing metrics absent from the new file. **Export comparison PDF** saves the side-by-side scenario results. Empty cells indicate unavailable metrics, not zero dose.


## Dark compact view

Both tabs now use a dark theme. Bright cyan is reserved for editable fields; structure names, volumes, and inactive fields stay neutral. Physical-dose input cells are blue; calculated EQD2 value cells directly underneath are white with dark text, and cumulative totals retain their constraint colors. The ESTRO worksheet order is preserved in both tabs: each physical dose row is immediately followed by its EQD2 row. Per-fraction EQD2, cumulative totals and constraints stay on the EQD2 row in the course dashboard. Dose and EQD2 rows are always visible. Volumes and source filenames are always visible; there are no display toggles. Row labels and constraint text stay dark; only physical-dose input cells and calculated EQD2 value cells have blue/white backgrounds. The onscreen color legend is omitted. PDF reports retain all details regardless of screen display settings.

Tight row padding reduces scrolling without combining or hiding dose/EQD2 pairs. Scrolling may still be required depending on screen size; column headers remain fixed.

PDFs use a provisional text-based UFHPTI header, the supplied MATLAB application's navy/orange palette, aligned tables and page footers. This is not yet an exact match to an institutional document template; a representative UFHPTI document is needed to finalize the letterhead, typography and footer.

## Prescription and relative DVHs

Both tabs provide prescription dose and fraction controls. Absolute Gy/cGy DVH doses retain their actual values when the prescription changes. Relative dose (%) is converted using the selected Gy/Fx prescription and updates when that prescription changes. Blue dose cells accept either Gy or an explicit percentage such as `90%`; entering Gy replaces the relative link. The prescription EQD2 summary is distinct from structure-specific DVH totals.

The importer supports explicitly labeled Gy, cGy, or % dose axes and cc or % volume axes, with either dose/volume or index/dose/volume columns. Relative volumes require the total structure volume in cc. Thin black gridlines surround every table cell, including calculated white cells.

Date warnings exclude inherited point dates when points are carried from another fraction; directly imported RP/RD dates are still checked against the DVH.
