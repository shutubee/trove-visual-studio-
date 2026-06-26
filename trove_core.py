import io
from typing import List, Dict, Any

import numpy as np
import pandas as pd
from PIL import Image, ImageOps, ImageEnhance


def image_to_bytes(image: Image.Image, image_format: str = "PNG") -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format=image_format)
    return buffer.getvalue()


def dataframe_to_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8")


def resize_crop(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    image = image.convert("RGB")
    return ImageOps.fit(image, size, method=Image.Resampling.LANCZOS)


def build_tile_board(
    images: List[Image.Image],
    rows: int = 3,
    cols: int = 4,
    tile_px: int = 220,
    gap: int = 10,
    background=(245, 245, 245),
) -> Image.Image:
    if not images:
        raise ValueError("At least one image is required.")

    width = cols * tile_px + (cols + 1) * gap
    height = rows * tile_px + (rows + 1) * gap

    board = Image.new("RGB", (width, height), background)

    idx = 0
    for r in range(rows):
        for c in range(cols):
            tile = resize_crop(images[idx % len(images)], (tile_px, tile_px))
            x = gap + c * (tile_px + gap)
            y = gap + r * (tile_px + gap)
            board.paste(tile, (x, y))
            idx += 1

    return board


def analyse_tile_defects(image: Image.Image) -> Dict[str, Any]:
    """
    Lightweight showroom-side defect screening.

    This does not replace ceramic lab inspection.
    It flags visible risks from image statistics:
    - blur / low sharpness
    - low contrast
    - very dark or overexposed photo
    - high edge noise
    - uneven surface tone
    """

    img = image.convert("RGB").resize((256, 256))
    arr = np.asarray(img).astype(np.float32)

    gray = np.mean(arr, axis=2)

    brightness = float(np.mean(gray))
    contrast = float(np.std(gray))

    # Simple gradient estimate
    gx = np.diff(gray, axis=1)
    gy = np.diff(gray, axis=0)

    edge_intensity = float((np.mean(np.abs(gx)) + np.mean(np.abs(gy))) / 2)

    # Sharpness proxy using second difference
    laplace_like = (
        -4 * gray[1:-1, 1:-1]
        + gray[:-2, 1:-1]
        + gray[2:, 1:-1]
        + gray[1:-1, :-2]
        + gray[1:-1, 2:]
    )
    sharpness = float(np.var(laplace_like))

    # Uneven tone estimate from block brightness
    blocks = []
    block_size = 64
    for y in range(0, 256, block_size):
        for x in range(0, 256, block_size):
            block = gray[y:y + block_size, x:x + block_size]
            blocks.append(np.mean(block))

    tone_unevenness = float(np.std(blocks))

    possible_issues = []
    score = 100

    if sharpness < 40:
        possible_issues.append("Image may be blurry; retake sample photo")
        score -= 20

    if contrast < 25:
        possible_issues.append("Low contrast; surface pattern may not be visible")
        score -= 12

    if brightness < 55:
        possible_issues.append("Photo appears too dark")
        score -= 12

    if brightness > 210:
        possible_issues.append("Photo appears overexposed")
        score -= 12

    if edge_intensity > 28:
        possible_issues.append("High edge noise; possible scratches, cracks, grout lines or busy texture")
        score -= 15

    if tone_unevenness > 28:
        possible_issues.append("Uneven tone; possible stain, shadow, patchiness or lighting issue")
        score -= 15

    if not possible_issues:
        possible_issues.append("No major visible issue detected from image")

    score = max(0, min(100, score))

    if score >= 80:
        risk_level = "Low"
    elif score >= 55:
        risk_level = "Medium"
    else:
        risk_level = "High"

    return {
        "quality_score": int(score),
        "risk_level": risk_level,
        "brightness": round(brightness, 2),
        "contrast": round(contrast, 2),
        "edge_intensity": round(edge_intensity, 2),
        "sharpness": round(sharpness, 2),
        "tone_unevenness": round(tone_unevenness, 2),
        "possible_issues": possible_issues,
    }


def make_repeating_texture(tile_image: Image.Image, size: tuple[int, int], tile_size: int = 180) -> Image.Image:
    tile = resize_crop(tile_image, (tile_size, tile_size))
    texture = Image.new("RGB", size)

    for y in range(0, size[1], tile_size):
        for x in range(0, size[0], tile_size):
            texture.paste(tile, (x, y))

    return texture


def create_room_visual(
    room_image: Image.Image,
    tile_image: Image.Image,
    opacity: float = 0.45,
    area: str = "Floor / lower half",
) -> Image.Image:
    room = room_image.convert("RGB")
    w, h = room.size

    texture = make_repeating_texture(tile_image, (w, h), tile_size=max(90, w // 6))

    mask = Image.new("L", (w, h), 0)

    if area == "Floor / lower half":
        y_start = int(h * 0.52)
        for y in range(y_start, h):
            alpha = int(255 * opacity * ((y - y_start) / max(1, h - y_start)))
            alpha = max(int(255 * opacity * 0.35), alpha)
            for x in range(w):
                mask.putpixel((x, y), alpha)

    elif area == "Back wall / middle band":
        y1 = int(h * 0.20)
        y2 = int(h * 0.68)
        alpha = int(255 * opacity)
        for y in range(y1, y2):
            for x in range(int(w * 0.08), int(w * 0.92)):
                mask.putpixel((x, y), alpha)

    else:
        alpha = int(255 * opacity)
        mask = Image.new("L", (w, h), alpha)

    # Slightly soften texture so visualizer looks more concept-board-like
    texture = ImageEnhance.Contrast(texture).enhance(0.85)
    visual = Image.composite(texture, room, mask)

    return visual


def calculate_quotation(df: pd.DataFrame, gst_rate: float = 18.0) -> Dict[str, Any]:
    working = df.copy()

    required = ["item", "area_sqft", "rate_per_sqft", "quantity_boxes"]

    for col in required:
        if col not in working.columns:
            raise ValueError(f"Missing required column: {col}")

    working["area_sqft"] = pd.to_numeric(working["area_sqft"], errors="coerce").fillna(0)
    working["rate_per_sqft"] = pd.to_numeric(working["rate_per_sqft"], errors="coerce").fillna(0)
    working["quantity_boxes"] = pd.to_numeric(working["quantity_boxes"], errors="coerce").fillna(0)

    working["line_total"] = working["area_sqft"] * working["rate_per_sqft"]

    subtotal = float(working["line_total"].sum())
    gst_amount = subtotal * gst_rate / 100
    grand_total = subtotal + gst_amount

    return {
        "items": working,
        "subtotal": subtotal,
        "gst_amount": gst_amount,
        "grand_total": grand_total,
    }