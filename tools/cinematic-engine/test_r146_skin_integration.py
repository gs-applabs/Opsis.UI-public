"""Integration fixtures for eight-weight glTF motion and PBR loading."""
import json
import struct
import tempfile
import unittest
from pathlib import Path
import numpy as np
from gltf_motion import GLBMotion
from gltf_pbr import GLBPBR


def fixture(path, bad=False):
    data = bytearray()
    views, accessors = [], []
    def add(a, kind, component, normalized=False):
        data.extend(b'\0'*(-len(data)%4))
        raw = a.tobytes()
        views.append(dict(buffer=0, byteOffset=len(data), byteLength=len(raw)))
        data.extend(raw)
        ac = dict(bufferView=len(views)-1, componentType=component, type=kind, count=len(a))
        if normalized:
            ac['normalized'] = True
        accessors.append(ac)
        return len(accessors)-1
    pos = add(np.array([[0,0,3],[1,0,3],[0,1,3]],'<f4'),'VEC3',5126)
    normal = add(np.tile(np.array([[0,0,1]],'<f4'),(3,1)),'VEC3',5126)
    tangent = add(np.tile(np.array([[1,0,0,1]],'<f4'),(3,1)),'VEC4',5126)
    j0 = add(np.tile(np.array([[0,1,2,3]],'u1'),(3,1)),'VEC4',5121)
    j1 = add(np.tile(np.array([[4,5,6,7]],'u1'),(3,1)),'VEC4',5121)
    w0 = add(np.full((3,4),.125,'<f4'),'VEC4',5126)
    w1 = add(np.full((3,4),.125,'<f4'),'VEC4',5126)
    attr=dict(POSITION=pos,NORMAL=normal,TANGENT=tangent,JOINTS_0=j0,JOINTS_1=j1,WEIGHTS_0=w0,WEIGHTS_1=w1)
    if bad:
        del attr['WEIGHTS_1']
    doc=dict(asset={'version':'2.0'},nodes=[{'mesh':0,'skin':0}]+[{'translation':[i,0,0]} for i in range(8)],
             meshes=[{'primitives':[{'attributes':attr}]}],
             skins=[{'joints':list(range(1,9))}],buffers=[{'byteLength':len(data)}],
             bufferViews=views,accessors=accessors)
    js=json.dumps(doc).encode()
    js+=b' '*(-len(js)%4)
    data.extend(b'\0'*(-len(data)%4))
    path.write_bytes(struct.pack('<4sII',b'glTF',2,28+len(js)+len(data))+struct.pack('<I4s',len(js),b'JSON')+js+struct.pack('<I4s',len(data),b'BIN\0')+data)


class SkinIntegrationTests(unittest.TestCase):
    def test_motion_and_pbr_same_geometry(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'skin.glb'
            fixture(path)
            a,faces=GLBMotion(path).primitive(0,0)
            b,bfaces,mat,uv,normals=GLBPBR(path).surface(0,0)
            np.testing.assert_allclose(a,[[3.5,0,3],[4.5,0,3],[3.5,1,3]])
            np.testing.assert_array_equal(a,b)
            np.testing.assert_array_equal(faces,bfaces)
            np.testing.assert_allclose(normals,np.tile([0,0,1],(3,1)))
            np.testing.assert_allclose(mat.tangents,np.tile([1,0,0,1],(3,1)))

    def test_reject_incomplete_second_set(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'skin.glb'
            fixture(path,bad=True)
            with self.assertRaisesRegex(ValueError,'unpaired skin attributes'):
                GLBMotion(path).primitive(0,0)

if __name__=='__main__':
    unittest.main()
