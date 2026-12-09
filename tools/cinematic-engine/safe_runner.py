"""Bounded subprocess execution for the local test runner."""
import os, signal, subprocess, sys
from pathlib import Path

def stop_child(proc):
    """Stop only a child launched by this runner and its process group/tree."""
    if proc.poll() is not None:
        return
    if os.name=="nt":
        try:
            subprocess.run(["taskkill","/PID",str(proc.pid),"/T","/F"],
                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10,check=False)
        except (OSError,subprocess.TimeoutExpired):
            pass
    else:
        try:os.killpg(proc.pid,signal.SIGKILL)
        except ProcessLookupError:pass
    if proc.poll() is None:proc.kill()
    proc.wait(timeout=10)

def bounded(cmd,cwd,log,timeout,cpu_only=False):
    env=os.environ.copy()
    env.update({"PYTHONUNBUFFERED":"1","PYTHONDONTWRITEBYTECODE":"1",
                "OMP_NUM_THREADS":"2","OPENBLAS_NUM_THREADS":"2","MKL_NUM_THREADS":"2",
                "NUMEXPR_NUM_THREADS":"2"})
    if cpu_only:
        env.update({"CUDA_VISIBLE_DEVICES":"","HIP_VISIBLE_DEVICES":"","ROCR_VISIBLE_DEVICES":"","OPSIS_CPU_ONLY":"1"})
    opts={"creationflags":subprocess.CREATE_NEW_PROCESS_GROUP|subprocess.BELOW_NORMAL_PRIORITY_CLASS} if os.name=="nt" else {"start_new_session":True}
    log=Path(log)
    with log.open("xb") as f:
        proc=subprocess.Popen(cmd,cwd=cwd,env=env,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,**opts)
        try:
            code=proc.wait(timeout=timeout)
        except (subprocess.TimeoutExpired,KeyboardInterrupt):
            stop_child(proc)
            raise
    # Preserve complete logs on disk; cap memory use when reporting.
    with log.open("rb") as f:
        f.seek(max(0,log.stat().st_size-1024*1024))
        stdout=f.read().decode("utf-8",errors="replace")
    return subprocess.CompletedProcess(cmd,code,stdout,"")

def atomic_json(path,doc):
    import json
    p=Path(path);tmp=p.with_suffix(".tmp")
    with tmp.open("w",encoding="utf-8") as f:
        json.dump(doc,f,indent=2);f.write("\n");f.flush()
    os.replace(tmp,p)

def require_new_paths(paths):
    for path in map(Path,paths):
        if path.exists() or path.is_symlink():
            raise FileExistsError("Refusing to overwrite: "+str(path))

def publish_outputs(pairs):
    """Same-volume hard links provide no-clobber publication; fail closed if unsupported."""
    pairs=[(Path(src),Path(dst)) for src,dst in pairs]
    require_new_paths(dst for _,dst in pairs)
    done=[]
    try:
        for src,dst in pairs:
            os.link(src,dst)
            done.append((src,dst))
    except BaseException:
        for src,dst in reversed(done):
            try:
                if dst.samefile(src):dst.unlink()
            except OSError:pass
        raise
