"""Explicit real CPU integration regression; synthetic fixture, no production approval."""
import json
from pathlib import Path
import subprocess
import tempfile
import time
from playback_variant import derive, digest


def verify():
    with tempfile.TemporaryDirectory(prefix='opsis-r80-test-') as tmp:
        root = Path(tmp)
        source = root/'synthetic-master.webm'
        subprocess.run(['ffmpeg','-hide_banner','-v','error','-nostdin','-f','lavfi',
                        '-i','color=c=0x203040:s=1920x1080:r=60:d=30','-an','-c:v','libvpx-vp9',
                        '-pix_fmt','yuv420p','-deadline','realtime','-cpu-used','8','-row-mt','1',
                        '-threads','2','-n',str(source)],check=True,timeout=120)
        sha = digest(source)
        scene = 'synthetic-test-only'
        queue = root/'fixture-queue.json'
        queue.write_text(json.dumps({'scenes':[{'id':scene,'finalApproved':True,'state':'approved-test',
                                               'validation':{'sha256':sha}}]}),encoding='utf-8')
        approval = {'sceneId':scene,'approved':True,'mediaSHA256':sha}
        queue_sha = digest(queue)
        reports = []
        for profile in ((960,540,24),(1280,720,30),(1920,1080,30)):
            output = root/f'{profile[0]}-{profile[2]}-PLAYBACK-CANDIDATE.webm'
            start = time.monotonic()
            report = derive(queue,scene,source,approval,output,profile,timeout=120)
            if digest(source)!=sha or digest(queue)!=queue_sha or digest(output)!=report['mediaSHA256']:
                raise RuntimeError('fixture digest changed')
            if report['decodedFrames'] != profile[2]*30 or report['approved'] or report['installerEligible']:
                raise RuntimeError('candidate contract violation')
            if json.loads(output.with_suffix('.json').read_text(encoding='utf-8'))!=report:
                raise RuntimeError('candidate sidecar mismatch')
            reports.append({**report,'elapsedSeconds':round(time.monotonic()-start,3),'bytes':output.stat().st_size})
        return {'scope':'synthetic CPU integration only','masterSHA256':sha,'masterUnchanged':True,
                'queueUnchanged':True,'profiles':reports,'productionEligible':False}


if __name__ == '__main__':
    print(json.dumps(verify(),indent=2))
