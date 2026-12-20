"""
Phase 2 — Image preprocessing library.
All preprocessing functions are standalone and testable independently.
No application files are imported or modified.
"""

import cv2
import numpy as np
from PIL import Image, ImageOps, ImageFilter, ImageEnhance
from skimage.filters import threshold_sauvola, threshold_otsu
from skimage.restoration import denoise_tv_chambolle
from skimage.morphology import remove_small_objects, binary_dilation
from scipy.ndimage import label as scipy_label
import os


def pil_to_cv(img: Image.Image) -> np.ndarray:
    """PIL RGB → OpenCV BGR uint8."""
    return cv2.cvtColor(np.array(img.convert("RGB")), cv2.COLOR_RGB2BGR)


def cv_to_pil(arr: np.ndarray) -> Image.Image:
    """OpenCV BGR → PIL RGB."""
    if len(arr.shape) == 2:  # grayscale
        return Image.fromarray(arr)
    return Image.fromarray(cv2.cvtColor(arr, cv2.COLOR_BGR2RGB))


def to_gray_cv(img: Image.Image) -> np.ndarray:
    return cv2.cvtColor(np.array(img.convert("RGB")), cv2.COLOR_RGB2GRAY)


# ── 1. Deskewing ─────────────────────────────────────────────────────────────

def deskew(img: Image.Image, max_angle: float = 10.0) -> tuple[Image.Image, float]:
    """
    Detect and correct skew using Hough line transform.
    Returns (corrected_image, angle_degrees).
    max_angle: ignore detections beyond this — avoids flipping upright pages.
    """
    gray = to_gray_cv(img)
    # Adaptive threshold → binary
    _, bw = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    # Dilate to merge text into horizontal strips
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (30, 1))
    dilated = cv2.dilate(bw, kernel, iterations=1)
    # Find contours and their angles
    contours, _ = cv2.findContours(dilated, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    angles = []
    for cnt in contours:
        if cv2.contourArea(cnt) < 500:
            continue
        rect = cv2.minAreaRect(cnt)
        angle = rect[-1]
        # minAreaRect returns angle in [-90, 0); convert to [-45, 45)
        if angle < -45:
            angle += 90
        if abs(angle) < max_angle:
            angles.append(angle)
    if not angles:
        return img, 0.0
    median_angle = float(np.median(angles))
    if abs(median_angle) < 0.3:
        return img, 0.0
    h, w = gray.shape
    M = cv2.getRotationMatrix2D((w / 2, h / 2), median_angle, 1.0)
    rotated = cv2.warpAffine(np.array(img.convert("RGB")), M, (w, h),
                              flags=cv2.INTER_CUBIC,
                              borderMode=cv2.BORDER_CONSTANT,
                              borderValue=(255, 255, 255))
    return Image.fromarray(rotated), median_angle


# ── 2. Denoising ──────────────────────────────────────────────────────────────

def denoise_nlm(img: Image.Image, h: float = 10.0) -> Image.Image:
    """Non-local means denoising (OpenCV)."""
    bgr = pil_to_cv(img)
    denoised = cv2.fastNlMeansDenoisingColored(bgr, None, h, h, 7, 21)
    return cv_to_pil(denoised)


def denoise_gaussian(img: Image.Image, ksize: int = 3) -> Image.Image:
    """Gaussian blur for mild noise reduction."""
    bgr = pil_to_cv(img)
    blurred = cv2.GaussianBlur(bgr, (ksize, ksize), 0)
    return cv_to_pil(blurred)


def denoise_median(img: Image.Image, ksize: int = 3) -> Image.Image:
    """Median filter — good for salt-and-pepper noise."""
    gray = to_gray_cv(img)
    filtered = cv2.medianBlur(gray, ksize)
    return Image.fromarray(filtered)


# ── 3. Binarisation ───────────────────────────────────────────────────────────

def binarise_otsu(img: Image.Image) -> Image.Image:
    """Global Otsu thresholding."""
    gray = to_gray_cv(img)
    _, bw = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return Image.fromarray(bw)


def binarise_adaptive(img: Image.Image, block: int = 51, C: int = 10) -> Image.Image:
    """Adaptive (local) Gaussian thresholding."""
    gray = to_gray_cv(img)
    bw = cv2.adaptiveThreshold(gray, 255,
                                cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                cv2.THRESH_BINARY, block, C)
    return Image.fromarray(bw)


def binarise_sauvola(img: Image.Image, window: int = 25, k: float = 0.2) -> Image.Image:
    """Sauvola local thresholding — good for uneven illumination."""
    gray = to_gray_cv(img).astype(np.float32) / 255.0
    thresh = threshold_sauvola(gray, window_size=window, k=k)
    bw = (gray > thresh).astype(np.uint8) * 255
    return Image.fromarray(bw)


# ── 4. Contrast and sharpness ─────────────────────────────────────────────────

def enhance_contrast(img: Image.Image, factor: float = 1.5) -> Image.Image:
    """Pillow contrast enhancement."""
    return ImageEnhance.Contrast(img).enhance(factor)


def enhance_sharpness(img: Image.Image, factor: float = 2.0) -> Image.Image:
    """Pillow sharpness enhancement."""
    return ImageEnhance.Sharpness(img).enhance(factor)


def autocontrast(img: Image.Image, cutoff: int = 1) -> Image.Image:
    """Stretch histogram (autocontrast)."""
    return ImageOps.autocontrast(img.convert("RGB"), cutoff=cutoff)


def clahe(img: Image.Image, clip: float = 2.0, tile: int = 8) -> Image.Image:
    """CLAHE — adaptive histogram equalisation, good for local contrast."""
    gray = to_gray_cv(img)
    c = cv2.createCLAHE(clipLimit=clip, tileGridSize=(tile, tile))
    eq = c.apply(gray)
    return Image.fromarray(eq)


def unsharp_mask(img: Image.Image, radius: int = 2,
                  amount: float = 1.5, threshold: int = 3) -> Image.Image:
    """Unsharp masking via Pillow."""
    return img.filter(ImageFilter.UnsharpMask(radius=radius,
                                               percent=int(amount * 100),
                                               threshold=threshold))


# ── 5. Table-line detection and removal ───────────────────────────────────────

def detect_table_lines(img: Image.Image,
                        min_h_len: float = 0.3,
                        min_v_len: float = 0.1) -> tuple[np.ndarray, np.ndarray]:
    """
    Detect horizontal and vertical lines using morphological transforms.
    min_h_len / min_v_len: fraction of page width/height a line must span.
    Returns (h_mask, v_mask) as uint8 arrays (255 = line pixel).
    """
    gray = to_gray_cv(img)
    h, w = gray.shape
    _, bw = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)

    # Horizontal lines
    h_kernel = cv2.getStructuringElement(
        cv2.MORPH_RECT, (max(1, int(w * min_h_len)), 1))
    h_mask = cv2.morphologyEx(bw, cv2.MORPH_OPEN, h_kernel, iterations=2)

    # Vertical lines
    v_kernel = cv2.getStructuringElement(
        cv2.MORPH_RECT, (1, max(1, int(h * min_v_len))))
    v_mask = cv2.morphologyEx(bw, cv2.MORPH_OPEN, v_kernel, iterations=2)

    return h_mask, v_mask


