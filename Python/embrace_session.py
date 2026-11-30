"""Portable patient sessions: versioned JSON, embedded data, and atomic saves."""
import base64
from dataclasses import fields
import json
import math
import os
from pathlib import Path
import re
import tempfile
from embrace_core import Course, DVH, PlanComparison

VERSION=1
TYPES={cls.__name__:cls for cls in (Course,DVH,PlanComparison)}
MAX_BYTES=250*1024*1024


def encode(value):
    if type(value) in TYPES.values():
        return {'type':type(value).__name__,'fields':{f.name:encode(getattr(value,f.name)) for f in fields(value)}}
    if isinstance(value,bytes):return {'type':'bytes','base64':base64.b64encode(value).decode('ascii')}
    if isinstance(value,(list,tuple)):return [encode(v) for v in value]
    if isinstance(value,dict):return {str(k):encode(v) for k,v in value.items()}
    if value is None or isinstance(value,(str,int,bool)):return value
    if isinstance(value,float) and math.isfinite(value):return value
    raise ValueError('Unsupported or nonfinite session value.')


def decode(value):
    if isinstance(value,list):return [decode(v) for v in value]
    if not isinstance(value,dict):return value
    if value.get('type')=='bytes' and set(value)=={'type','base64'}:
        return base64.b64decode(value['base64'],validate=True)
    if value.get('type') in TYPES and set(value)=={'type','fields'}:
        cls=TYPES[value['type']]
        data=value['fields']
        if not isinstance(data,dict) or set(data)-{f.name for f in fields(cls)}:
            raise ValueError('Unsupported session fields.')
        return cls(**{k:decode(v) for k,v in data.items()})
    return {k:decode(v) for k,v in value.items()}


def validate_dvh(parsed):
    if parsed is None:return
    if not isinstance(parsed,DVH):raise ValueError('Invalid DVH data.')
    for name in ('patient','patient_id','plan','dose_unit','volume_unit','source_date','source_text'):
        if not isinstance(getattr(parsed,name),str):raise ValueError('Invalid DVH text field.')
    for mapping in (parsed.metrics,parsed.relative_doses,parsed.volumes_cc):
        if not isinstance(mapping,dict) or any(not isinstance(key,str) or (value is not None and (type(value) not in (int,float) or not math.isfinite(value) or value<0)) for key,value in mapping.items()):raise ValueError('Invalid DVH numeric data.')
    if not isinstance(parsed.ignored,list) or not isinstance(parsed.structure_matches,dict) or not isinstance(parsed.curves,dict):raise ValueError('Invalid DVH structures.')
    for curve in parsed.curves.values():
        if not isinstance(curve,dict) or not isinstance(curve.get('name'),str) or not isinstance(curve.get('rows'),list):raise ValueError('Invalid DVH curve.')
        if type(curve.get('total_cc')) not in (int,float) or not math.isfinite(curve['total_cc']) or curve['total_cc']<=0:raise ValueError('Invalid DVH volume.')
        for row in curve['rows']:
            if not isinstance(row,(list,tuple)) or len(row)!=2 or any(type(v) not in (int,float) or not math.isfinite(v) for v in row):raise ValueError('Invalid DVH curve values.')


