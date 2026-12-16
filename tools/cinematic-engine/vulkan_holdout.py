"""CPU-compatible screen-space holdout admission for the existing Vulkan renderer."""
import numpy as np

HOLDOUT_BINDING = 24


def mask_payload(mask, width, height):
    if type(width) is not int or type(height) is not int or not 1 <= width <= 3840 or not 1 <= height <= 2160:
        raise ValueError('invalid holdout dimensions')
    if mask is None:
        return np.zeros((1, 1), np.uint8)
    q = np.asarray(mask)
    if q.shape != (height, width) or q.dtype.kind not in 'buif' or not np.isfinite(q).all() or np.any((q < 0) | (q > 1)):
        raise ValueError('invalid screen-space holdout')
    # CPU discards pixels at and above 0.5. Preserve this exact threshold.
    return np.ascontiguousarray(q >= .5, dtype=np.uint8)


def holdout_requirements(requirements):
    """Reserve one additional sampled texture, no sampler or interpolated varying."""
    result = dict(requirements)
    result['max-bindings-per-bind-group'] = max(result['max-bindings-per-bind-group'], HOLDOUT_BINDING + 1)
    result['max-sampled-textures-per-shader-stage'] += 1
    return result


def extend_holdout_shader(source):
    anchors = (
        ('@group(1) @binding(0) var shadow_map: texture_depth_2d;',
         '@group(0) @binding(24) var holdout_tex: texture_2d<u32>;\n@group(1) @binding(0) var shadow_map: texture_depth_2d;'),
        (' var o:Targets;o.color=vec4<f32>(rgb,select(1.0,opacity,i.extra.y< -1.5));o.depth=i.pos.z;return o;',
         ' let hd=vec2<i32>(textureDimensions(holdout_tex));\n'
         ' let hp=clamp(vec2<i32>(i.clip.xy),vec2<i32>(0),hd-vec2<i32>(1));\n'
         ' if textureLoad(holdout_tex,hp,0).r!=0u {discard;}\n'
         ' var o:Targets;o.color=vec4<f32>(rgb,select(1.0,opacity,i.extra.y< -1.5));o.depth=i.pos.z;return o;'),
    )
    if not isinstance(source, str) or 'holdout_tex' in source:
        raise ValueError('invalid baseline holdout shader')
    for old, new in anchors:
        if source.count(old) != 1:
            raise ValueError('baseline shader changed; review holdout patch')
        source = source.replace(old, new, 1)
    return source


def ambient_shader(source):
    """Use an explicit environment-present flag even for zero-strength HDR."""
    old = '   rgb=((diffuse+spec)*nl*visibility*2.5+0.12*base*(1.0-0.65*metal)*ao+emission+ibl)*i.factors.w;'
    new = ('   let ambient=select(0.12*base*(1.0-0.65*metal)*ao,ibl,env.coeff[0].w>0.5);\n'
           '   rgb=((diffuse+spec)*nl*visibility*2.5+emission+ambient)*i.factors.w;')
    # Clearcoat extensions have already split the base-light expression.
    coat_old = '   let base_lit=(diffuse+spec)*nl*visibility*2.5+0.12*base*(1.0-0.65*metal)*ao+emission+ibl;'
    coat_new = ('   let ambient=select(0.12*base*(1.0-0.65*metal)*ao,ibl,env.coeff[0].w>0.5);\n'
                '   let base_lit=(diffuse+spec)*nl*visibility*2.5+emission+ambient;')
    if not isinstance(source, str) or source.count(old) + source.count(coat_old) != 1:
        raise ValueError('baseline shader changed; review ambient parity patch')
    return source.replace(old, new, 1).replace(coat_old, coat_new, 1)
