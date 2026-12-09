"""Scalar clearcoat payload and WGSL layer; no additional GPU bindings.
Uses the two unused material uniform lanes; texture maps remain unsupported.
"""
import numpy as np
from clearcoat import validate


def scalar_uniform(uniform, factor, roughness):
    validate(factor,roughness)
    q=np.asarray(uniform)
    if q.shape!=(8,) or q.dtype!=np.float32 or not np.isfinite(q).all() or np.any(q[5:]!=0):
        raise ValueError('invalid base material uniform')
    q=q.copy()
    if factor:
        q[5:7]=factor,roughness
    return q


CLEARCOAT_WGSL = """
fn scalar_clearcoat(base:vec3<f32>, n:vec3<f32>, v:vec3<f32>, l:vec3<f32>, hv:vec3<f32>, strength:f32, roughness:f32, visibility:f32, ao:f32)->vec3<f32>{
 let nl=clamp(dot(n,l),0.0,1.0);let nv=clamp(dot(n,v),0.0,1.0);let nh=clamp(dot(n,hv),0.0,1.0);
 let r=clamp(roughness,0.04,1.0);let a2=pow(r,4.0);
 let d=a2/(3.14159265*max(pow(nh*nh*(a2-1.0)+1.0,2.0),0.0000000001));
 let k=pow(r+1.0,2.0)/8.0;
 let g=nl/max(nl*(1.0-k)+k,0.000000000001)*nv/max(nv*(1.0-k)+k,0.000000000001);
 let lobe=d*g/max(4.0*nl*nv,0.00000001)*nl*visibility*2.5;
 let weight=strength*(0.04+0.96*pow(1.0-nv,5.0));
 let coat=vec3<f32>(lobe)+reflection_env(2.0*nv*n-v,r)*ao;
 return base*(1.0-weight)+coat*weight;
}
"""


def extend_shader(source):
    """Derive the candidate only on explicit opt-in; guard against shader drift."""
    anchors = (
        ('n*=sign;\n   if abs(i.tangent.w)', 'n*=sign;\n   let coat_normal=n;\n   if abs(i.tangent.w)'),
        ('   rgb=((diffuse+spec)*nl*visibility*2.5+0.12*base*(1.0-0.65*metal)*ao+emission+ibl)*i.factors.w;',
         '   let base_lit=(diffuse+spec)*nl*visibility*2.5+0.12*base*(1.0-0.65*metal)*ao+emission+ibl;\n'
         '   rgb=base_lit*i.factors.w;\n'
         '   if material_specular.flags.y>0.0 {\n'
         '      rgb=scalar_clearcoat(base_lit,coat_normal,v,l,h,material_specular.flags.y,material_specular.flags.z,visibility,ao)*i.factors.w;\n'
         '   }'),
    )
    if not isinstance(source,str) or 'fn scalar_clearcoat(' in source:
        raise ValueError('invalid baseline shader')
    for old,new in anchors:
        if source.count(old)!=1:
            raise ValueError('baseline shader changed; review scalar clearcoat patch')
        source=source.replace(old,new,1)
    return source+CLEARCOAT_WGSL
