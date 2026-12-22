"""Build review-only local HTML wallpaper from exact verified original artwork."""
import argparse,hashlib,json,shutil,sys
from pathlib import Path
from tempfile import TemporaryDirectory
import zipfile
import numpy as np
from PIL import Image
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from rain_glass import RainGlass
from review_migration import plain
from safe_runner import require_new_paths
from asset_registry import git_blob
ART={
 'light-field.png':('source/light-field.png','eb9e362f71cad4d22866ed785e5f2e5d60e5dab7314ab9593db52cb276cd4b73'),
 'poster.webp':('video/OPSIS-Cinematic-rain-glass-lenses-review.webp','f6a2235f369726aa1827b9a179c5df4e5375a174c32edcee59391037c03531a9')}
POINTER='b7295dd3ddd50643f9e2ab392b9d820b67de8b8e'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def build(source,out,archive):
    source,out,archive=map(plain,(source,out,archive));require_new_paths((out,archive))
    if git_blob(HERE/'pointer-motion.js')!=POINTER:raise ValueError('pointer source differs')
    if not out.parent.is_dir() or not archive.parent.is_dir():raise ValueError('missing output parent')
    with TemporaryDirectory(prefix='.rain-glass-package-',dir=out.parent) as temp:
        stage=Path(temp)/'package';stage.mkdir()
        for name,(rel,expected) in ART.items():
            src=plain(source/rel)
            if sha(src)!=expected:raise ValueError('exact reviewed art differs: '+name)
            with Image.open(src) as im:
                if im.size!=(3840,2160):raise ValueError('unexpected source size')
                im.load()
            shutil.copyfile(src,stage/name)
        for name in ('index.html','rain-glass.js','pointer-motion.js','opsis-wallpaper.json','LICENSE.txt'):
            shutil.copyfile(HERE/name,stage/name)
        drops=RainGlass(np.ones((360,640),np.float32)).drops
        (stage/'scene-data.js').write_text('globalThis.OpsisRainGlassData='+json.dumps(drops,separators=(',',':'))+';\n',encoding='utf-8',newline='\n')
        report={'scope':'candidate local package, static source and original live lens animation; no automatic installation or visual approval',
            'sourceCommit':'7cf78995094b1744dde1df64899f505eb0338776','sourceArtifactId':17525566738,
            'sourceArtifactSHA256':'c0975e0bf2b51ea0a9067d6c757366b57377e5c87e855d7158abdbf28fd479be',
            'pointerSourceCommit':'2ffc5c41b5030aae08e0586611a85b4d627d0edd','pointerBlob':POINTER,
            'physicalGPUCertified':False,'approved':False,'installerEligible':False,
            'files':{x.name:{'bytes':x.stat().st_size,'sha256':sha(x)} for x in sorted(stage.iterdir())}}
        (stage/'source-review.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
        require_new_paths((out,archive))
        with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED) as z:
            for x in sorted(stage.iterdir()):z.write(x,x.name)
        stage.rename(out)
    return report
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','out','archive'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();print(json.dumps(build(a.source,a.out,a.archive),indent=2))
