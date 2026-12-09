"""Real 4K/60/30s synthetic media; no production rights or native playback claim."""
import json
from pathlib import Path
import subprocess
import tempfile
import time
from playback_variant import digest
from reviewed_playback import plan

UHD=(3840,2160,60)

def verify():
    with tempfile.TemporaryDirectory(prefix='opsis-r93-') as tmp:
        root=Path(tmp);segment=root/'segment.webm';master=root/'master.webm'
        subprocess.run(['ffmpeg','-hide_banner','-v','error','-xerror','-nostdin','-n','-f','lavfi','-i','smptebars=size=3840x2160:rate=60','-t','1','-an','-c:v','libvpx-vp9','-pix_fmt','yuv420p','-deadline','realtime','-cpu-used','8','-row-mt','1','-threads','2',str(segment)],check=True,timeout=60)
        playlist=root/'segments.txt';playlist.write_text("ffconcat version 1.0\n"+("file segment.webm\nduration 1.000\n"*30),encoding='ascii')
        subprocess.run(['ffmpeg','-hide_banner','-v','error','-xerror','-nostdin','-n','-f','concat','-safe','1','-i',str(playlist),'-map','0:v:0','-c','copy',str(master)],check=True,timeout=60)
        sha=digest(master);queue=root/'queue.json';scene='r93-fixture';approval={'sceneId':scene,'approved':True,'mediaSHA256':sha}
        queue.write_text(json.dumps({'scenes':[{'id':scene,'state':'approved-test','finalApproved':True,'validation':{'sha256':sha}}]}));qh=digest(queue)
        start=time.monotonic()
        subprocess.run(['ffmpeg','-hide_banner','-v','error','-xerror','-nostdin','-hwaccel','none','-threads','2','-i',str(master),'-an','-f','null','-'],check=True,timeout=120)
        elapsed=time.monotonic()-start;fps=1800/elapsed
        # 4 GiB available memory is a scenario input, not a measurement of this VM.
        result=plan(queue,scene,master,approval,[],{UHD:fps},4*1024**3,4,prefer_4k=True)
        assert result['canonicalProfile']==list(UHD) and result['availableProfiles']==[list(UHD)]
        expected=list(UHD) if fps>=75 else None
        assert result['candidateProfile']==expected
        assert not result['productionEligible'] and not result['nativePlaybackCertified']
        if expected:assert result['selectedMedia']['sha256']==sha
        assert digest(master)==sha and digest(queue)==qh
        return {'scope':'real synthetic static-color-bar 4K VP9 30s media, repeated one-second segment; CPU decode throughput; RAM and CPU policy scenario inputs; not a production wallpaper','canonicalProfile':result['canonicalProfile'],'durationSeconds':30,'decodedFrames':1800,'bytes':master.stat().st_size,'mediaSHA256':sha,'decodeSeconds':elapsed,'decodedFPS':fps,'ramScenarioBytes':4*1024**3,'cpuScenario':4,'selectedProfile':result['candidateProfile'],'sourceUnchanged':True,'queueUnchanged':True,'productionEligible':False,'nativePlaybackCertified':False}

if __name__=='__main__':print(json.dumps(verify(),indent=2))
