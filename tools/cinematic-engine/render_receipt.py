"""Delivery receipt contract: ties one verified render to declared native/reconstructed provenance.

Fails closed. A receipt never grants approval, rights clearance, catalogue admission or installation.
"""
import hashlib, math, re, stat
from pathlib import Path

SHA256 = re.compile(r"[0-9a-f]{64}")
KEYS = {"nativeWidth", "nativeHeight", "nativeFps", "upscaler", "interpolator", "aiModel", "claimedUniqueSeconds", "sources"}

def _tool(value, label):
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {"name", "revision", "license"} or not all(isinstance(v, str) and v.strip() for v in value.values()):
        raise ValueError(label + " requires name, revision and license")
    return dict(value)

def build_receipt(report, media, provenance):
    if not isinstance(report, dict) or type(report.get("schema")) is not int or report["schema"] != 1 or report.get("technicalVerdict") != "PASS" or report.get("failures") != []:
        raise ValueError("only a technically passing temporal report can be packaged")
    out = report.get("expected")
    metrics = report.get("metrics")
    if (not isinstance(out, dict) or not isinstance(metrics, dict)
            or any(type(out.get(k)) is not int or out[k] <= 0 for k in ("width", "height", "fps", "seconds", "frames"))
            or out["frames"] != out["fps"] * out["seconds"]
            or type(metrics.get("decodedFrames")) is not int or metrics["decodedFrames"] != out["frames"]):
        raise ValueError("invalid or inconsistent temporal report profile")
    unique = metrics.get("uniqueSeconds")
    if type(unique) not in (int, float) or not math.isfinite(unique) or not 0 < unique <= out["seconds"] + 1e-6:
        raise ValueError("invalid measured unique duration")
    media = Path(media).absolute()
    for part in (media, *media.parents):
        if part.is_symlink() or (part.exists() and getattr(part.stat(), "st_file_attributes", 0) & 1024):
            raise ValueError("unsafe media path")
    if not media.is_file() or not stat.S_ISREG(media.stat().st_mode):
        raise ValueError("media must be a regular file")
    if type(report.get("bytes")) is not int or report["bytes"] <= 0 or media.stat().st_size != report["bytes"]:
        raise ValueError("media size differs from temporal report")
    with media.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if digest != report.get("mediaSHA256"):
        raise ValueError("media differs from the verified bytes")
    if not isinstance(provenance, dict) or set(provenance) != KEYS:
        raise ValueError("provenance keys must be exactly " + ", ".join(sorted(KEYS)))
    native = [provenance[k] for k in ("nativeWidth", "nativeHeight", "nativeFps")]
    if any(type(v) is not int or v <= 0 for v in native):
        raise ValueError("invalid native profile")
    upscaler = _tool(provenance["upscaler"], "upscaler")
    interpolator = _tool(provenance["interpolator"], "interpolator")
    model = _tool(provenance["aiModel"], "aiModel")
    upscaled = native[0] < out["width"] or native[1] < out["height"]
    interpolated = native[2] < out["fps"]
    if upscaled != (upscaler is not None):
        raise ValueError("upscaler declaration contradicts native dimensions")
    if interpolated != (interpolator is not None):
        raise ValueError("interpolator declaration contradicts native frame rate")
    claimed = provenance["claimedUniqueSeconds"]
    if type(claimed) not in (int, float) or not math.isfinite(claimed) or not 0 < claimed <= unique + 1e-6:
        raise ValueError("claimed unique duration exceeds the measured unique duration")
    sources = provenance["sources"]
    if not isinstance(sources, list) or not sources:
        raise ValueError("at least one source is required")
    for s in sources:
        if (not isinstance(s, dict) or set(s) != {"sha256", "license", "rights"} or not isinstance(s["sha256"], str) or not SHA256.fullmatch(s["sha256"])
                or not isinstance(s["license"], str) or not s["license"].strip() or s["rights"] not in ("cleared", "pending")):
            raise ValueError("source requires sha256, license and rights cleared|pending")
    return {
        "schema": 1, "mediaSHA256": digest, "output": dict(out),
        "resolutionProvenance": "reconstructed" if upscaled else "native",
        "frameRateProvenance": "interpolated" if interpolated else "native",
        "nativeProfile": {"width": native[0], "height": native[1], "fps": native[2]},
        "upscaler": upscaler, "interpolator": interpolator, "aiModel": model,
        "measuredUniqueSeconds": unique, "claimedUniqueSeconds": claimed,
        "sources": [dict(s) for s in sources],
        "declaredRightsPending": any(s["rights"] == "pending" for s in sources),
        "rightsReviewed": False, "visualReviewApproved": False, "approved": False, "installerEligible": False,
    }
