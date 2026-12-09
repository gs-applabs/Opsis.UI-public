"""Real media integration in a disposable sandbox; fixture approvals only."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from PIL import Image
from review_migration import init,locations,inventory,prepare,recover,PAGE
from playback_variant import probe,validate


def verify():
    with tempfile.TemporaryDirectory(prefix='opsis-r88-') as t:
        p=Path(t);root=init(p/'sandbox');scene='synthetic-r88';dest,tx=locations(root,scene);newdir=p/'new'
        def make(folder,color):
            folder.mkdir()
            subprocess.run(['ffmpeg','-hide_banner','-v','error','-nostdin','-f','lavfi','-i',f'color=c={color}:s=1920x1080:r=60:d=30','-an','-c:v','libvpx-vp9','-pix_fmt','yuv420p','-deadline','realtime','-cpu-used','8','-row-mt','1','-threads','2','-n',str(folder/'wallpaper.webm')],check=True,timeout=120)
            Image.new('RGB',(640,360),color).save(folder/'poster.webp','WEBP',lossless=True)
            (folder/'index.html').write_bytes(PAGE)
            (folder/'opsis-wallpaper.json').write_text(json.dumps({'WallpaperId':scene}),encoding='utf-8')
        make(dest,'#203040');make(newdir,'#403020')
        old=inventory(dest,scene);new=inventory(newdir,scene)
        queue=p/'queue.json';approval={'sceneId':scene,'approved':True,'mediaSHA256':new['wallpaper.webm']}
        queue.write_text(json.dumps({'scenes':[{'id':scene,'state':'approved-test','finalApproved':True,'validation':{'sha256':new['wallpaper.webm']}}]}),encoding='utf-8')
        queue_bytes=queue.read_bytes()
        prepare(root,scene,newdir,old,new,queue,approval)
        def test_media(folder,expected):
            if inventory(folder,scene)!=expected:raise RuntimeError('digest changed')
            with Image.open(folder/'poster.webp') as im:
                im.load()
                if im.format!='WEBP' or im.size!=(640,360):raise RuntimeError('invalid poster')
            return validate(probe(folder/'wallpaper.webm','ffprobe'),(1920,1080,60),30)
        recover(root,scene,old,new,queue,approval)
        migrated=test_media(dest,new);backup=test_media(tx/'previous',old)
        recover(root,scene,old,new,queue,approval,rollback=True)
        restored=test_media(dest,old);retained=test_media(tx/'candidate',new)
        if queue.read_bytes()!=queue_bytes or inventory(newdir,scene)!=new:raise RuntimeError('external input changed')
        return {'scope':'actual synthetic media in disposable review sandbox; not live installer','migrated':migrated,'backup':backup,'restored':restored,'retainedCandidate':retained,'old':old,'new':new,'queueUnchanged':True,'externalCandidateUnchanged':True,'liveInstallerCertified':False}

if __name__=='__main__':print(json.dumps(verify(),indent=2))