def remove_table_lines(img: Image.Image,
                        min_h_len: float = 0.3,
                        min_v_len: float = 0.1,
                        dilate: int = 2,
                        inpaint: bool = True) -> tuple[Image.Image, np.ndarray]:
    """
    Remove table grid lines by inpainting.
    Returns (cleaned_image, line_mask).
    dilate: thicken the line mask slightly to cover anti-aliased edges.
    inpaint: use OpenCV inpaint to fill removed lines (vs. white fill).
    """
    h_mask, v_mask = detect_table_lines(img, min_h_len, min_v_len)
    line_mask = cv2.bitwise_or(h_mask, v_mask)

    if dilate > 0:
        k = cv2.getStructuringElement(cv2.MORPH_RECT, (dilate, dilate))
        line_mask = cv2.dilate(line_mask, k)

    bgr = pil_to_cv(img)
    if inpaint:
        cleaned = cv2.inpaint(bgr, line_mask, inpaintRadius=3,
                              flags=cv2.INPAINT_TELEA)
    else:
        # Fill with white
        cleaned = bgr.copy()
        cleaned[line_mask > 0] = 255

    return cv_to_pil(cleaned), line_mask


def line_coverage(h_mask: np.ndarray, v_mask: np.ndarray) -> dict:
    """Report what fraction of image pixels are detected as lines."""
    total = h_mask.size
    h_pct = round(np.sum(h_mask > 0) / total * 100, 2)
    v_pct = round(np.sum(v_mask > 0) / total * 100, 2)
    return {"horizontal_pct": h_pct, "vertical_pct": v_pct,
            "total_pct": round(h_pct + v_pct, 2)}


# ── 6. Table-region and cell-level segmentation ───────────────────────────────

