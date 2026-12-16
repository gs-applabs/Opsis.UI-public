"""Opt-in spatial clearcoat payload for the existing Vulkan composite pipeline.
Reuse base UVs or pack eleven independent transformed pairs for the extended path.
"""
import numpy as np
from clearcoat import validate
from vulkan_clearcoat import scalar_uniform, extend_shader

COAT_SLOTS = ('clearcoat_texture','clearcoat_roughness_texture','clearcoat_normal_texture')
COAT_DEFAULTS = ((1,1,1),(1,1,1),(.5,.5,1))


def spatial_factors(material):
    validate(material.clearcoat_factor,material.clearcoat_roughness)
    return material.clearcoat_factor, material.clearcoat_roughness


def assign_uvs(base_coords, used, coat_coords, *, extended=False):
    """Reuse exact UVs or fill unused slots; optionally allocate three coat-only pairs."""
    if len(base_coords)!=8 or len(used)!=8 or len(coat_coords)!=3:
        raise ValueError('invalid spatial coat UV layout')
    if type(extended) is not bool:raise ValueError('invalid extended UV selection')
    coords=list(base_coords)
    occupied=list(used)
    if extended:
        coords.extend(np.zeros_like(coords[0]) for _ in range(3));occupied.extend([False]*3)
    limit=len(coords)
    result=[]
    for q in coat_coords:
        if q is None:
            result.append(-1)
            continue
        if q.shape!=coords[0].shape or not np.isfinite(q).all():
            raise ValueError('invalid spatial coat coordinates')
        match=next((i for i in range(limit) if occupied[i] and np.array_equal(coords[i],q)),None)
        if match is None:
            match=next((i for i in range(limit) if not occupied[i]),None)
            if match is None:
                raise ValueError('spatial clearcoat exceeds eight distinct interpolated UV pairs')
            coords[match]=q
            occupied[match]=True
        result.append(match)
    return coords,result


def spatial_uniform(base, factor, roughness, slots, normal_scale, imported, base_imported=False, *, extended=False):
    if type(extended) is not bool:raise ValueError('invalid extended UV selection')
    limit=11 if extended else 8
    if (len(slots)!=3 or any(type(i) is not int or not -1<=i<limit for i in slots)
        or type(imported) is not bool or type(base_imported) is not bool or not np.isfinite(normal_scale)
        or abs(normal_scale)>np.finfo(np.float32).max or (imported and slots[2]<0)):
        raise ValueError('invalid spatial clearcoat payload')
    uniform=scalar_uniform(base,factor,roughness)
    uniform[7]=float(imported)+2.*float(base_imported)
    return np.concatenate([uniform,np.array([*slots,normal_scale],np.float32)])


def extend_spatial_shader(source):
    source=extend_shader(source)
    def replace_once(old,new):
        nonlocal source
        if source.count(old)!=1:
            raise ValueError('baseline shader changed; review spatial clearcoat patch')
        source=source.replace(old,new,1)
    replace_once('struct MaterialSpecular {raw:vec4<f32>,flags:vec4<f32>};',
        'struct MaterialSpecular {raw:vec4<f32>,flags:vec4<f32>,coat_uv_slots:vec4<f32>};')
    replace_once('@group(1) @binding(0) var shadow_map: texture_depth_2d;', '''@group(0) @binding(18) var coat_strength_tex:texture_2d<f32>;
@group(0) @binding(19) var coat_strength_smp:sampler;
@group(0) @binding(20) var coat_rough_tex:texture_2d<f32>;
@group(0) @binding(21) var coat_rough_smp:sampler;
@group(0) @binding(22) var coat_normal_tex:texture_2d<f32>;
@group(0) @binding(23) var coat_normal_smp:sampler;
@group(1) @binding(0) var shadow_map: texture_depth_2d;''')
    replace_once('fn shade(i:Out)->Targets {', '''fn coat_uv(i:Out,slot:f32)->vec2<f32>{
 switch i32(slot) {
  case 0: {return i.uv;}
  case 1: {return i.uv_mr;}
  case 2: {return i.uv_normal;}
  case 3: {return i.uv_occlusion;}
  case 4: {return i.uv_emissive;}
  case 5: {return i.uv_alpha;}
  case 6: {return i.specular_uv.xy;}
  case 7: {return i.specular_uv.zw;}
  default: {return vec2<f32>(0.0);}
 }
}
fn shade(i:Out)->Targets {
 let coat_strength=material_specular.flags.y*textureSample(coat_strength_tex,coat_strength_smp,coat_uv(i,material_specular.coat_uv_slots.x)).r;
 let coat_roughness=material_specular.flags.z*textureSample(coat_rough_tex,coat_rough_smp,coat_uv(i,material_specular.coat_uv_slots.y)).g;
 let cuv=coat_uv(i,material_specular.coat_uv_slots.z);
 let coat_mapped=textureSample(coat_normal_tex,coat_normal_smp,cuv).rgb*2.0-vec3<f32>(1.0);
 let cux=dpdx(cuv);let cuy=dpdy(cuv);let cdet=cux.x*cuy.y-cux.y*cuy.x;''')
    replace_once('   let coat_normal=n;', '''   var coat_normal=n;
   if material_specular.coat_uv_slots.z>=0.0 {
      var ct=vec3<f32>(0.0);var cb=vec3<f32>(0.0);
      if (material_specular.flags.w==1.0 || material_specular.flags.w==3.0) && abs(i.tangent.w)>0.5 {
        ct=safe_unit(i.tangent.xyz-n*dot(n,i.tangent.xyz));
        cb=safe_unit(cross(n,ct))*select(-1.0,1.0,i.tangent.w>0.0)*sign;
      } else if abs(cdet)>0.00000001 {
        let raw_t=(px*cuy.y-py*cux.y)/cdet;
        let raw_b=(py*cux.x-px*cuy.x)/cdet;
        ct=safe_unit(raw_t-n*dot(n,raw_t));
        cb=safe_unit(cross(n,ct));
        if dot(cb,raw_b)<0.0 {cb=-cb;}
      }
      if length(ct)>0.5 && length(cb)>0.5 {
         let scale=material_specular.coat_uv_slots.w;
         coat_normal=safe_unit(ct*coat_mapped.x*scale+cb*coat_mapped.y*scale+n*coat_mapped.z);
      }
   }''')
    replace_once('if abs(i.tangent.w)>0.5 && i.extra.z!=0.0 {','if material_specular.flags.w>=2.0 && abs(i.tangent.w)>0.5 && i.extra.z!=0.0 {')
    replace_once('if material_specular.flags.y>0.0 {','if coat_strength>0.0 {')
    replace_once('scalar_clearcoat(base_lit,coat_normal,v,l,h,material_specular.flags.y,material_specular.flags.z,visibility,ao)',
                 'scalar_clearcoat(base_lit,coat_normal,v,l,h,coat_strength,coat_roughness,visibility,ao)')
    return source


