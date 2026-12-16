"""Bounded glTF triangle topology and KHR_materials_variants admission.
No new renderer, external resources or implicit material substitution.
"""
import numpy as np

MAX_FACE_BYTES = 128 * 1024**2
VARIANTS = "KHR_materials_variants"


def triangle_faces(indices, vertex_count, mode=4):
    """Expand supported glTF mesh modes to triangle lists, preserving strip winding."""
    if type(mode) is not int or mode not in (4, 5, 6):
        raise ValueError("unsupported primitive mode; triangles, strips and fans only")
    if type(vertex_count) is not int or vertex_count < 3:
        raise ValueError("invalid vertex count")
    raw = np.asarray(indices)
    if raw.ndim != 1 or raw.dtype.kind not in "iu" or len(raw) < 3:
        raise ValueError("invalid triangle indices")
    if np.any(raw < 0) or np.any(raw >= vertex_count):
        raise ValueError("triangle index out of bounds")
    if mode == 4 and len(raw) % 3:
        raise ValueError("incomplete triangle")
    count = len(raw)//3 if mode == 4 else len(raw)-2
    if count * 3 * 8 > MAX_FACE_BYTES:
        raise ValueError("triangle expansion exceeds size budget")
    raw = raw.astype(np.int64, copy=False)
    if mode == 4:
        return raw.reshape(-1, 3)
    faces = np.empty((count, 3), dtype=np.int64)
    if mode == 5:
        faces[:, 0], faces[:, 1], faces[:, 2] = raw[:-2], raw[1:-1], raw[2:]
        # Every odd triangle flips winding, including after degenerate connectors.
        faces[1::2, :2] = faces[1::2, :2][:, ::-1]
    else:
        faces[:, 0], faces[:, 1], faces[:, 2] = raw[0], raw[1:-1], raw[2:]
    return faces


def _index(value, count, label):
    if type(value) is not int or not 0 <= value < count:
        raise ValueError("invalid " + label + " index")
    return value


class MaterialVariants:
    """One explicit, immutable variant selection per GLB instance."""
    def __init__(self, doc, name=None):
        root = doc.get("extensions", {})
        if not isinstance(root, dict):
            raise ValueError("invalid glTF extensions")
        definition = root.get(VARIANTS)
        entries = [] if definition is None else definition.get("variants") if isinstance(definition, dict) else None
        if not isinstance(entries, list) or (VARIANTS in root and not entries):
            raise ValueError("invalid material variants")
        if VARIANTS in doc.get("extensionsRequired", []) and not entries:
            raise ValueError("required material variants definition missing")
        names = []
        for entry in entries:
            if not isinstance(entry, dict) or not isinstance(entry.get("name"), str) or not entry["name"]:
                raise ValueError("invalid material variant name")
            names.append(entry["name"])
        if name is not None and (not isinstance(name, str) or names.count(name) != 1):
            raise ValueError("unknown or ambiguous material variant name")
        selected = None if name is None else names.index(name)
        self._selected = {}
        for mesh in doc.get("meshes", []):
            for primitive in mesh.get("primitives", []):
                base = primitive.get("material")
                if base is not None:
                    _index(base, len(doc.get("materials", [])), "material")
                extensions = primitive.get("extensions", {})
                if not isinstance(extensions, dict):
                    raise ValueError("invalid primitive extensions")
                ext = extensions.get(VARIANTS)
                if ext is not None or VARIANTS in extensions:
                    mappings = ext.get("mappings") if isinstance(ext, dict) else None
                    if not entries or not isinstance(mappings, list) or not mappings:
                        raise ValueError("invalid material variant mappings")
                    seen = set()
                    for mapping in mappings:
                        if not isinstance(mapping, dict):
                            raise ValueError("invalid material variant mapping")
                        target = _index(mapping.get("material"), len(doc.get("materials", [])), "material")
                        variants = mapping.get("variants")
                        if not isinstance(variants, list) or not variants:
                            raise ValueError("empty material variant mapping")
                        for value in variants:
                            i = _index(value, len(entries), "variant")
                            if i in seen:
                                raise ValueError("duplicate material variant mapping")
                            seen.add(i)
                            if i == selected:
                                base = target
                self._selected[id(primitive)] = base

    def material_for(self, primitive):
        return self._selected[id(primitive)]
