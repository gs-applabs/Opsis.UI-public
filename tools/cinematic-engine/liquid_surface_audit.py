"""Bounded geometry diagnostic of a baked liquid surface, not a CFD certificate."""
import numpy as np


def sample_frames(count):
    if type(count) is not int or not 4 <= count <= 120:
        raise ValueError('invalid audit frame count')
    return sorted({1 + round((count - 1) * i / 7) for i in range(8)})


def audit_mesh(vertices, faces, *, rays=15):
    v = np.asarray(vertices, dtype=np.float64)
    f = np.asarray(faces)
    if (v.ndim != 2 or v.shape[1] != 3 or len(v) > 150000 or
            f.ndim != 2 or f.shape[1] != 3 or len(f) > 300000 or
            f.dtype.kind not in 'iu' or not np.isfinite(v).all() or
            np.max(np.abs(v), initial=0) > 1e5 or type(rays) is not int or not 5 <= rays <= 25):
        raise ValueError('invalid liquid mesh audit budget')
    if f.size and (int(f.min()) < 0 or int(f.max()) >= len(v)):
        raise ValueError('invalid liquid mesh index')
    if not len(f):
        return {'vertices': len(v), 'triangles': 0, 'empty': True, 'closedOriented': False,
                'volume': None, 'sameComponentMultiIntervalRays': 0, 'multiIntervalRays': 0,
                'validRays': 0, 'ambiguousRays': 0, 'oddCrossingRays': 0, 'hitRays': 0}
    f = f.astype(np.int64, copy=False)
    p = v[f]
    lo = p.min(axis=(0, 1)); hi = p.max(axis=(0, 1)); span = hi-lo
    scale = max(float(span.max()), 1e-12)
    norm = (p-lo)/scale
    a, b, c = np.moveaxis(norm, 1, 0)
    u = b-a; w = c-a
    normal = np.cross(u, w)
    degenerate = np.linalg.norm(normal, axis=1) <= 1e-14
    edges = f[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2)
    canonical = np.sort(edges, axis=1)
    _, ids, counts = np.unique(canonical, axis=0, return_inverse=True, return_counts=True)
    directions = np.where(edges[:,0] < edges[:,1], 1, -1)
    net = np.bincount(ids, weights=directions)
    boundary = int(np.count_nonzero(counts == 1)); nonmanifold = int(np.count_nonzero(counts > 2))
    inconsistent = int(np.count_nonzero((counts == 2) & (net != 0)))
    closed = bool(not boundary and not nonmanifold and not inconsistent and not degenerate.any())
    # Components are vertex-connected; topology/volume evidence is diagnostic,
    # not proof of a globally non-self-intersecting solid.
    parent = list(range(len(v)))
    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]; i = parent[i]
        return i
    for i, j in np.unique(canonical, axis=0):
        x, y = root(int(i)), root(int(j))
        if x != y: parent[max(x, y)] = min(x, y)
    components = np.array([root(int(i)) for i in f[:,0]], dtype=np.int64)
    unique_components, component_ids = np.unique(components, return_inverse=True)
    signed = np.einsum('ij,ij->i', a, np.cross(b,c))/6 * scale**3
    component_volumes = np.bincount(component_ids, weights=signed)
    volume = float(np.abs(component_volumes).sum()) if closed else None
    # Vertical rays in Z. Test interior intersections only. Rays hitting shared
    # edges, coincident surfaces, or grazing projected faces are marked ambiguous.
    boxlo = norm[:,:,:2].min(axis=1); boxhi = norm[:,:,:2].max(axis=1)
    det = u[:,0]*w[:,1]-u[:,1]*w[:,0]
    valid = ambiguous = odd = hits = multi = same = 0
    if min(span[:2]) > 1e-12:
        for iy in range(rays):
            for ix in range(rays):
                x = (ix+.371)*span[0]/(rays*scale); y = (iy+.613)*span[1]/(rays*scale)
                q = np.array([x,y])
                candidates = np.flatnonzero(np.all(q >= boxlo-1e-12,axis=1) & np.all(q <= boxhi+1e-12,axis=1))
                # Conservative rejection of rays on near-edge-on projected faces.
                if np.any(np.abs(det[candidates]) <= 1e-14):
                    ambiguous += 1; continue
                if not len(candidates):
                    valid += 1; continue
                k = candidates; delta = q-a[k,:2]
                s = (delta[:,0]*w[k,1]-delta[:,1]*w[k,0])/det[k]
                t = (u[k,0]*delta[:,1]-u[k,1]*delta[:,0])/det[k]
                within = (s >= -1e-10)&(t >= -1e-10)&(s+t <= 1+1e-10)
                edge = within & ((s <= 1e-10)|(t <= 1e-10)|(s+t >= 1-1e-10))
                if np.any(edge): ambiguous += 1; continue
                k = k[within]; s = s[within]; t = t[within]
                z = a[k,2]+s*u[k,2]+t*w[k,2]
                order = np.argsort(z); z = z[order]; k = k[order]
                if np.any(np.diff(z) <= 1e-9): ambiguous += 1; continue
                valid += 1
                if len(k): hits += 1
                if len(k)%2: odd += 1
                if len(k)>=4: multi += 1
                if closed and len(k)>=4:
                    _, n = np.unique(components[k], return_counts=True)
                    if np.any(n>=4) and not np.any(n%2): same += 1
    return {'vertices':len(v), 'triangles':len(f), 'empty':False,
            'boundsMin':lo.tolist(), 'boundsMax':hi.tolist(),
            'boundaryEdges':boundary, 'nonmanifoldEdges':nonmanifold,
            'inconsistentWindingEdges':inconsistent, 'degenerateTriangles':int(degenerate.sum()),
            'vertexConnectedComponents':len(unique_components), 'closedOriented':closed,
            'volume':volume, 'rayGrid':rays, 'validRays':valid, 'ambiguousRays':ambiguous,
            'oddCrossingRays':odd, 'hitRays':hits, 'multiIntervalRays':multi,
            'sameComponentMultiIntervalRays':same}


