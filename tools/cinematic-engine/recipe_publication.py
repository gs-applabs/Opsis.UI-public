"""Publish recipe outputs only after render session and all validation succeed."""
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from safe_runner import require_new_paths,publish_outputs

@contextmanager
def staged_recipe(path,preview=False):
    path=Path(path)
    if path.suffix.lower()!='.webm' or type(preview) is not bool:
        raise ValueError('invalid recipe output')
    suffixes=('.jpg',) if preview else ('.webp','.json','.webm')
    destinations=[path.with_suffix(s) for s in suffixes]
    require_new_paths(destinations)
    path.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(prefix='.opsis-recipe-',dir=path.parent) as tmp:
        staged=Path(tmp)/path.name
        yield staged
        sources=[staged.with_suffix(s) for s in suffixes]
        if any(p.is_symlink() or not p.is_file() or p.stat().st_size==0 for p in sources):
            raise RuntimeError('missing or empty staged recipe output')
        publish_outputs(zip(sources,destinations))
