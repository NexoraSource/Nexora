"""Automation screen reading, timing and coordinate helpers."""
from __future__ import annotations
from threading import Event

def antidote_read(region: tuple[int, int, int, int]) -> tuple[float | None, str]:
    """Grab the region and OCR the countdown. Returns (seconds or None, raw text)."""
    import re
    import pytesseract
    from PIL import ImageGrab, ImageOps
    img = ImageGrab.grab(bbox=region, all_screens=True).convert("L")
    img = img.resize((max(1, img.width * 3), max(1, img.height * 3)))
    img = ImageOps.invert(ImageOps.autocontrast(img))     # ARK timers are light on dark
    text = pytesseract.image_to_string(
        img, config="--psm 7 -c tessedit_char_whitelist=0123456789.:").strip()
    m = re.search(r"(\d+):(\d{1,2})", text)
    if m:
        return int(m.group(1)) * 60 + int(m.group(2)), text
    m = re.search(r"\d+(?:\.\d+)?", text)
    return (float(m.group(0)) if m else None), text


def medbrew_read(region: tuple[int, int, int, int]) -> tuple[float | None, str]:
    """Read the absolute current HP number from a numeric or current/max display."""
    import re
    import pytesseract
    from PIL import Image, ImageGrab, ImageOps
    image = ImageGrab.grab(bbox=region, all_screens=True).convert("L")
    image = ImageOps.autocontrast(image)
    image = image.resize(
        (max(1, image.width * 5), max(1, image.height * 5)), Image.Resampling.LANCZOS)
    readings = []
    configs = (
        "--psm 6 -c tessedit_char_whitelist=0123456789/%.,",
        "--psm 11 -c tessedit_char_whitelist=0123456789/%.,",
    )
    for candidate in (image, ImageOps.invert(image)):
        for config in configs:
            text = pytesseract.image_to_string(candidate, config=config).strip()
            if text and text not in readings:
                readings.append(text)
    for text in readings:
        fraction = re.search(r"(\d+(?:[.,]\d+)?)\s*/\s*(\d+(?:[.,]\d+)?)", text)
        if fraction:
            current = float(fraction.group(1).replace(",", "."))
            maximum = float(fraction.group(2).replace(",", "."))
            if maximum > 0 and current <= maximum:
                return current, text
        percent = re.search(r"\d+(?:[.,]\d+)?\s*%", text)
        if percent:
            continue
        values = re.findall(r"\d+(?:[.,]\d+)?", text)
        if len(values) >= 2:
            current = float(values[0].replace(",", "."))
            maximum = float(values[1].replace(",", "."))
            if maximum > 0 and current <= maximum:
                return current, text
        elif len(values) == 1:
            return float(values[0].replace(",", ".")), text
    return None, " | ".join(readings)


def steak_read(region: tuple[int, int, int, int]) -> tuple[float | None, str]:
    """Use the same proven countdown reader as Auto Antidote."""
    return antidote_read(region)


def wait_delay_ms(stop: Event, milliseconds: int) -> bool:
    """Wait an arbitrary nonnegative number of milliseconds in safe chunks."""
    remaining = max(0, int(milliseconds))
    while remaining:
        chunk = min(remaining, 1000)
        if stop.wait(chunk / 1000):
            return True
        remaining -= chunk
    return stop.is_set()


def take_all_scaled_position(bounds: tuple[int, int, int, int], x: int, y: int) -> tuple[int, int]:
    left,top,right,bottom=bounds
    width=max(1,right-left);height=max(1,bottom-top)
    return (left+round(max(0,min(1280,int(x)))*width/1280),
            top+round(max(0,min(720,int(y)))*height/720))
