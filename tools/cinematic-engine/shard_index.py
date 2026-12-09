"""Validate local Diffusers/Transformers safetensors shard inventories before inference."""
import json,struct
from pathlib import Path
from tensor_structure import inspect_safetensors,unique_object,MAX_HEADER


def verify_shard_indexes(root,files):
    root=Path(root);files=set(files);reports={}
    for rel in sorted(files):
        if not rel.endswith('.safetensors.index.json'):continue
        p=root/rel
        if p.stat().st_size>16*1024**2:raise ValueError('shard index byte budget')
        doc=json.loads(p.read_text(encoding='utf-8'),object_pairs_hook=unique_object)
        mapping=doc.get('weight_map') if isinstance(doc,dict) else None
        if not isinstance(mapping,dict) or not 1<=len(mapping)<=200000:raise ValueError('invalid shard mapping')
        expected={}
        for name,shard in mapping.items():
            if not name or not isinstance(shard,str) or not shard.endswith('.safetensors') or '/' in shard or '\\' in shard or ':' in shard or shard.startswith('.'):
                raise ValueError('unsafe shard reference')
            path=(Path(rel).parent/shard).as_posix()
            if path not in files:raise ValueError('missing indexed shard')
            expected.setdefault(path,set()).add(name)
        total=0
        for path,names in expected.items():
            p=root/path;inspect_safetensors(p)
            with p.open('rb') as f:
                n=struct.unpack('<Q',f.read(8))[0]
                if not 2<=n<=MAX_HEADER:raise ValueError('invalid shard header')
                h=json.loads(f.read(n),object_pairs_hook=unique_object)
            actual=set(h)-{'__metadata__'}
            if actual!=names:raise ValueError('shard tensor inventory mismatch: '+path)
            total+=sum(h[name]['data_offsets'][1]-h[name]['data_offsets'][0] for name in actual)
        meta=doc.get('metadata',{})
        if not isinstance(meta,dict):raise ValueError('invalid shard metadata')
        if 'total_size' in meta and (type(meta['total_size']) is not int or meta['total_size']!=total):raise ValueError('shard total_size mismatch')
        reports[rel]={'shards':len(expected),'tensors':len(mapping),'tensorBytes':total}
    return reports
