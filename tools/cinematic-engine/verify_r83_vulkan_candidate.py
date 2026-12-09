"""Explicit software Vulkan integration check; requires full checkout and wgpu."""
import json
import os
import numpy as np
from pbr_scene import Material,PBRScene
from vulkan_composite import batches
from renderer_dispatch import render_scene


def verify():
    os.environ['OPSIS_CPU_ONLY']='1'
    scene=PBRScene(64,64,40,light=(0,0,-1),shadow_size=64)
    mat=Material(base_color=(0,0,0),specular_factor=0,clearcoat_roughness=.4)
    scene.add([[-1,-1,3],[1,-1,3],[0,1,3]],[[0,1,2]],mat,[[0,0],[1,0],[.5,1]])
    bg=np.zeros((64,64,3),np.uint8)
    a,za,baseline=render_scene(scene,bg,'vulkan-software')
    b,zb,zero=render_scene(scene,bg,'vulkan-software',enable_scalar_clearcoat=True)
    np.testing.assert_array_equal(a,b);np.testing.assert_array_equal(za,zb)
    mat.clearcoat_factor=1.
    data,_=batches(scene,include_specular=True,include_maps=True,include_clearcoat=True)
    np.testing.assert_allclose(data[0][-1][5:7],[1,.4])
    c,zc,positive=render_scene(scene,bg,'vulkan-software',enable_scalar_clearcoat=True)
    np.testing.assert_array_equal(zb,zc)
    if int(c[32,32,0])<=int(b[32,32,0])+10:raise RuntimeError('scalar clearcoat highlight not observed')
    # Compare mapped constant channels with equivalent scalar-only GPU material.
    mat.clearcoat_texture=np.full((3,4,3),.5)
    mat.clearcoat_roughness_texture=np.full((2,2,3),.75)
    d,zd,_=render_scene(scene,bg,'vulkan-software',enable_scalar_clearcoat=True)
    mat.clearcoat_texture=None;mat.clearcoat_roughness_texture=None
    mat.clearcoat_factor=.5;mat.clearcoat_roughness=.3
    e,ze,_=render_scene(scene,bg,'vulkan-software',enable_scalar_clearcoat=True)
    np.testing.assert_array_equal(d,e);np.testing.assert_array_equal(zd,ze)
    mat.clearcoat_texture=np.ones((2,2,3));mat.clearcoat_texture[0,0,0]=.5
    try:batches(scene,include_specular=True,include_maps=True,include_clearcoat=True)
    except ValueError as exc:
        if 'clearcoat textures' not in str(exc):raise
    else:raise RuntimeError('unsupported clearcoat texture accepted')
    return {'scope':'software Vulkan synthetic scalar clearcoat candidate','zeroFactorPixelParity':True,
            'centerBaseline':a[32,32].tolist(),'centerCoat':c[32,32].tolist(),
            'unsupportedTexturesRejected':True,'constantMapScalarPixelParity':True,'baseline':baseline,'candidate':positive,
            'physicalGPUCertified':False,'productionEligible':False}


if __name__=='__main__':print(json.dumps(verify(),indent=2))
