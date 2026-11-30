"""Calculation and course state ported from the supplied MATLAB dashboard.

No GUI or third-party dependencies. Fractions use zero-based indexes internally.
"""
from copy import deepcopy
from dataclasses import dataclass, field, replace
from pathlib import Path
import math
import os
from datetime import datetime
import re


@dataclass(frozen=True)
class Metric:
    key: str
    label: str
    row: int
    ab: int = 0
    goal: str = ''
    hard: str = ''


# Workbook physical rows; each dose's EQD2 row is the following row.
STRUCTURES = (
    ('GTV_res', 'gtvres', (Metric('volume', 'Volume [cc]', 38), Metric('D98', 'D98 [Gy]', 39, 10, '>95', '>90'))),
    ('CTV_HR', 'ctvhr', (Metric('volume', 'Volume [cc]', 42), Metric('D98', 'D98 [Gy]', 43, 10, '>75', '>75'), Metric('D90', 'D90 [Gy]', 45, 10, '90-95', '>85'), Metric('D50', 'D50 [Gy]', 47, 10))),
    ('CTV_IR', 'ctvir', (Metric('volume', 'Volume [cc]', 50), Metric('D98', 'D98 [Gy]', 51, 10, '>60', '>60'), Metric('D90', 'D90 [Gy]', 53, 10))),
    ('BLADDER', 'bladder', (Metric('volume', 'Volume [cc]', 56), Metric('D0p1', 'D0.1cc [Gy]', 59, 3), Metric('D2', 'D2cc [Gy]', 61, 3, '<80', '<90'))),
    ('RECTUM', 'rectum', (Metric('volume', 'Volume [cc]', 64), Metric('D0p1', 'D0.1cc [Gy]', 67, 3), Metric('D2', 'D2cc [Gy]', 69, 3, '<65', '<75'))),
    ('SIGMOID', 'sigmoid', (Metric('volume', 'Volume [cc]', 72), Metric('D0p1', 'D0.1cc [Gy]', 73, 3), Metric('D2', 'D2cc [Gy]', 75, 3, '<70', '<75'))),
    ('INTESTINES OR BOWEL', 'bowel', (Metric('volume', 'Volume [cc]', 78), Metric('D0p1', 'D0.1cc [Gy]', 79, 3), Metric('D2', 'D2cc [Gy]', 81, 3, '<70', '<75'))),
)
METRICS = {f'{key}_{m.key}': m for _, key, metrics in STRUCTURES for m in metrics}


CYLINDER_STRUCTURES = (('CTV','ctvhr',tuple(replace(m,goal='',hard='') for m in STRUCTURES[1][2])),) + tuple(
    (name,key,tuple(replace(m,goal='',hard='') for m in metrics)) for name,key,metrics in STRUCTURES[3:])


def number(value):
    if value is None or str(value).strip() == '':
        return None
    n = float(value)
    if not math.isfinite(n):
        raise ValueError('Enter a finite number.')
    return float(f'{n:.2f}')


def fmt(value):
    return '' if value is None else f'{value:.1f}'


def eqd2(dose, ab):
    return dose * (1 + dose / ab) / (1 + 2 / ab)


def meets(value, constraint):
    if not constraint:
        return False
    match = re.fullmatch(r'([\d.]+)-([\d.]+)', constraint)
    if match:
        return float(match[1]) <= value <= float(match[2])
    match = re.fullmatch(r'([<>]=?)([\d.]+)', constraint)
    if not match:
        return False
    op, threshold = match[1], float(match[2])
    return {'>': value > threshold, '>=': value >= threshold,
            '<': value < threshold, '<=': value <= threshold}[op]


def status(value, metric):
    if value is None or not (metric.goal or metric.hard):
        return 'neutral'
    value = number(value)  # MATLAB evaluates the displayed total.
    if meets(value, metric.goal):
        return 'pass'
    if meets(value, metric.hard):
        return 'warn'
    return 'fail'


