import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .config import (
    APP_DIR,
    LAUNCHER_PATH,
)


# ---- Custom media validation and loading-screen replacement ---------------
# Video file types accepted by the existing loading-screen validation.
MEDIA_VIDEO_EXTENSIONS = {'.wmv', '.mp4', '.avi', '.bik', '.bk2', '.mkv', '.mov'}


# Signature bytes used to recognize the supported ASF/WMV file header.
ASF_HEADER = bytes.fromhex('3026b2758e66cf11a6d900aa0062ce6c')


# ---- Built-in media conversion --------------------------------------------
# Image file extensions accepted by the media conversion controls.
MEDIA_IMAGE_EXTENSIONS = {'.png', '.jpg', '.jpeg', '.bmp', '.webp', '.tga', '.tif', '.tiff', '.gif', '.avif'}


MEDIA_INPUT_EXTENSIONS = MEDIA_IMAGE_EXTENSIONS | {'.mp4', '.wmv', '.mov', '.mkv', '.avi', '.webm', '.m4v'}


# Find an available video/image encoder executable.
def find_nexora_media_engine():
    roots = [APP_DIR, LAUNCHER_PATH.parent,
             Path(getattr(sys, '_MEIPASS', APP_DIR))]
    for root in roots:
        bundled = root / 'tools' / 'ffmpeg.exe'
        if bundled.is_file():
            return str(bundled)
        binaries = root / 'tools' / 'media-runtime' / 'imageio_ffmpeg' / 'binaries'
        for path in sorted(binaries.glob('ffmpeg*.exe')):
            if path.is_file():
                return str(path)
    return shutil.which('ffmpeg') or ''


# Run the media encoder process while monitoring cancellation.
def _nexora_run_encoder(engine, arguments, cancel):
    if not engine:
        raise RuntimeError('The bundled video converter is missing. Keep the tools folder beside Nexora.')
    if cancel.is_set():
        raise InterruptedError('Conversion cancelled.')
    with tempfile.TemporaryFile(mode='w+b') as errors:
        process = subprocess.Popen(
            [engine, '-hide_banner', '-loglevel', 'error', '-nostdin', '-y', *arguments],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=errors,
            creationflags=0x08000000 if sys.platform == 'win32' else 0)
        try:
            while process.poll() is None:
                if cancel.wait(0.15):
                    raise InterruptedError('Conversion cancelled.')
            if cancel.is_set():
                raise InterruptedError('Conversion cancelled.')
            if process.returncode:
                errors.seek(0, 2)
                errors.seek(max(0, errors.tell() - 1600))
                detail = errors.read().decode('utf-8', errors='replace').strip()
                raise RuntimeError(detail or f'Video conversion failed (exit code {process.returncode}).')
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


# Allocate a temporary media output beside its final destination.
def _nexora_media_temp(destination, suffix):
    # Create beside the exported file, inheriting its folder's access rights.
    # Moving files out of a private temp directory can make them inaccessible
    # to Windows Photos when Nexora is elevated.
    import secrets
    path = Path(destination).parent / ('.nexora-' + secrets.token_hex(12) + suffix)
    with path.open('xb'):
        pass
    return path