def verify_surface_audit(doc, info):
    """Fail closed when an explicitly requested native audit is incomplete."""
    if not doc.get('surface_audit', False): return
    actual = info.get('surfaceAudit')
    if not isinstance(actual, dict) or actual.get('scope') != 'baked mesh geometry only' or actual.get('physicalValidation') is not False or actual.get('overturningCertified') is not False:
        raise ValueError('missing bounded liquid surface audit')
    rows = actual.get('samples')
    if not isinstance(rows, list) or not all(isinstance(r,dict) for r in rows) or [r.get('frame') for r in rows] != sample_frames(doc['frames']):
        raise ValueError('liquid audit sample coverage mismatch')
    for r in rows:
        for key in ('vertices','triangles','sameComponentMultiIntervalRays','multiIntervalRays','validRays','ambiguousRays','oddCrossingRays','hitRays'):
            if type(r.get(key)) is not int or r[key]<0: raise ValueError('invalid liquid audit count: '+key)
        if type(r.get('closedOriented')) is not bool or type(r.get('empty')) is not bool:
            raise ValueError('invalid liquid audit flags')
        if not 0<=r['sameComponentMultiIntervalRays']<=r['multiIntervalRays']<=r['hitRays']<=r['validRays'] or r['oddCrossingRays']>r['hitRays']:
            raise ValueError('invalid liquid ray accounting')
        if r['closedOriented']:
            if type(r.get('volume')) not in (int,float) or not np.isfinite(r['volume']) or r['volume']<0 or r['empty']:
                raise ValueError('invalid closed liquid volume')
        elif r.get('volume') is not None or r['sameComponentMultiIntervalRays']:
            raise ValueError('open mesh cannot certify volume or component intervals')
    if not any(r['triangles']>0 for r in rows): raise ValueError('all sampled liquid surfaces empty')