ROI_ALIASES = {
    'gtvres': ('gtvres','resgtv','residualgtv','gtvresidual','residualgrosstumorvolume'),
    'ctvhr': ('ctvhr','hrctv','highriskctv','ctvhighrisk','highriskclinicaltargetvolume'),
    'ctvir': ('ctvir','irctv','intermediateriskctv','ctvintermediaterisk','intermediateriskclinicaltargetvolume'),
    'bladder': ('bladder','urinarybladder'),
    'rectum': ('rectum','rectal'),
    'sigmoid': ('sigmoid','sigmoidcolon','colonsigmoid'),
    'bowel': ('bowel','smallbowel','largebowel','intestine','intestines','smallintestine'),
}


def structure_key(name):
    from difflib import SequenceMatcher
    name = name.strip().casefold()
    name = re.sub(r'(?:fx|fraction|frac|plan)\s*[_ -]*\d+', '', name)
    compact = re.sub('[^a-z0-9]', '', name)
    if 'gtv' in compact:
        return 'gtvres'
    matches = {key for key,aliases in ROI_ALIASES.items()
               if any(alias in compact for alias in aliases)}
    if len(matches)==1: return matches.pop()
    if matches: return None
    # Short target abbreviations differ by one letter (HR/IR); never guess those.
    # Typo matching is restricted to unambiguous organ names of similar length.
    candidates = {}
    tokens = re.findall(r'[a-z]+', name) + [compact]
    for key in ('bladder','rectum','sigmoid','bowel'):
        scores = [SequenceMatcher(None,token,alias).ratio()
                  for token in tokens for alias in ROI_ALIASES[key]
                  if len(token)>=5 and abs(len(token)-len(alias))<=1]
        candidates[key] = max(scores,default=0)
    ranked=sorted(candidates.items(),key=lambda item:item[1],reverse=True)
    if ranked[0][1]>=.82 and ranked[0][1]-ranked[1][1]>=.12: return ranked[0][0]
    return None


def dose_at_volume(rows, target):
    rows = sorted((d, v) for d, v in rows if math.isfinite(d) and math.isfinite(v))
    if not rows:
        return None
    for (d1, v1), (d2, v2) in zip(rows, rows[1:]):
        if min(v1, v2) <= target <= max(v1, v2):
            return d1 if abs(v2-v1) < 2.220446049250313e-16 else d1 + (target-v1)/(v2-v1)*(d2-d1)
    return min(rows, key=lambda pair: abs(pair[1]-target))[0]


class MissingVolumeError(ValueError):
    def __init__(self, names):
        self.names = names
        super().__init__('Relative volume needs an absolute structure volume in cc: '+', '.join(names))


def positive_dose(value):
    dose = number(value)
    if dose is None or dose <= 0:
        raise ValueError('Prescription dose per fraction must be greater than zero.')
    return dose


@dataclass
class DVH:
    patient: str
    patient_id: str
    plan: str
    metrics: dict
    ignored: list
    relative_doses: dict = field(default_factory=dict)
    dose_unit: str = 'Gy'
    volume_unit: str = 'cc'
    curves: dict = field(default_factory=dict)
    source_date: str = ''
    source_text: str = ''
    structure_matches: dict = field(default_factory=dict)
    volumes_cc: dict = field(default_factory=dict)

    def metrics_at_prescription(self, prescription):
        result = self.metrics.copy()
        for key, ratio in self.relative_doses.items():
            result[key] = number(ratio * positive_dose(prescription))
        return result


def file_creation_date(path):
    stat = Path(path).stat()
    timestamp = getattr(stat, 'st_birthtime', None)
    if timestamp is None and os.name == 'nt':
        timestamp = stat.st_ctime  # Creation time on older Windows Python versions.
    return datetime.fromtimestamp(timestamp).date().isoformat() if timestamp is not None else ''