# Convert an image or video into the selected ARK-compatible output.
def convert_nexora_media(source, destination, purpose, output_format, size, engine, cancel, keep_audio=True):
    """Convert locally; never overwrite the source or a pre-existing export."""
    from PIL import Image, ImageOps, UnidentifiedImageError
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if not source.is_file():
        raise ValueError('The selected input file was moved or deleted.')
    if source == destination:
        raise ValueError('The converted file must have a different filename from the original.')
    if purpose not in ('loading', 'sky', 'background'):
        raise ValueError('Unknown conversion target.')
    allowed = ('wmv',) if purpose == 'loading' else ('png', 'jpg')
    if output_format not in allowed or destination.suffix.lower() != '.' + output_format:
        raise ValueError('The output format does not match this custom media target.')
    if size not in (None, 1024, 2048, 4096):
        raise ValueError('Unsupported image size.')
    if destination.exists():
        raise FileExistsError('An output with this name already exists. Choose another name.')
    if cancel.is_set():
        raise InterruptedError('Conversion cancelled.')
    temporary = []
    try:
        result = _nexora_media_temp(destination, '.' + output_format)
        temporary.append(result)
        if purpose == 'loading':
            arguments = []
            still = False
            input_path = source
            if source.suffix.lower() in MEDIA_IMAGE_EXTENSIONS:
                try:
                    with Image.open(source) as original:
                        if not getattr(original, 'is_animated', False):
                            frame = _nexora_media_temp(destination, '.png')
                            temporary.append(frame)
                            ImageOps.exif_transpose(original).convert('RGBA').save(frame, 'PNG')
                            input_path, still = frame, True
                except (UnidentifiedImageError, OSError):
                    pass
            if still:
                arguments += ['-loop', '1']
            elif source.suffix.lower() == '.gif':
                arguments += ['-ignore_loop', '1']
            arguments += ['-i', str(input_path), '-map', '0:v:0']
            if keep_audio:
                arguments += ['-map', '0:a:0?', '-c:a', 'wmav2', '-b:a', '192k', '-ac', '2', '-ar', '44100']
            else:
                arguments += ['-an']
            arguments += ['-vf', 'scale=1920:1080:force_original_aspect_ratio=decrease:force_divisible_by=2,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1',
                          '-r', '30', '-c:v', 'wmv2', '-b:v', '8M', '-pix_fmt', 'yuv420p', '-map_metadata', '-1']
            if still:
                arguments += ['-t', '10']
            arguments += ['-f', 'asf', str(result)]
            _nexora_run_encoder(engine, arguments, cancel)
            validate_custom_media(result, 'loading')
        else:
            try:
                with Image.open(source) as original:
                    original.seek(0)
                    image = ImageOps.exif_transpose(original).convert('RGBA')
            except (UnidentifiedImageError, OSError):
                frame = _nexora_media_temp(destination, '.png')
                temporary.append(frame)
                _nexora_run_encoder(engine, ['-i', str(source), '-map', '0:v:0', '-frames:v', '1', str(frame)], cancel)
                with Image.open(frame) as original:
                    image = original.convert('RGBA')
            if cancel.is_set():
                raise InterruptedError('Conversion cancelled.')
            if size is not None:
                image = image.resize((size, size), Image.Resampling.LANCZOS)
            if output_format == 'jpg':
                flattened = Image.new('RGB', image.size, 'white')
                flattened.paste(image, mask=image.getchannel('A'))
                flattened.save(result, 'JPEG', quality=95, optimize=True)
            else:
                image.save(result, 'PNG')
            validate_custom_media(result, purpose)
        if cancel.is_set():
            raise InterruptedError('Conversion cancelled.')
        if not result.is_file() or result.stat().st_size == 0:
            raise RuntimeError('No converted file was produced.')
        # Windows rename refuses an existing destination, including one that
        # another process created while this conversion was running.
        os.rename(result, destination)
        return str(destination)
    finally:
        for path in temporary:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass


# Choose an output filename without colliding with reserved output names.
def nexora_media_output(directory, stem, purpose, output_format, reserved):
    directory = Path(directory)
    name = 'LoadingScreen' if purpose == 'loading' else stem + ('-sky' if purpose == 'sky' else '-inventory')
    path = directory / (name + '.' + output_format)
    counter = 2
    while path.exists() or str(path).casefold() in reserved:
        path = directory / f'{name}-{counter}.{output_format}'
        counter += 1
    reserved.add(str(path).casefold())
    return path


# Validate custom media.
def validate_custom_media(path, purpose):
    path = Path(path)
    if not path.is_file():
        raise ValueError('Choose an existing media file.')
    if purpose == 'loading':
        if path.suffix.lower() != '.wmv':
            raise ValueError('Choose a WMV video (.wmv). Use Browse to convert a different format.')
        with path.open('rb') as handle:
            if handle.read(16) != ASF_HEADER:
                raise ValueError('This file is not a WMV/ASF video. Convert it first; renaming the extension is not enough.')
    elif purpose in ('sky', 'background'):
        if path.suffix.lower() not in ('.png', '.jpg', '.jpeg'):
            raise ValueError('Choose a PNG or JPG image.')
        from PIL import Image
        with Image.open(path) as image:
            image.verify()
    else:
        raise ValueError('Unknown custom media target.')
    return str(path)


# Gamma > 1 brightens RGB while preserving alpha. 1 is unchanged.
def media_gamma_image(image, gamma):
    """Gamma > 1 brightens RGB while preserving alpha. 1 is unchanged."""
    gamma = float(gamma)
    if not math.isfinite(gamma) or not 0.25 <= gamma <= 4.0:
        raise ValueError('Sky gamma must be between 0.25 and 4.00.')
    image = image.convert('RGBA')
    if gamma == 1.0:
        return image
    lut = [round(255 * (v / 255.0) ** (1.0 / gamma)) for v in range(256)]
    red, green, blue, alpha = image.split()
    from PIL import Image
    return Image.merge('RGBA', (red.point(lut), green.point(lut), blue.point(lut), alpha))
