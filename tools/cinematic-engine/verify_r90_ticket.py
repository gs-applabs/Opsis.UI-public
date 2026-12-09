"""Real media integration of Desktop ticket export, not native playback."""
import json
from pathlib import Path
import subprocess
import tempfile
from wallpaper_upgrade import fingerprint,prepare
from upgrade_ticket import export_trial
from playback_variant import digest


def verify():
    with tempfile.TemporaryDirectory(prefix='opsis-r90-') as tmp:
        root=Path(tmp);master=root/'master.webm';page=root/'page';page.mkdir()
        (page/'index.html').write_text('<canvas></canvas>');(page/'opsis-wallpaper.json').write_text('{"Properties":[{"Key":"speed"}]}')
        subprocess.run(['ffmpeg','-hide_banner','-v','error','-nostdin','-f','lavfi','-i','color=c=0x304060:s=1920x1080:r=60:d=30','-an','-c:v','libvpx-vp9','-pix_fmt','yuv420p','-deadline','realtime','-cpu-used','8','-row-mt','1','-threads','2','-n',str(master)],check=True,timeout=120)
        sha=digest(master);queue=root/'queue.json';scene='fixture';approval={'sceneId':scene,'approved':True,'mediaSHA256':sha}
        queue.write_text(json.dumps({'scenes':[{'id':scene,'state':'approved-test','finalApproved':True,'validation':{'sha256':sha}}]}));qh=digest(queue)
        review={'collection':'add-on','kind':'page','action':'remaster','wallpaperId':'fixture-page','sceneId':scene,'sourceFingerprint':fingerprint(page),'masterSHA256':sha,'approvedForPreparation':True,'rightsReviewed':True,'rightsEvidence':'synthetic fixture only','interactiveTradeoffAccepted':True}
        bundle=root/'bundle';receipt=prepare(page,review,queue,approval,master,bundle,[(1280,720,30)])
        v=receipt['variants'][0];vr={'scope':'playback-trial-only','approvedForPlaybackTrial':True,'sceneId':scene,'sourceSHA256':sha,'profile':v['profile'],'mediaSHA256':v['sha256']}
        ticket=root/'fixture-TRIAL.json';r=export_trial(page,review,ticket,choice='enhanced',bundle=bundle,bundle_fingerprint=receipt['bundleFingerprint'],queue=queue,approval=approval,variant_reviews=[vr],measurements={(1920,1080,60):286.46,(1280,720,30):349.04},ram=4*1024**3,cpus=6,battery_saver=True)
        assert r==json.loads(ticket.read_text()) and r['profile']==[1280,720,30] and r['originalPath']==str(page/'index.html') and r['candidateSHA256']==digest(r['candidatePath']) and not r['productionEligible']
        assert digest(master)==sha and fingerprint(page)==review['sourceFingerprint'] and digest(queue)==qh and fingerprint(bundle)==receipt['bundleFingerprint']
        return {'scope':'actual synthetic 30s FHD master and HD derivative; R78 throughput replay, not live host','ticketProfile':r['profile'],'candidateBytes':r['candidateBytes'],'candidateSHA256':r['candidateSHA256'],'masterSHA256':sha,'originalUnchanged':True,'bundleUnchanged':True,'queueUnchanged':True,'ticketVerified':True,'nativePlaybackCertified':False}

if __name__=='__main__':print(json.dumps(verify(),indent=2))