def parse_dvh(path, prescription_gy=None, volumes_cc=None, mode="GYN", structure_matches=None, source_text=None, source_date=None):
    """Read indexed or two-column cumulative DVHs with explicit axis units.

    Percent dose uses the user-selected per-fraction prescription. Percent
    volume requires an explicit cc volume in the ROI metadata or user input.
    Older app-compatible files without a volume-axis header retain cc units.
    """
    if source_text is None:
        raw = Path(path).read_bytes()
        text = raw.decode('utf-16' if raw.startswith((b'\xff\xfe', b'\xfe\xff')) else 'utf-8-sig')
    else:text=source_text
    if structure_matches is not None:
        targets=[v for v in structure_matches.values() if v]
        allowed={key for _,key,_ in (CYLINDER_STRUCTURES if mode=='Cylinder' else STRUCTURES)}
        if len(targets)!=len(set(targets)):raise ValueError('Each worksheet structure can only be assigned once.')
        if any(v not in allowed for v in targets):raise ValueError('Unknown worksheet structure.')
    if not re.search(r'Cumulative mode', text, re.I):
        raise ValueError('This app expects a cumulative DVH export.')
    numeric = r'([-+]?\d*\.?\d+(?:[Ee][-+]?\d+)?)'
    dose_units = set(u.lower() for u in re.findall(r'(?:Absolute\s+|Relative\s+)?Dose\s*(?:-\s*)?\[(cGy|Gy|%)\]', text, re.I))
    if len(dose_units) != 1:
        raise ValueError('Expected one dose axis: Dose [Gy], [cGy], or [%]. Mixed dose columns are not supported.')
    dose_unit = next(iter(dose_units))
    if dose_unit == '%':
        if prescription_gy is None:
            raise ValueError('Relative dose requires a prescription in Gy per fraction.')
        prescription_gy = positive_dose(prescription_gy)
    # A Volume [cc]: metadata value is not a DVH volume-axis declaration.
    axes = '\n'.join(line for line in text.splitlines() if not re.search(r'Volume\s*\[[^]]+\]\s*:', line, re.I))
    volume_units = set(u.lower() for u in re.findall(r'(?:Absolute\s+|Relative\s+)?Volume\s*(?:-\s*)?\[(cc|cm3|cm³|%)\]', axes, re.I))
    volume_units = {'cc' if u != '%' else '%' for u in volume_units}
    if len(volume_units) > 1:
        raise ValueError('Mixed volume axes are not supported in one DVH import.')
    if re.search(r'Relative Volume',axes,re.I) and '%' not in volume_units:
        raise ValueError('Relative volume must explicitly use Volume [%].')
    volume_unit = next(iter(volume_units), 'cc')
    def header(key):
        match = re.search(r'^\s*' + re.escape(key) + r':[ \t]*(.*)$', text, re.M)
        return match[1].strip() if match else ''
    parts = re.split(r'^[ \t]*ROI:[ \t]*(.+?)[ \t]*\r?$', text, flags=re.M | re.I)
    if len(parts) == 1:
        raise ValueError('No ROI sections were found.')
    metrics, ratios, ignored, missing = {}, {}, [], []
    curves = {}
    resolved={}
    known_volumes=dict(volumes_cc or {})
    for name, body in zip(parts[1::2], parts[2::2]):
        name = name.strip()
        key = structure_key(name)
        if mode == 'Cylinder':
            compact=re.sub(r'[^a-z0-9]','',re.sub(r'(?:fx|fraction|frac|plan)\s*[_ -]*\d+','',name.casefold()))
            if compact in ('ctv','clinicaltargetvolume') or key=='ctvhr': key='ctvhr'
            elif key in ('ctvir','gtvres'): key=None
        if structure_matches is not None:key=structure_matches.get(name)
        resolved[name]=None
        rows = [(float(d), float(v)) for d,v in re.findall(r'^[ \t]*(?:\d+[ \t]+)?'+numeric+r'[ \t]+'+numeric+r'[ \t]*\r?$', body, re.M)]
        if not key or not rows:
            ignored.append(name)
            continue
        if any(not math.isfinite(d) or not math.isfinite(v) or d<0 or v<0 for d,v in rows):
            raise ValueError(f'{name}: dose and volume values must be finite and nonnegative.')
        if volume_unit == '%':
            if any(v>100.000001 for _,v in rows):
                raise ValueError(f'{name}: relative volume must be between 0 and 100 percent.')
            supplied = (volumes_cc or {}).get(name)
            meta = re.search(r'(?:ROI\s+|Structure\s+|Total\s+)?Volume\s*\[(?:cc|cm3|cm³)\]\s*:\s*'+numeric,body,re.I)
            if not meta:
                meta = re.search(r'(?:ROI\s+|Structure\s+|Total\s+)?Volume\s*:\s*'+numeric+r'\s*(?:cc|cm3|cm³)\b',body,re.I)
            total = float(supplied) if supplied is not None else (float(meta[1]) if meta else None)
            if total is None:
                missing.append(name)
                continue
            if not math.isfinite(total) or total<=0:
                raise ValueError(f'{name}: structure volume must be a positive number in cc.')
            rows = [(d,v*total/100) for d,v in rows]
        else:
            total = max(v for _,v in rows)
        known_volumes[name]=total
        for prior,target_key in resolved.items():
            if target_key==key:resolved[prior]=None
        resolved[name]=key
        # Calculate relative dose ratios before rounding; repeated changes of
        # prescription always use the original ratios, avoiding scaling drift.
        scale = .01 if dose_unit in ('cgy','%') else 1
        rows = [(d*scale,v) for d,v in rows]
        if total > 0:
            curves[key] = {'name':name, 'rows':sorted(rows), 'total_cc':total, 'relative':dose_unit=='%'}
        for _,structure,definitions in STRUCTURES:
            if structure != key:
                continue
            for m in definitions:
                metric_key = f'{key}_{m.key}'
                if m.key == 'volume':
                    value = total
                else:
                    target = total*float(m.key[1:])/100 if m.ab == 10 else (.1 if m.key == 'D0p1' else 2)
                    value = dose_at_volume(rows,target)
                    if dose_unit == '%':
                        ratios[metric_key] = value
                        value *= prescription_gy
                metrics[metric_key] = number(value)
    if missing:
        raise MissingVolumeError(missing)
    if not metrics and structure_matches is None:
        raise ValueError('No recognized EMBRACE-2 structures with numeric DVH data were found.')
    return DVH(header('Patient'),header('Patient Id'),header('Plan'),metrics,ignored,ratios,dose_unit,volume_unit,curves,
               file_creation_date(path) if source_date is None else source_date,text,resolved,known_volumes)