def validate(payload):
    if not isinstance(payload,dict) or payload.get('active_mode') not in ('GYN','Cylinder'):
        raise ValueError('Invalid session mode.')
    courses=payload.get('courses')
    if not isinstance(courses,dict) or payload['active_mode'] not in courses:raise ValueError('Missing session course.')
    for mode,c in courses.items():
        if not isinstance(c,Course) or c.mode!=mode or mode not in ('GYN','Cylinder'):raise ValueError('Invalid course.')
        if type(c.count) is not int or c.count not in (3,4,5):raise ValueError('Invalid fraction count.')
        if not all(isinstance(v,str) for v in (c.patient,c.patient_id)):raise ValueError('Invalid patient identity.')
        for value in (c.prescription_gy,c.dose_per_fx,c.prior_fractions):
            if type(value) not in (int,float) or not math.isfinite(value) or value<0:raise ValueError('Invalid course dose or fraction count.')
        if c.prescription_gy<=0 or type(c.prior_fractions) is not int:raise ValueError('Invalid course prescription.')
        if c.current_fraction is not None:c.select_fraction(c.current_fraction)
        for f in fields(c):
            value=getattr(c,f.name)
            if f.name in ('values','files','plans','explicit','modalities','dvhs','screenshots','attachments',
                          'report_order','report_hidden','dvh_sources','fx_dates','fx_date_edited','ct_dates','rp_names','rp_dates','rd_dates',
                          'date_acknowledgments','point_doses','point_records','point_source_dates',
                          'point_explicit','point_sources','relative_doses'):
                if not isinstance(value,list) or len(value)!=5:raise ValueError('Invalid fraction data.')
        for name in ('files','plans','modalities','fx_dates','ct_dates','rp_names','rp_dates','rd_dates','date_acknowledgments','point_source_dates'):
            if any(not isinstance(v,str) for v in getattr(c,name)):raise ValueError('Invalid text field.')
        for name in ('explicit','fx_date_edited','point_explicit'):
            if any(type(v) is not bool for v in getattr(c,name)):raise ValueError('Invalid import flags.')
        for values in c.values+c.point_doses+c.relative_doses:
            if not isinstance(values,dict) or any(not isinstance(k,str) or (v is not None and (type(v) not in (int,float) or not math.isfinite(v) or v<0)) for k,v in values.items()):raise ValueError('Invalid dose values.')
        from embrace_points import REFERENCE_KEYS
        for records in c.point_records:
            if not isinstance(records,list):raise ValueError('Invalid point records.')
            for point in records:
                if not isinstance(point,dict) or any(not isinstance(point.get(k),str) for k in ('group','name')):raise ValueError('Invalid point record.')
                if point.get('target') is not None and point['target'] not in REFERENCE_KEYS:raise ValueError('Invalid point destination.')
                dose=point.get('dose')
                if type(dose) not in (int,float) or not math.isfinite(dose) or dose<0:raise ValueError('Invalid point dose.')
        for source in c.dvh_sources+c.point_sources:
            if source is not None and (type(source) is not int or not 0<=source<5):raise ValueError('Invalid carry source.')
        for parsed in c.dvhs:validate_dvh(parsed)
        for batch in c.report_order+c.report_hidden:
            if not isinstance(batch,list) or any(not isinstance(v,str) for v in batch) or len(set(batch))!=len(batch):raise ValueError('Invalid report order.')
        for batch in c.attachments:
            if not isinstance(batch,list):raise ValueError('Invalid attachments.')
            for a in batch:
                if not isinstance(a,dict) or not isinstance(a.get('name'),str) or a.get('kind') not in ('image','pdf') or not isinstance(a.get('data'),bytes):
                    raise ValueError('Invalid attachment.')
    if type(payload.get('active_tab',0)) is not int or payload.get('active_tab',0) not in (0,1,2):raise ValueError('Invalid active tab.')
    patient_ids={c.patient_id.casefold() for c in courses.values() if c.patient_id}
    if len(patient_ids)>1:raise ValueError('A patient session cannot contain courses for different patient IDs. Start a new session for a different patient.')
    comparisons=payload.get('comparisons',{})
    if not isinstance(comparisons,dict):raise ValueError('Invalid comparison data.')
    for mode,state in comparisons.items():
        if mode not in courses or not isinstance(state,list) or len(state)!=3:raise ValueError('Invalid comparison state.')
        model,count,rx=state
        if not isinstance(model,PlanComparison) or len(model.plans)!=4 or len(model.files)!=4:raise ValueError('Invalid comparison plans.')
        if count not in ('3 Fx','4 Fx','5 Fx') or type(rx) not in (float,int) or not math.isfinite(rx) or rx<=0:raise ValueError('Invalid comparison prescription.')
        for parsed in model.plans:validate_dvh(parsed)
        patient_ids.update(p.patient_id.casefold() for p in model.plans if p is not None and p.patient_id)
    if len(patient_ids)>1:raise ValueError('Comparison plans and courses must belong to the same patient.')
    return payload


def patient_filename(course):
    identity=course.patient_id or course.patient
    if not identity:raise ValueError('Load patient data before saving a patient session.')
    slug=re.sub(r'[^\w.-]+','_',identity).strip('._')[:80] or 'patient'
    return f'{slug}_EMBRACE.session.json'


def save_session(path,payload):
    validate(decode(encode(payload)))
    content=json.dumps({'format':'EMBRACE session','version':VERSION,'session':encode(payload)},allow_nan=False).encode('utf-8')
    if len(content)>MAX_BYTES:raise ValueError('Session exceeds the 250 MB limit.')
    path=Path(path)
    fd,tmp=tempfile.mkstemp(prefix='.embrace-',suffix='.tmp',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as stream:
            stream.write(content);stream.flush();os.fsync(stream.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)


def load_session(path):
    path=Path(path)
    if path.stat().st_size>MAX_BYTES:raise ValueError('Session exceeds the 250 MB limit.')
    def invalid_constant(value):raise ValueError('Nonfinite value in session.')
    try:
        document=json.loads(path.read_text(encoding='utf-8'),parse_constant=invalid_constant)
        if document.get('format')!='EMBRACE session' or document.get('version')!=VERSION:
            raise ValueError('Unsupported session format or version.')
        return validate(decode(document['session']))
    except (KeyError,TypeError,AttributeError,UnicodeError) as error:
        raise ValueError('Invalid session file.') from error
