"""Create smaller build-only resources; original assets are never changed."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
from PIL import Image

VERSION = 1


def digest(path):
    value = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''): value.update(chunk)
    return value.hexdigest()


def compact_png(source, destination):
    with Image.open(source) as image:
        result = io.BytesIO()
        options = {'optimize': True, 'compress_level': 9}
        if image.info.get('icc_profile'): options['icc_profile'] = image.info['icc_profile']
        image.save(result, format='PNG', **options)
        data = result.getvalue()
        if len(data) >= source.stat().st_size:
            shutil.copy2(source, destination); return
        with Image.open(io.BytesIO(data)) as decoded:
            if image.convert('RGBA').tobytes() != decoded.convert('RGBA').tobytes():
                raise RuntimeError('Lossless image verification failed: ' + source.name)
        destination.write_bytes(data)


def compact_video(source, destination, ffmpeg):
    fit = 'scale=1280:720:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=lanczos'
    command = [str(ffmpeg), '-hide_banner', '-loglevel', 'error', '-nostdin', '-y', '-i', str(source),
               '-map', '0:v:0', '-an', '-vf', f'fps=30,{fit},format=yuv420p',
               '-c:v', 'libx264', '-preset', 'slow', '-crf', '24', '-profile:v', 'high', '-level:v', '4.1',
               '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709',
               '-threads', '2', '-movflags', '+faststart', '-map_metadata', '-1', str(destination)]
    result = subprocess.run(command, capture_output=True, text=True, timeout=600,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if result.returncode:
        raise RuntimeError(source.name + ': ' + result.stderr[-1600:])
    if not destination.is_file() or destination.stat().st_size < 1000:
        raise RuntimeError('No video was encoded: ' + source.name)
    if destination.stat().st_size >= source.stat().st_size:
        shutil.copy2(source, destination)


def prepare(project, output):
    project, output = project.resolve(), output.resolve()
    scratch = (project / 'work').resolve()
    if not output.is_relative_to(scratch) or output == scratch:
        raise ValueError('Package staging must be a subfolder of the project work directory.')
    sources = project / 'assets'
    ffmpeg = next((project / 'tools/media-runtime/imageio_ffmpeg/binaries').glob('ffmpeg*.exe'))
    output.mkdir(parents=True, exist_ok=True)
    manifest_path = output / 'manifest.json'
    try: old = json.loads(manifest_path.read_text(encoding='utf-8'))
    except (OSError, ValueError): old = {}
    old_files = old.get('files', {}) if old.get('version') == VERSION else {}
    files = sorted(p for p in sources.rglob('*') if p.is_file())

    def process(source):
        relative = source.relative_to(sources)
        destination = output / 'assets' / relative
        if not destination.resolve().is_relative_to(output): raise ValueError('Invalid resource path.')
        source_hash = digest(source)
        previous = old_files.get(relative.as_posix(), {})
        processor_version = 1
        if (previous.get('source_sha256') == source_hash and destination.is_file()
                and previous.get('processor_version', 1) == processor_version
                and digest(destination) == previous.get('output_sha256')):
            return relative, previous, 'cached'
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(destination.stem + '.encoding' + destination.suffix)
        try:
            if source.suffix.lower() == '.mp4':
                compact_video(source, temporary, ffmpeg)
            elif source.suffix.lower() == '.png': compact_png(source, temporary)
            else: shutil.copy2(source, temporary)
            os.replace(temporary, destination)
        finally:
            if temporary.exists(): temporary.unlink()
        return relative, {'source_sha256': source_hash, 'output_sha256': digest(destination),
                          'source_bytes': source.stat().st_size, 'output_bytes': destination.stat().st_size,
                          'processor_version': processor_version}, 'prepared'

    results = {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = {pool.submit(process, path): path for path in files}
        for job in as_completed(jobs):
            relative, entry, state = job.result()
            results[relative.as_posix()] = entry
            if relative.suffix.lower() == '.mp4':
                print(f'{state}: {relative} {entry["source_bytes"] / 2**20:.1f} -> {entry["output_bytes"] / 2**20:.1f} MiB', flush=True)
    # Only delete known obsolete generated files, always inside verified staging.
    for name in set(old_files) - set(results):
        obsolete = (output / 'assets' / name).resolve()
        if obsolete.is_relative_to(output / 'assets') and obsolete.is_file(): obsolete.unlink()
    manifest = {'version': VERSION, 'files': results}
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    before = sum(e['source_bytes'] for e in results.values())
    after = sum(e['output_bytes'] for e in results.values())
    print(f'Assets: {before / 2**20:.1f} -> {after / 2**20:.1f} MiB. Originals unchanged.', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--project', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    prepare(args.project, args.output)