def segment_table_cells(img: Image.Image,
                         min_cell_area: int = 1000) -> list[tuple[int, int, int, int]]:
    """
    Find rectangular table cells by detecting the grid structure.
    Returns list of (x, y, w, h) bounding boxes for cells, sorted top-to-bottom left-to-right.
    """
    h_mask, v_mask = detect_table_lines(img)
    grid = cv2.bitwise_or(h_mask, v_mask)
    # Dilate to close small gaps
    k = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    grid = cv2.dilate(grid, k, iterations=2)

    # Invert to find interior of cells
    img_arr = to_gray_cv(img)
    h, w = img_arr.shape
    cell_interior = cv2.bitwise_not(grid)

    contours, _ = cv2.findContours(cell_interior, cv2.RETR_CCOMP,
                                    cv2.CHAIN_APPROX_SIMPLE)
    cells = []
    for cnt in contours:
        x, y, cw, ch = cv2.boundingRect(cnt)
        area = cw * ch
        # Filter: ignore tiny regions and regions spanning full page (table background)
        if area < min_cell_area:
            continue
        if cw > w * 0.9 or ch > h * 0.9:
            continue
        cells.append((x, y, cw, ch))

    # Sort: top-to-bottom, left-to-right
    cells.sort(key=lambda c: (c[1] // 20, c[0]))
    return cells


def crop_cell(img: Image.Image, cell: tuple[int, int, int, int],
              padding: int = 4) -> Image.Image:
    """Crop one cell from the image with padding."""
    x, y, w, h = cell
    W, H = img.size
    left = max(0, x - padding)
    top = max(0, y - padding)
    right = min(W, x + w + padding)
    bottom = min(H, y + h + padding)
    return img.crop((left, top, right, bottom))


# ── 7. Scale / upscale ────────────────────────────────────────────────────────

def upscale(img: Image.Image, target_dpi: int = 300,
            source_dpi: int = 200) -> Image.Image:
    """Scale image up by DPI ratio using Lanczos resampling."""
    if target_dpi == source_dpi:
        return img
    factor = target_dpi / source_dpi
    new_w = int(img.width * factor)
    new_h = int(img.height * factor)
    return img.resize((new_w, new_h), Image.LANCZOS)


# ── 8. Pipeline combinations ──────────────────────────────────────────────────

def pipeline_A(img: Image.Image) -> Image.Image:
    """
    Baseline enhancement: autocontrast + unsharp mask.
    Lightweight, no structural changes.
    """
    img = autocontrast(img)
    img = unsharp_mask(img)
    return img


def pipeline_B(img: Image.Image) -> Image.Image:
    """
    Line removal + Sauvola binarisation.
    Targets table-heavy Arabic invoices.
    """
    img, _ = remove_table_lines(img, min_h_len=0.25, min_v_len=0.08, dilate=2)
    img = binarise_sauvola(img).convert("RGB")
    return img


def pipeline_C(img: Image.Image) -> Image.Image:
    """
    Line removal + adaptive threshold + median denoise.
    """
    img, _ = remove_table_lines(img, min_h_len=0.25, min_v_len=0.08, dilate=3,
                                  inpaint=True)
    img = binarise_adaptive(img, block=35, C=8).convert("RGB")
    img = denoise_median(img).convert("RGB")
    return img


def pipeline_D(img: Image.Image) -> Image.Image:
    """
    CLAHE + Otsu binarisation.
    Good for uneven scan illumination.
    """
    img = clahe(img).convert("RGB")
    img = binarise_otsu(img).convert("RGB")
    return img


def pipeline_E(img: Image.Image) -> Image.Image:
    """
    Deskew + autocontrast + unsharp.
    Rotation correction before OCR.
    """
    img, angle = deskew(img)
    img = autocontrast(img)
    img = unsharp_mask(img)
    return img


def pipeline_F(img: Image.Image) -> Image.Image:
    """
    Full pipeline: deskew + line removal + Sauvola binarisation + median denoise.
    Most aggressive — risks destroying weak characters.
    """
    img, angle = deskew(img)
    img, _ = remove_table_lines(img, min_h_len=0.2, min_v_len=0.06, dilate=2)
    img = binarise_sauvola(img, window=21, k=0.15).convert("RGB")
    img = denoise_median(img).convert("RGB")
    return img


PIPELINES = {
    "original":    lambda img: img,
    "pipeline_A":  pipeline_A,
    "pipeline_B":  pipeline_B,
    "pipeline_C":  pipeline_C,
    "pipeline_D":  pipeline_D,
    "pipeline_E":  pipeline_E,
    "pipeline_F":  pipeline_F,
}


def apply_pipeline(img: Image.Image, name: str) -> Image.Image:
    fn = PIPELINES.get(name)
    if fn is None:
        raise ValueError(f"Unknown pipeline: {name}")
    return fn(img)


if __name__ == "__main__":
    print("Preprocessing library loaded OK")
    print(f"Available pipelines: {list(PIPELINES.keys())}")