def identity_equal(label, first, second):
    if label=='Patient':
        return re.sub(r'[^\w]+',' ',first.casefold()).strip()==re.sub(r'[^\w]+',' ',second.casefold()).strip()
    return first.casefold()==second.casefold()


@dataclass
class Course:
    count: int = 4
    mode: str = "GYN"
    prescription_gy: float = 7.0
    dose_per_fx: float = 1.8
    prior_fractions: int = 25
    patient: str = ''
    patient_id: str = ''
    values: list = field(default_factory=lambda: [{} for _ in range(5)])
    files: list = field(default_factory=lambda: ['']*5)
    plans: list = field(default_factory=lambda: ['']*5)
    explicit: list = field(default_factory=lambda: [False]*5)
    modalities: list = field(default_factory=lambda: ['MRI + CT']*5)
    dvhs: list = field(default_factory=lambda: [None]*5)
    current_fraction: int | None = None
    attachments: list = field(default_factory=lambda: [[] for _ in range(5)])
    report_order: list = field(default_factory=lambda: [[] for _ in range(5)])
    report_hidden: list = field(default_factory=lambda: [[] for _ in range(5)])
    dvh_sources: list = field(default_factory=lambda: [None]*5)
    rd_dates: list = field(default_factory=lambda: ['']*5)
    date_acknowledgments: list = field(default_factory=lambda: ['']*5)
    screenshots: list = field(default_factory=lambda: [None]*5)
    fx_dates: list = field(default_factory=lambda: ['']*5)
    fx_date_edited: list = field(default_factory=lambda: [False]*5)
    ct_dates: list = field(default_factory=lambda: ['']*5)
    rp_names: list = field(default_factory=lambda: ['']*5)
    rp_dates: list = field(default_factory=lambda: ['']*5)
    point_doses: list = field(default_factory=lambda: [{} for _ in range(5)])
    point_records: list = field(default_factory=lambda: [[] for _ in range(5)])
    point_source_dates: list = field(default_factory=lambda: ['']*5)
    point_explicit: list = field(default_factory=lambda: [False]*5)
    point_sources: list = field(default_factory=lambda: [None]*5)
    relative_doses: list = field(default_factory=lambda: [{} for _ in range(5)])

    def rematch_structures(self, fx, matches, volumes_cc=None):
        if not 0<=fx<self.count or self.dvhs[fx] is None:
            raise ValueError('Load this fraction’s DVH before reviewing structures.')
        old=self.dvhs[fx]
        parsed=parse_dvh(None,self.prescription_gy,{**old.volumes_cc,**(volumes_cc or {})},self.mode,
                         structure_matches=matches,source_text=old.source_text,source_date=old.source_date)
        for dest in range(fx,self.count):
            if dest==fx or self.dvh_sources[dest]==fx:
                for key in old.metrics:
                    self.values[dest].pop(key,None)
                    self.relative_doses[dest].pop(key,None)
                self.values[dest].update(parsed.metrics)
                self.relative_doses[dest].update(parsed.relative_doses)
        self.dvhs[fx]=parsed
        return parsed

    def effective_dvh(self, fx):
        """Resolve the imported curves for an explicit or carried fraction."""
        if not 0 <= fx < self.count:return None
        if self.dvhs[fx] is not None:return self.dvhs[fx]
        source=self.dvh_sources[fx]
        return self.dvhs[source] if source is not None else None

    def select_fraction(self, fx):
        if type(fx) is not int or not 0 <= fx < self.count:
            raise ValueError('Choose an active fraction.')
        self.current_fraction=fx

    def date_mismatches(self, fx):
        # Compare imported source dates, never the editable treatment date.
        dvh=self.effective_dvh(fx)
        if dvh is None or not dvh.source_date:return []
        rd_date=self.rd_dates[fx] or (self.point_source_dates[fx] if self.point_records[fx] else '')
        source=self.point_sources[fx]
        rd_label=f'RD point source date (Fx {source+1})' if not self.rd_dates[fx] and source is not None and source!=fx else 'RD date'
        return [f'{label}: {date} (DVH: {dvh.source_date})'
                for label,date in (('RP date',self.rp_dates[fx]),(rd_label,rd_date))
                if date and date!=dvh.source_date]

    def all_attachments(self, fx):
        legacy=[{'id':f'legacy-screenshot-{i}','name':f'Screenshot {i+1}.png','kind':'image','data':data}
                for i,data in enumerate(self.screenshot_images(fx))]
        return legacy+list(self.attachments[fx])

    def set_fx_date(self, fx, value):
        if not 0 <= fx < self.count:raise ValueError('Inactive fraction.')
        value=value.strip()
        if value:
            try:
                parsed=datetime.strptime(value,'%Y-%m-%d').date().isoformat()
            except ValueError:
                raise ValueError(f'Fx {fx+1}: enter the date as YYYY-MM-DD.') from None
            if parsed!=value:raise ValueError(f'Fx {fx+1}: enter the date as YYYY-MM-DD.')
        self.fx_dates[fx]=value
        self.fx_date_edited[fx]=True

    def set_points(self, fx, records, source_date):
        """Import/review points and carry into later fractions without their own points."""
        if not 0 <= fx < self.count:raise ValueError('Inactive fraction.')
        self.point_explicit[fx]=True
        for dest in range(fx,self.count):
            if dest==fx or not self.point_explicit[dest]:
                self.point_records[dest]=deepcopy(records)
                self.point_doses[dest]={p['target']:p['dose'] for p in records if p['target']}
                self.point_source_dates[dest]=source_date
                self.point_sources[dest]=fx

    def clear_points(self, fx):
        for dest in range(5):
            if dest==fx or (self.point_sources[dest]==fx and not self.point_explicit[dest]):
                self.point_doses[dest]={}
                self.point_records[dest]=[]
                self.point_source_dates[dest]=''
                self.point_sources[dest]=None
                self.point_explicit[dest]=False

    def screenshot_images(self, fx):
        """Return all attached images, including legacy single-image values."""
        value=self.screenshots[fx]
        return list(value) if isinstance(value,list) else ([value] if value else [])

    def set_report_details(self, dates, doses):
        from datetime import date
        clean_dates=[];clean_doses=[]
        for fx in range(self.count):
            value=dates[fx].strip()
            if value and date.fromisoformat(value).isoformat()!=value:
                raise ValueError(f'Fx {fx+1}: use YYYY-MM-DD for the CT date.')
            clean_dates.append(value)
            points={}
            from embrace_points import POINTS
            for key,_,_,_ in POINTS:
                raw=doses[fx].get(key)
                value=None if raw is None or str(raw).strip()=='' else float(raw)
                if value is not None and not math.isfinite(value): raise ValueError('Point doses must be finite.')
                if value is not None and value<0: raise ValueError('Point doses must be nonnegative Gy.')
                points[key]=value
            clean_doses.append(points)
        self.ct_dates[:self.count]=clean_dates
        for fx,points in enumerate(clean_doses):
            if any(value!=self.point_doses[fx].get(key) for key,value in points.items()):
                self.point_explicit[fx]=True
                self.point_sources[fx]=fx
        self.point_doses[:self.count]=clean_doses

    @classmethod
    def for_mode(cls, mode):
        if mode not in ('GYN','Cylinder'): raise ValueError('Choose GYN or Cylinder.')
        return cls(mode=mode,count=3 if mode=='Cylinder' else 4,
                   prior_fractions=0 if mode=='Cylinder' else 25,
                   dose_per_fx=0 if mode=='Cylinder' else 1.8)

    @property
    def structures(self): return CYLINDER_STRUCTURES if self.mode=='Cylinder' else STRUCTURES

    @property
    def title(self): return 'PORTEC-4 EQD2' if self.mode=='Cylinder' else 'EMBRACE-2'

    @property
    def sections(self):
        return (('TARGETS',self.structures[:1] if self.mode=='Cylinder' else self.structures[:3]),
                ('ORGANS AT RISK',self.structures[1:] if self.mode=='Cylinder' else self.structures[3:]))

    def set_prescription(self, dose):
        dose = positive_dose(dose)
        self.prescription_gy = dose
        for fx in range(5):
            for key,ratio in self.relative_doses[fx].items():
                self.values[fx][key] = number(ratio*dose)

    def prescription_eqd2(self, ab=10):
        return self.count * eqd2(self.prescription_gy,ab)

    def baseline(self, ab):
        return 0 if self.mode=='Cylinder' else self.prior_fractions * eqd2(self.dose_per_fx, ab)

    def total(self, key):
        doses = [v[key] for v in self.values[:self.count] if v.get(key) is not None]
        return sum(eqd2(d, METRICS[key].ab) for d in doses) + self.baseline(METRICS[key].ab) if doses else None

    def edit(self, fx, key, value):
        if not 0 <= fx < self.count or key not in METRICS:
            raise ValueError('This cell is not editable.')
        if isinstance(value,str) and value.strip().endswith('%'):
            ratio = float(value.strip()[:-1])/100
            if not math.isfinite(ratio) or ratio < 0 or not METRICS[key].ab:
                raise ValueError('Enter a nonnegative dose percentage.')
            self.values[fx][key] = number(ratio*self.prescription_gy)
            self.relative_doses[fx][key] = ratio
        else:
            dose = number(value)
            if dose is not None and dose<0:
                raise ValueError('Dose must be nonnegative.')
            self.values[fx][key] = dose
            self.relative_doses[fx].pop(key,None)

    def set_prior(self, dose, count):
        d, n = float(dose), float(count)
        if not math.isfinite(d) or not math.isfinite(n) or min(d, n) < 0:
            raise ValueError('Prior radiation values must be finite and nonnegative.')
        self.dose_per_fx, self.prior_fractions = number(d), math.floor(n+.5)

    def copy(self, src, dest):
        if not self.fx_date_edited[dest]:self.fx_dates[dest]=self.fx_dates[src]
        self.dvh_sources[dest] = self.dvh_sources[src] if self.dvh_sources[src] is not None else src
        self.values[dest] = self.values[src].copy()
        self.relative_doses[dest] = self.relative_doses[src].copy()
        self.plans[dest] = self.plans[src]
        self.files[dest] = re.sub(r' \(carried from Fx\d+\)$', '', self.files[src]) + f' (carried from Fx{src+1})'

    def set_count(self, count):
        if count not in (3, 4, 5):
            raise ValueError('Choose 3, 4, or 5 fractions.')
        old = self.count
        if count < old:
            for fx in range(count, 5):
                self.values[fx] = {}
                self.relative_doses[fx] = {}
                self.files[fx] = self.plans[fx] = ''
                self.explicit[fx] = False
                self.modalities[fx] = 'MRI + CT'
                self.dvhs[fx] = None
                self.dvh_sources[fx] = None
                self.attachments[fx] = []
                self.report_order[fx] = [];self.report_hidden[fx] = []
                self.rd_dates[fx] = self.date_acknowledgments[fx] = ""
                self.screenshots[fx] = None
                self.fx_dates[fx] = ''
                self.fx_date_edited[fx] = False
                self.ct_dates[fx] = ''
                self.rp_names[fx] = self.rp_dates[fx] = ''
                self.point_doses[fx] = {}
                self.point_records[fx] = []
                self.point_source_dates[fx] = ''
                self.point_explicit[fx] = False
                self.point_sources[fx] = None
        elif count > old:
            sources = [i for i in range(old) if self.explicit[i]]
            if sources:
                for fx in range(old, count):
                    self.copy(sources[-1], fx)
            point_sources=[i for i in range(old) if self.point_explicit[i]]
            if point_sources:
                src=point_sources[-1]
                for dest in range(old,count):
                    self.point_doses[dest]=deepcopy(self.point_doses[src])
                    self.point_records[dest]=deepcopy(self.point_records[src])
                    self.point_source_dates[dest]=self.point_source_dates[src]
                    self.point_sources[dest]=src
        self.count = count
        if self.current_fraction is not None and self.current_fraction>=count:self.current_fraction=None

    def load(self, fx, path, volumes_cc=None):
        if not 0 <= fx < self.count:
            raise ValueError('Inactive fraction.')
        parsed = parse_dvh(path,self.prescription_gy,volumes_cc,mode=self.mode)
        # Validate both fields before changing any state.
        for label, current, new in [('Patient', self.patient, parsed.patient), ('Patient ID', self.patient_id, parsed.patient_id)]:
            if current and new and not identity_equal(label,current,new):
                raise ValueError(f'{label} mismatch: loaded {new}; dashboard {current}.')
        self.patient = self.patient or parsed.patient
        self.patient_id = self.patient_id or parsed.patient_id
        self.explicit[fx] = True
        self.dvhs[fx] = parsed
        # DVH replacement does not erase separately imported DICOMs or attachments.
        for dest in range(fx, self.count):
            if dest == fx or not self.explicit[dest]:
                self.dvh_sources[dest]=fx
                # MATLAB preserves existing metrics absent from the new file.
                if not self.fx_date_edited[dest]:self.fx_dates[dest]=parsed.source_date or ''
                self.values[dest].update(parsed.metrics)
                for key in parsed.metrics:
                    self.relative_doses[dest].pop(key,None)
                self.relative_doses[dest].update(parsed.relative_doses)
                self.plans[dest] = parsed.plan
                self.files[dest] = Path(path).name + (f' (carried from Fx{fx+1})' if dest != fx else '')
        return parsed


