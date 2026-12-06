"""Explicit candidate-only entry point using the existing Cinematic scene registry."""
import argparse
import json
from pathlib import Path
from av1_candidate import encode_candidate, WIDTH, HEIGHT, DURATION


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument('--scene')
    source.add_argument('--recipe', type=Path)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--ffmpeg', type=Path, required=True)
    p.add_argument('--ffprobe', type=Path, required=True)
    p.add_argument('--adapter-index', type=int, default=0)
    p.add_argument('--gpu-consent', action='store_true')
    p.add_argument('--timeout', type=int, default=3600)
    p.add_argument('--fast-mechanical', action='store_true', help='opt-in exact-pixel candidate renderer')

    a = p.parse_args(argv)
    if not a.gpu_consent:
        p.error('explicit --gpu-consent is required')
    if not a.output.name.endswith('-AV1-CANDIDATE.webm'):
        p.error('output must end in -AV1-CANDIDATE.webm')
    for exe in (a.ffmpeg, a.ffprobe):
        if not exe.is_absolute() or not exe.is_file():
            p.error('existing absolute FFmpeg and FFprobe paths are required')
    if a.fast_mechanical and a.scene != '14-mechanical-time-r2':
        p.error('--fast-mechanical is supported only for 14-mechanical-time-r2')
    if a.fast_mechanical:
        from mechanical_fast import MechanicalFast
        scene = MechanicalFast(WIDTH, HEIGHT, DURATION)
    elif a.recipe:
        from plate import PlateScene
        scene = PlateScene(a.recipe, WIDTH, HEIGHT, DURATION)
    else:
        from scenes import SCENES
        if a.scene not in SCENES:
            p.error('unknown scene; select one existing scene ID')
        scene = SCENES[a.scene](WIDTH, HEIGHT, DURATION)
    return encode_candidate(scene, a.output, ffmpeg=a.ffmpeg, ffprobe=a.ffprobe,
                            adapter_index=a.adapter_index, consent=True, timeout=a.timeout)


if __name__ == '__main__':
    print(json.dumps(main(), indent=2))
