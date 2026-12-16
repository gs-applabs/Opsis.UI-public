"""Typed vertex and morph attribute admission for the glTF mesh subset.

Reference: Khronos KHR_mesh_quantization. Dequantization is performed by
existing accessor normalization, node/skin transforms and texture transforms.
"""
from gltf_graph import index

EXT='KHR_mesh_quantization'
SIGNED=(5120,5122)
UNSIGNED=(5121,5123)
SMALL=SIGNED+UNSIGNED

def attribute(doc,ix,semantic,*,morph=False):
    acc=doc.get('accessors',[])
    a=acc[index(ix,len(acc),'attribute')]
    ct=a.get('componentType');norm=a.get('normalized',False)
    if type(norm) is not bool:raise ValueError('invalid normalized flag')
    quant=EXT in doc.get('extensionsRequired',[])
    if semantic in ('POSITION','NORMAL','TANGENT'):
        kind='VEC4' if semantic=='TANGENT' and not morph else 'VEC3'
        allowed=ct==5126 and not norm
        if quant and semantic=='POSITION':
            allowed|=ct in (SIGNED if morph else SMALL)
        elif quant:
            allowed|=ct in SIGNED and norm
    elif semantic.startswith('TEXCOORD_'):
        kind='VEC2'
        allowed=(ct==5126 and not norm) or (ct in SMALL and norm if morph else ct in UNSIGNED and norm)
        if quant:
            allowed|=(ct in SIGNED and not norm if morph else ct in SMALL)
    else:
        raise ValueError('unsupported attribute semantic '+semantic)
    if a.get('type')!=kind or not allowed:
        raise ValueError('invalid '+semantic+' attribute encoding')
    return a
