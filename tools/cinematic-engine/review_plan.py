"""Conservative review-render dispatch for the active Cinematic development lane.

Only exact known model-source/evidence-only files may skip repeated native
review renders. Required code/host suites still run on every push. Unknown
changes, manual runs, malformed refs or unavailable history request renders.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess

LANE='refs/heads/chatgpt/cinematic-code-first-r135'
NON_RENDER=frozenset({
    'CHANGELOG.md',
    'docs/cinematic-engine/PROGRESS.json',
    'docs/cinematic-engine/R5-RIFE-CPU-SOURCE-REVIEW.md',
    'tools/cinematic-engine/reviewed_rife_model.py',
    'tools/cinematic-engine/rife-v46-source-review.json',
    'tools/cinematic-engine/test_reviewed_rife_model.py',
    'tools/cinematic-engine/verify_rife_cpu_source.py',
    '.github/workflows/cinematic-model-source-review.yml',
    '.github/workflows/cinematic-rife-cpu-review.yml',
    'tools/cinematic-engine/recover_rife_sequence.py',
    '.github/workflows/cinematic-rife-sequence-recovery.yml',
    'tools/cinematic-engine/reviewed_esrgan_model.py',
    'tools/cinematic-engine/test_reviewed_esrgan_model.py',
    'tools/cinematic-engine/realesrgan-source-lock.json',
    '.github/workflows/cinematic-esrgan-source-review.yml',
    'tools/cinematic-engine/review_rife_codec_quality.py',
    '.github/workflows/cinematic-rife-codec-quality.yml',
})
SHA=re.compile(r'[a-f0-9]{40}')


def plan(changed,*,event='push',ref=LANE):
    if event!='push' or ref!=LANE:
        return {'render':True,'reason':'manual-or-other-lane'}
    if changed is None or not changed:
        return {'render':True,'reason':'unknown-or-empty-diff'}
    if any(not isinstance(p,str) or not p or '\0' in p for p in changed):
        return {'render':True,'reason':'invalid-path'}
    unknown=sorted(set(changed)-NON_RENDER)
    if unknown:return {'render':True,'reason':'render-or-unknown-change','paths':unknown}
    return {'render':False,'reason':'known-model-or-evidence-only','paths':sorted(set(changed))}


def diff_paths(root,before,after):
    if not isinstance(before,str) or not isinstance(after,str) or not SHA.fullmatch(before) or not SHA.fullmatch(after) or before=='0'*40 or before==after:
        return None
    def git(*args):
        return subprocess.check_output(['git','-C',str(root),*args],stderr=subprocess.DEVNULL,timeout=30)
    try:
        if git('rev-parse','HEAD').decode('ascii').strip()!=after:return None
        # A force-push/non-ancestor must not reuse prior evidence implicitly.
        git('merge-base','--is-ancestor',before,after)
        # Disabling rename detection includes the old and new names in the
        # changed set, so moving a renderer to an evidence path cannot skip it.
        raw=git('diff','--name-only','--no-renames','-z',before,after,'--')
        if not raw or not raw.endswith(b'\0') or len(raw)>1024*1024:return None
        return [p.decode('utf-8','strict') for p in raw[:-1].split(b'\0')]
    except (OSError,ValueError,subprocess.SubprocessError):
        return None


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True)
    for k in ('before','after','event','ref'):p.add_argument('--'+k,required=True)
    a=p.parse_args()
    print(json.dumps(plan(diff_paths(a.root,a.before,a.after),event=a.event,ref=a.ref),sort_keys=True))