@dataclass
class PlanComparison:
    """Four independent single-DVH scenarios using the course's prior RT and N."""
    plans: list = field(default_factory=lambda: [None]*4)
    files: list = field(default_factory=lambda: ['']*4)

    def load(self, slot, path, course, volumes_cc=None):
        if not 0 <= slot < 4:
            raise ValueError('Choose plan 1 through 4.')
        parsed = parse_dvh(path,course.prescription_gy,volumes_cc,mode=course.mode)
        others = [plan for i, plan in enumerate(self.plans) if plan is not None and i != slot]
        references = [(course.patient, course.patient_id)] + [(p.patient, p.patient_id) for p in others]
        for patient, patient_id in references:
            for label, current, new in [('Patient', patient, parsed.patient), ('Patient ID', patient_id, parsed.patient_id)]:
                if current and new and not identity_equal(label,current,new):
                    raise ValueError(f'{label} mismatch: loaded {new}; comparison {current}.')
        self.plans[slot] = parsed
        self.files[slot] = Path(path).name
        return parsed

    def rematch_structures(self, slot, matches, course, volumes_cc=None):
        old=self.plans[slot]
        if old is None:raise ValueError('Load a comparison DVH first.')
        parsed=parse_dvh(None,course.prescription_gy,{**old.volumes_cc,**(volumes_cc or {})},course.mode,
                         structure_matches=matches,source_text=old.source_text,source_date=old.source_date)
        self.plans[slot]=parsed
        return parsed

    def scenario(self, slot, course):
        parsed = self.plans[slot]
        if parsed is None:
            return None
        scenario = Course(mode=course.mode,count=course.count, prescription_gy=course.prescription_gy, dose_per_fx=course.dose_per_fx,
                          prior_fractions=course.prior_fractions,
                          patient=parsed.patient, patient_id=parsed.patient_id)
        for fx in range(course.count):
            scenario.values[fx] = parsed.metrics_at_prescription(course.prescription_gy)
            scenario.relative_doses[fx] = parsed.relative_doses.copy()
            scenario.plans[fx] = parsed.plan
            scenario.files[fx] = self.files[slot] + ' (repeated scenario)'
        return scenario

    def clear(self, slot):
        self.plans[slot] = None
        self.files[slot] = ''


def best_metric_slots(values, metric):
    """Compare defined constraints only; all preferred-goal matches tie.

    None means no comparison (missing values, fewer than two plans or no rule).
    This is a per-metric constraint comparison, not an overall plan ranking.
    """
    if len(values) < 2 or any(v is None for v in values.values()):
        return None
    rule = metric.goal or metric.hard
    if not rule:
        return None
    def distance(value):
        interval = re.fullmatch(r'([\d.]+)-([\d.]+)', rule)
        if interval:
            low, high = map(float, interval.groups())
            return max(low-value, 0, value-high)
        threshold = float(re.search(r'[\d.]+', rule)[0])
        return max(threshold-value, 0) if rule.startswith('>') else max(value-threshold, 0)
    scores = {slot: (0 if meets(number(value),rule) else 1, distance(number(value)))
              for slot,value in values.items()}
    best = min(scores.values())
    return [slot for slot,score in scores.items() if score == best]