def pack_extended_uv(coords):
    """Three vec4 storage records per vertex: UV6/7, UV8/9, UV10/pad."""
    if len(coords)!=11:
        raise ValueError('expected eleven UV pairs')
    shape=np.asarray(coords[0]).shape
    if len(shape)!=2 or shape[1]!=2 or any(np.asarray(q).shape!=shape or not np.isfinite(q).all() for q in coords):
        raise ValueError('invalid extended UV data')
    q=np.ascontiguousarray(np.column_stack([*coords[6:11],np.zeros(shape)]),np.float32)
    if not np.isfinite(q).all():raise ValueError('extended UV exceeds float32 range')
    return q


def extend_material_uniform(base, factors, light, emission):
    """Material constants move out of interpolated varyings; exposure remains positive."""
    q=np.asarray(base,np.float32)
    f=np.asarray(factors,np.float32);l=np.asarray(light,np.float32);e=np.asarray(emission,np.float32)
    if q.shape!=(12,) or f.shape!=(4,) or l.shape!=(4,) or e.shape!=(3,) or not np.isfinite(np.r_[q,f,l,e]).all() or f[3]<=0:
        raise ValueError('invalid extended material uniform')
    return np.ascontiguousarray(np.r_[q,f,l,e,np.float32(0)],np.float32)


def extend_uv_shader(source):
    """Run after clearcoat/ambient/holdout patches. 44 interstage components,
    16 locations, same vertex ABI and storage binding; 96-byte uniform.
    """
    def once(old,new):
        nonlocal source
        if source.count(old)!=1:raise ValueError('baseline shader changed; review extended UV patch')
        source=source.replace(old,new,1)
    once('struct MaterialSpecular {raw:vec4<f32>,flags:vec4<f32>,coat_uv_slots:vec4<f32>};',
         'struct MaterialSpecular {raw:vec4<f32>,flags:vec4<f32>,coat_uv_slots:vec4<f32>,factors:vec4<f32>,light:vec4<f32>,emission:vec4<f32>};')
    once(' @location(4) factors: vec4<f32>, @location(5) light: vec4<f32>,\n @location(6) emission: vec3<f32>, @location(7) tangent: vec4<f32>,',
         ' @location(4) @interpolate(flat) visible: f32, @location(5) coat_uv01: vec4<f32>,\n @location(6) coat_uv2: vec2<f32>, @location(7) tangent: vec4<f32>,')
    once('o.factors=factors;o.light=light;o.emission=emission;',
         'o.visible=select(-1.0,1.0,factors.w>0.0);')
    once('o.specular_uv=extra_uv[vi];return o;',
         'o.specular_uv=extra_uv[vi*3u];o.coat_uv01=extra_uv[vi*3u+1u];o.coat_uv2=extra_uv[vi*3u+2u].xy;return o;')
    once('  case 7: {return i.specular_uv.zw;}', '  case 7: {return i.specular_uv.zw;}\n  case 8: {return i.coat_uv01.xy;}\n  case 9: {return i.coat_uv01.zw;}\n  case 10: {return i.coat_uv2;}')
    once('if i.factors.w<0.0 {discard;}','if i.visible<0.0 {discard;}')
    source=source.replace('i.factors.', 'material_specular.factors.').replace('i.light.', 'material_specular.light.').replace('i.emission*','material_specular.emission.rgb*')
    return source
