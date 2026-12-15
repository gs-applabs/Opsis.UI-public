"""Bounded continuous liquid inflow/outflow contract, shared by Mantaflow hosts."""
import math


def validate_box(b):
    if not isinstance(b,dict) or set(b)!={'center','size'}:raise ValueError('invalid box')
    for key in ('center','size'):
        v=b[key]
        if not isinstance(v,list) or len(v)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) for x in v):raise ValueError('invalid box vector')
    if any(s<=.1 or abs(c)+s/2>=1.95 for c,s in zip(b['center'],b['size'])):raise ValueError('box outside domain')


def intersects(a,b):
    return all(abs(x-y)<(s+t)/2 for x,y,s,t in zip(a['center'],b['center'],a['size'],b['size']))


def validate_liquid_flow(doc):
    if 'liquid_flow' not in doc:return None
    f=doc['liquid_flow']
    if doc['kind']!='liquid' or not isinstance(f,dict) or set(f)!={'velocity','drains'}:
        raise ValueError('continuous flow is liquid-only and requires velocity and drains')
    v=f['velocity'];drains=f['drains']
    if not isinstance(v,list) or len(v)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) for x in v) or math.hypot(*v)>10:
        raise ValueError('invalid inflow velocity')
    if not isinstance(drains,list) or not 1<=len(drains)<=4:raise ValueError('one to four outflow boxes required')
    for b in [doc['source'],*drains]:
        validate_box(b)
        if min(b['size'])<4/doc['resolution']:raise ValueError('flow box thinner than one domain cell')
    for i,b in enumerate(drains):
        if intersects(b,doc['source']) or any(intersects(b,a) for a in drains[:i]):raise ValueError('overlapping inlet and outflow boxes')
    if doc['obstacle'] is not None and any(intersects(doc['obstacle'],b) for b in [doc['source'],*drains]):
        raise ValueError('flow box intersects obstacle')
    return f


def verify_liquid_flow_evidence(doc,info):
    f=validate_liquid_flow(doc)
    if f is None:return
    actual=info.get('liquidFlow')
    if not isinstance(actual,dict) or actual.get('behavior')!='INFLOW' or actual.get('useInitialVelocity') is not True or actual.get('sourceEnabled') is not True:
        raise ValueError('missing native continuous-flow settings evidence')
    v=actual.get('velocity')
    if not isinstance(v,list) or len(v)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) or not math.isclose(x,y,abs_tol=1e-6,rel_tol=1e-6) for x,y in zip(v,f['velocity'])):
        raise ValueError('native inflow velocity mismatch')
    drains=actual.get('drains')
    if not isinstance(drains,list) or len(drains)!=len(f['drains']) or any(not isinstance(d,dict) or d.get('behavior')!='OUTFLOW' or d.get('enabled') is not True for d in drains):
        raise ValueError('native outflow settings mismatch')
