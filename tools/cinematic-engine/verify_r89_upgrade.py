"""Real synthetic Standard and Add-on upgrade integration; not release approval."""
import json
from pathlib import Path
import subprocess
import tempfile
import time
from wallpaper_upgrade import fingerprint,prepare,select
from playback_variant import digest


def verify():
    with tempfile.TemporaryDirectory(prefix='opsis-r89-') as tmp:
        root=Path(tmp);master=root/'original.webm'
        subprocess.run(['ffmpeg','-hide_banner','-v','error','-nostdin','-f','lavfi','-i','testsrc2=s=1920x1080:r=60:d=30','-an','-c:v','libvpx-vp9','-pix_fmt','yuv420p','-b:v','0','-crf','30','-deadline','realtime','-cpu-used','8','-row-mt','1','-threads','2','-n',str(master)],check=True,timeout=180)
        sha=digest(master);queue=root/'queue.json';scene='fixture'
        queue.write_text(json.dumps({'scenes':[{'id':scene,'state':'approved-test','finalApproved':True,'validation':{'sha256':sha}}]}))
        qhash=digest(queue);approval={'sceneId':scene,'approved':True,'mediaSHA256':sha}
        def review(source,collection,kind,action):return {'collection':collection,'kind':kind,'action':action,'wallpaperId':'fixture-'+collection,'sceneId':scene,'sourceFingerprint':fingerprint(source),'masterSHA256':sha,'approvedForPreparation':True,'rightsReviewed':True,'rightsEvidence':'synthetic test fixture only','interactiveTradeoffAccepted':True}
        r=review(master,'standard','video','optimize');bundle=root/'standard-review'
        start=time.monotonic();receipt=prepare(master,r,queue,approval,master,bundle,[(1280,720,30)],timeout=180);elapsed=time.monotonic()-start
        variant=receipt['variants'][0];vpath=bundle/variant['path']
        def decode(path,frames):
            start=time.monotonic();subprocess.run(['ffmpeg','-v','error','-xerror','-nostdin','-hwaccel','none','-threads','2','-i',str(path),'-an','-f','null','-'],check=True,timeout=120)
            return frames/(time.monotonic()-start)
        speeds={(1920,1080,60):decode(master,1800),(1280,720,30):decode(vpath,900)}
        vreviews=[{'scope':'playback-trial-only','approvedForPlaybackTrial':True,'sceneId':scene,'sourceSHA256':sha,'profile':variant['profile'],'mediaSHA256':variant['sha256']}]
        kw=dict(choice='enhanced',bundle=bundle,bundle_fingerprint=receipt['bundleFingerprint'],queue=queue,approval=approval,variant_reviews=vreviews,measurements=speeds,ram=4*1024**3,cpus=6)
        normal=select(master,r,**kw);battery=select(master,r,**kw,battery_saver=True)
        if normal['playback']['candidateProfile']!=[1920,1080,60] or battery['playback']['candidateProfile']!=[1280,720,30]:raise RuntimeError('fixture decode headroom insufficient')
        page=root/'legacy-page';page.mkdir();(page/'index.html').write_text('<canvas></canvas>');(page/'opsis-wallpaper.json').write_text('{"Properties":[{"Key":"speed"}]}')
        rev=review(page,'add-on','page','remaster');other=root/'addon-review';other_receipt=prepare(page,rev,queue,approval,master,other,timeout=180)
        old=select(page,rev,choice='original');assert old['uri']==(page/'index.html').as_uri()
        assert fingerprint(page)==rev['sourceFingerprint'] and fingerprint(master)==r['sourceFingerprint'] and digest(queue)==qhash
        assert select(master,r,choice='original')['uri']==master.as_uri()
        return {'scope':'synthetic source video and interactive fixture; offline review only','standard':receipt,'addon':other_receipt,'normalProfile':normal['playback']['candidateProfile'],'batteryProfile':battery['playback']['candidateProfile'],'decodeFPS':[{'profile':list(k),'fps':v} for k,v in speeds.items()],'masterBytes':master.stat().st_size,'derivativeBytes':vpath.stat().st_size,'prepareSeconds':elapsed,'originalsUnchanged':True,'queueUnchanged':True,'originalSelectionVerified':True,'liveInstallerCertified':False}

if __name__=='__main__':print(json.dumps(verify(),indent=2))
