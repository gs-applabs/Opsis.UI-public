"""Only prepare a private PyTorch venv on an already functioning WSL ROCm installation."""
import json, os, shutil, subprocess, sys
from pathlib import Path

def main():
    report=Path(sys.argv[1])
    info={}
    def write():report.write_text(json.dumps(info,indent=2),encoding='utf-8')
    def blocked(reason):
        info['reason']=reason;write();print('BLOCKED:',reason,flush=True);return 2
    info['python']=sys.version.split()[0]
    info['osRelease']=Path('/etc/os-release').read_text() if Path('/etc/os-release').is_file() else ''
    info['dxg']=Path('/dev/dxg').exists()
    version=Path('/opt/rocm/.info/version')
    info['rocmVersion']=version.read_text().strip() if version.is_file() else None
    tool=shutil.which('rocminfo') or ('/opt/rocm/bin/rocminfo' if Path('/opt/rocm/bin/rocminfo').is_file() else None)
    if not info['dxg'] or not tool:return blocked('WSL AMD ROCm runtime or /dev/dxg not present; no driver installation attempted')
    r=subprocess.run([tool],capture_output=True,text=True,timeout=60)
    # Do not export machine serials/UUIDs or full rocminfo output.
    info['rocminfoExit']=r.returncode
    info['targetGPUFound']='7900 GRE' in r.stdout.upper()
    info['gpuLines']=[x.strip() for x in r.stdout.splitlines() if 'Marketing Name:' in x or 'Name:                    gfx' in x][:32]
    if r.returncode or not info['targetGPUFound']:return blocked('rocminfo did not identify target GRE')
    ver=info['rocmVersion'] or ''
    abi={ (3,10):'cp310', (3,12):'cp312' }.get(sys.version_info[:2])
    if not abi:return blocked('ROCm wheel path requires existing Python 3.10 or 3.12')
    if 'ID=ubuntu' not in info['osRelease'] or not any('VERSION_ID="'+v+'"' in info['osRelease'] for v in ('22.04','24.04')):
        return blocked('Only existing Ubuntu 22.04/24.04 is allowed for automatic wheel preparation')
    if ver.startswith('6.4.2'):
        release='6.4.2';wheels=['torch-2.6.0%2Brocm6.4.2.git76481f7c','torchvision-0.21.0%2Brocm6.4.2.git4040d51f','pytorch_triton_rocm-3.2.0%2Brocm6.4.2.git7e948ebf']
    elif ver.startswith('7.2.0'):
        release='7.2';wheels=['torch-2.9.1%2Brocm7.2.0.lw.git7e1940d4','torchvision-0.24.0%2Brocm7.2.0.gitb919bd0c','triton-3.5.1%2Brocm7.2.0.gita272dfa8']
    else:return blocked('Existing ROCm version not in the two documented wheel configurations')
    v=Path.home()/'.opsis-qa-r133b'/('rocm-'+release+'-'+abi)
    if shutil.disk_usage(Path.home()).free<15*1024**3:return blocked('Need 15 GiB free in WSL filesystem')
    v.parent.mkdir(exist_ok=True)
    py=v/'bin/python'
    if not py.is_file():subprocess.run([sys.executable,'-m','venv',str(v)],check=True,timeout=300)
    # venv is user-local. Do not remove any global torch or modify /opt/rocm.
    urls=['https://repo.radeon.com/rocm/manylinux/rocm-rel-'+release+'/'+n+'-'+abi+'-'+abi+'-linux_x86_64.whl' for n in wheels]
    cmd=[str(py),'-m','pip','--isolated','--disable-pip-version-check','install','--no-input','--index-url','https://pypi.org/simple','--only-binary=:all:','numpy==1.26.4',*urls]
    subprocess.run(cmd,check=True,timeout=3600)
    # AMD WSL guidance uses the installed WSL-compatible HSA runtime instead of
    # bundled libhsa. Restrict changes to this private venv, only if runtime exists.
    lib=Path('/opt/rocm/lib/libhsa-runtime64.so.1')
    if not lib.is_file():return blocked('WSL-compatible HSA runtime not found')
    for p in v.glob('lib/python*/site-packages/torch/lib/libhsa-runtime64.so*'):
        p.unlink()
    info['privatePython']=str(py);write()
    print('QA_WSL_PYTHON='+str(py),flush=True);return 0
if __name__=='__main__':
    try:sys.exit(main())
    except Exception as e:print('WSL preparation failed:',e,flush=True);sys.exit(1)
