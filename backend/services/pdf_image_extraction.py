"""
PDF image extraction helper for the push-index pipeline.

Extracts image regions from PDFs using PyMuPDF, rasterizes them,
generates captions (nearby text + optional Azure Vision dense captions + OCR),
and returns structured results ready for Azure AI Search indexing.

This module is sync (CPU/IO-bound) — callers should use asyncio.to_thread()
or ThreadPoolExecutor for async integration.

Usage from simple_assistant_service._push_index_pdf:
    regions = extract_images_from_pdf(pdf_bytes, vision_endpoint=..., enable_vision=True)
    # Then upload region.image_bytes to blob, embed region.combined_caption, push child docs.
"""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Optional

import pymupdf

logger = logging.getLogger(__name__)

# ── Defaults ─────────────────
_MIN_IMAGE_WIDTH_PT = 72
_MIN_IMAGE_HEIGHT_PT = 72
_DRAWING_AREA_THRESH = 2500
_MERGE_GAP_PT = 8
_RASTER_MERGE_GAP_PT = 1
_NEARBY_TEXT_BUDGET = 500
_GARBLE_THRESHOLD = 0.35
_RASTER_DPI = 150
_MAX_PAGE_COVERAGE = 0.85
_VECTOR_FRAME_MAX_COVERAGE = 0.25
_VISION_MAX_WORKERS = 8


# ── Data classes ──────────────────────────────────────────────────────────────

@dataclass
class ImageRegion:
    """A detected image region with all metadata needed for search indexing."""
    page_num: int           # 1-based
    rect: pymupdf.Rect
    source: str             # "raster" or "vector"
    width_pt: float
    height_pt: float
    image_bytes: bytes = field(default=b"", repr=False)
    image_ext: str = "jpg"
    nearby_text: str = ""
    vision_caption: str = ""
    combined_caption: str = ""
    bounding_polygons: list = field(default_factory=list)
    pixel_width: int = 0
    pixel_height: int = 0


# ── Geometry helpers ──────────────────────────────────────────────────────────

def _rect_to_polygon(rect: pymupdf.Rect) -> list[dict]:
    """Convert pymupdf.Rect to bounding_polygons [{x, y}, ...] in inches."""
    to_inch = 1 / 72
    return [
        {"x": round(rect.x0 * to_inch, 4), "y": round(rect.y0 * to_inch, 4)},
        {"x": round(rect.x1 * to_inch, 4), "y": round(rect.y0 * to_inch, 4)},
        {"x": round(rect.x1 * to_inch, 4), "y": round(rect.y1 * to_inch, 4)},
        {"x": round(rect.x0 * to_inch, 4), "y": round(rect.y1 * to_inch, 4)},
    ]


def _rects_overlap_or_close(a: pymupdf.Rect, b: pymupdf.Rect, gap: float) -> bool:
    expanded = pymupdf.Rect(a.x0 - gap, a.y0 - gap, a.x1 + gap, a.y1 + gap)
    return expanded.intersects(b)


def _merge_rects(rects: list[pymupdf.Rect], gap: float) -> list[pymupdf.Rect]:
    """Greedy merge: combine rects that overlap or are within `gap` pts. Runs until stable."""
    merged = list(rects)
    changed = True
    while changed:
        changed = False
        result = []
        used = [False] * len(merged)
        for i, a in enumerate(merged):
            if used[i]:
                continue
            combined = pymupdf.Rect(a)
            for j, b in enumerate(merged):
                if i == j or used[j]:
                    continue
                if _rects_overlap_or_close(combined, b, gap):
                    combined = combined | b
                    used[j] = True
                    changed = True
            result.append(combined)
            used[i] = True
        merged = result
    return merged


def _page_coverage(rect: pymupdf.Rect, page_rect: pymupdf.Rect) -> float:
    page_area = page_rect.get_area()
    return rect.get_area() / page_area if page_area > 0 else 0.0


def _rect_center(rect: pymupdf.Rect) -> tuple[float, float]:
    return (rect.x0 + rect.x1) / 2, (rect.y0 + rect.y1) / 2


def _distance(cx: float, cy: float, rect: pymupdf.Rect) -> float:
    dx = max(rect.x0 - cx, 0, cx - rect.x1)
    dy = max(rect.y0 - cy, 0, cy - rect.y1)
    return (dx**2 + dy**2) ** 0.5


# ── Region detection ─────────────────────────────────────────────────────────

def _find_raster_regions(page: pymupdf.Page) -> list[pymupdf.Rect]:
    regions = []
    seen_xrefs: set[int] = set()
    for img_info in page.get_images(full=True):
        xref = img_info[0]
        if xref in seen_xrefs:
            continue
        seen_xrefs.add(xref)
        try:
            for rect in page.get_image_rects(xref):
                if isinstance(rect, pymupdf.Rect) and not rect.is_empty:
                    regions.append(rect)
        except Exception as e:
            logger.debug(f"get_image_rects failed for xref {xref}: {e}")
    return regions


def _find_image_block_regions(page: pymupdf.Page) -> list[pymupdf.Rect]:
    regions = []
    try:
        page_dict = page.get_text("dict")
        for block in page_dict.get("blocks", []):
            if block.get("type") != 1:
                continue
            bbox = block.get("bbox")
            if bbox and len(bbox) == 4:
                rect = pymupdf.Rect(bbox)
                if not rect.is_empty:
                    regions.append(rect)
    except Exception as e:
        logger.debug(f"image block detection failed: {e}")
    return regions


def _text_overlap_ratio(rect: pymupdf.Rect, text_rects: list[pymupdf.Rect]) -> float:
    rect_area = rect.get_area()
    if rect_area <= 0:
        return 0.0
    overlap = sum(
        (rect & tr).get_area() for tr in text_rects if not (rect & tr).is_empty
    )
    return min(overlap / rect_area, 1.0)


def _drawing_path_count(rect: pymupdf.Rect, drawings: list[dict]) -> int:
    return sum(
        1 for d in drawings
        if not pymupdf.Rect(d["rect"]).is_empty and not (rect & pymupdf.Rect(d["rect"])).is_empty
    )


def _find_vector_regions(page: pymupdf.Page, text_rects: list[pymupdf.Rect]) -> list[pymupdf.Rect]:
    page_rect = page.rect
    all_drawings = page.get_drawings()
    try:
        cluster_rects = [pymupdf.Rect(r) for r in page.cluster_drawings()]
    except Exception:
        cluster_rects = [pymupdf.Rect(d["rect"]) for d in all_drawings if "rect" in d]

    regions = []
    for rect in cluster_rects:
        if rect.is_empty or rect.get_area() < _DRAWING_AREA_THRESH:
            continue
        if rect.width < _MIN_IMAGE_WIDTH_PT or rect.height < _MIN_IMAGE_HEIGHT_PT:
            continue
        if _page_coverage(rect, page_rect) >= _MAX_PAGE_COVERAGE:
            continue
        text_ratio = _text_overlap_ratio(rect, text_rects)
        path_count = _drawing_path_count(rect, all_drawings)
        if text_ratio > 0.95:
            continue
        if text_ratio > 0.30 and path_count <= 6:
            continue
        regions.append(rect)
    return regions


def _covered_by_rasters(vrect: pymupdf.Rect, rasters: list[pymupdf.Rect], threshold: float) -> bool:
    v_area = vrect.get_area()
    if v_area <= 0:
        return False
    covered = sum((vrect & r).get_area() for r in rasters if not (vrect & r).is_empty)
    return (covered / v_area) >= threshold


def _contains_multiple_rasters(vrect: pymupdf.Rect, rasters: list[pymupdf.Rect], min_count: int = 2) -> bool:
    count = sum(1 for r in rasters if (vrect & r).get_area() >= r.get_area() * 0.5)
    return count >= min_count


def _extract_page_regions(page: pymupdf.Page, page_num: int) -> list[ImageRegion]:
    """Detect, merge, and filter image regions on a single page."""
    text_blocks = page.get_text("blocks")
    text_rects = [pymupdf.Rect(b[:4]) for b in text_blocks if b[6] == 0]

    all_rasters = _find_raster_regions(page) + _find_image_block_regions(page)
    vector_rects = _find_vector_regions(page, text_rects)

    if not all_rasters and not vector_rects:
        return []

    merged_rasters = _merge_rects(all_rasters, gap=_RASTER_MERGE_GAP_PT)
    merged_vectors = _merge_rects(vector_rects, gap=_MERGE_GAP_PT)

    page_rect = page.rect
    small_vectors = [r for r in merged_vectors if _page_coverage(r, page_rect) <= _VECTOR_FRAME_MAX_COVERAGE]
    large_vectors = [r for r in merged_vectors if _page_coverage(r, page_rect) > _VECTOR_FRAME_MAX_COVERAGE]

    cross_merged = _merge_rects(merged_rasters + small_vectors, gap=_RASTER_MERGE_GAP_PT)

    filtered_large = [
        v for v in large_vectors
        if not _covered_by_rasters(v, cross_merged, threshold=0.25)
        and not _contains_multiple_rasters(v, cross_merged)
    ]

    tagged = [(r, "raster") for r in cross_merged] + [(r, "vector") for r in filtered_large]

    regions = []
    for rect, source in tagged:
        if rect.width < _MIN_IMAGE_WIDTH_PT or rect.height < _MIN_IMAGE_HEIGHT_PT:
            continue
        if source != "raster" and _page_coverage(rect, page_rect) >= _MAX_PAGE_COVERAGE:
            continue
        regions.append(ImageRegion(
            page_num=page_num,
            rect=rect,
            source=source,
            width_pt=rect.width,
            height_pt=rect.height,
            bounding_polygons=_rect_to_polygon(rect),
        ))
    return regions


# ── Rasterization ────────────────────────────────────────────────────────────

def _rasterize_region(page: pymupdf.Page, rect: pymupdf.Rect, dpi: int = _RASTER_DPI) -> tuple[bytes, str, int, int] | None:
    """Render rect to JPEG (PNG fallback). Returns (bytes, ext, pixel_w, pixel_h) or None."""
    page_rect = page.rect
    clip = pymupdf.Rect(rect) & page_rect

    if clip.is_empty or clip.width <= 0.5 or clip.height <= 0.5:
        return None

    eps = 0.01
    if abs(clip.x0 - page_rect.x0) < eps:
        clip.x0 += eps
    if abs(clip.y0 - page_rect.y0) < eps:
        clip.y0 += eps
    if abs(clip.x1 - page_rect.x1) < eps:
        clip.x1 -= eps
    if abs(clip.y1 - page_rect.y1) < eps:
        clip.y1 -= eps

    if clip.is_empty or clip.width <= 0.5 or clip.height <= 0.5:
        return None

    matrix = pymupdf.Matrix(dpi / 72, dpi / 72)
    try:
        pix = page.get_pixmap(matrix=matrix, clip=clip, alpha=False)
    except Exception as e:
        logger.debug(f"get_pixmap failed for clip {clip}: {e}")
        return None

    if pix.width <= 0 or pix.height <= 0:
        return None

    try:
        return pix.tobytes("jpeg"), "jpg", pix.width, pix.height
    except Exception:
        try:
            return pix.tobytes("png"), "png", pix.width, pix.height
        except Exception as e:
            logger.debug(f"Image encoding failed for clip {clip}: {e}")
            return None


# ── Garble detection ─────────────────────────────────────────────────────────

def _text_garble_score(text: str) -> float:
    """0.0 (clean) to 1.0 (garbled). Character-stream heuristic."""
    if not text or len(text) < 10:
        return 0.0
    letters = [c for c in text if c.isalpha()]
    if len(letters) < 6:
        return 0.0

    vowels = set("aeiouAEIOU")
    vowel_ratio = sum(1 for c in letters if c in vowels) / len(letters)
    upper_ratio = sum(1 for c in letters if c.isupper()) / len(letters)
    control_ratio = sum(1 for c in text if ord(c) < 32 and c not in '\n\r\t') / max(len(text), 1)

    vowel_penalty = max(0.0, 0.25 - vowel_ratio) / 0.25
    allcaps_signal = max(0.0, upper_ratio - 0.6) / 0.4
    return min(vowel_penalty * 0.5 + allcaps_signal * 0.35 + min(control_ratio * 10, 1.0) * 0.15, 1.0)


def _strip_garbled_segments(text: str) -> str:
    """Remove garbled lines from a mixed block."""
    lines = text.split("\n")
    clean = [ln for ln in lines if not ln.strip() or _text_garble_score(ln) < _GARBLE_THRESHOLD]
    if not clean or all(not ln.strip() for ln in clean):
        return text
    return "\n".join(clean).strip()


# ── Nearby text ──────────────────────────────────────────────────────────────

def _find_nearby_text(image_rect: pymupdf.Rect, page: pymupdf.Page) -> str:
    """Nearest clean text to image on the same page, preferring captions below."""
    cx, cy = _rect_center(image_rect)
    blocks = page.get_text("blocks")

    text_blocks = []
    for b in blocks:
        if b[6] != 0:
            continue
        brect = pymupdf.Rect(b[:4])
        text = (b[4] or "").strip()
        if text:
            text_blocks.append((brect, text))

    if not text_blocks:
        return ""

    candidates = []
    for brect, text in text_blocks:
        dist = _distance(cx, cy, brect)
        below_bonus = 0.0
        if brect.y0 >= image_rect.y1:
            x_offset = abs(_rect_center(brect)[0] - cx)
            if x_offset < image_rect.width * 0.7:
                below_bonus = -30.0
        garble_penalty = _text_garble_score(text) * 300.0
        candidates.append((dist + below_bonus + garble_penalty, text))

    candidates.sort(key=lambda x: x[0])

    parts: list[str] = []
    garbled_fallback: tuple[float, str] | None = None
    used = 0
    for _, text in candidates:
        garble = _text_garble_score(text)
        if garble >= _GARBLE_THRESHOLD:
            if garbled_fallback is None or garble < garbled_fallback[0]:
                garbled_fallback = (garble, text)
            continue
        text = _strip_garbled_segments(text)
        remaining = _NEARBY_TEXT_BUDGET - used
        if remaining <= 0:
            break
        parts.append(text[:remaining])
        used += len(text)

    if not parts and garbled_fallback:
        parts.append(garbled_fallback[1][:_NEARBY_TEXT_BUDGET])
    return " ".join(parts).strip()


# ── Vision captioning ────────────────────────────────────────────────────────

def _create_vision_client(endpoint: str):
    """Create an Azure AI Vision client with DefaultAzureCredential."""
    from azure.ai.vision.imageanalysis import ImageAnalysisClient
    from azure.ai.vision.imageanalysis.models import VisualFeatures 
    from azure.identity import DefaultAzureCredential
    return ImageAnalysisClient(endpoint=endpoint, credential=DefaultAzureCredential())


def _get_vision_caption(image_bytes: bytes, client, max_regions: int = 3, _max_retries: int = 3) -> str:
    """Dense captions + OCR from Azure AI Vision. Retries on transient errors. Returns '' on permanent failure."""
    import time as _time
    from azure.ai.vision.imageanalysis.models import VisualFeatures

    for attempt in range(_max_retries):
        try:
            result = client.analyze(
                image_data=image_bytes,
                visual_features=[VisualFeatures.DENSE_CAPTIONS, VisualFeatures.READ],
            )

            caption_parts: list[str] = []
            if result.dense_captions and result.dense_captions.list:
                seen: set[str] = set()
                for cap in result.dense_captions.list:
                    text = (cap.text or "").strip().rstrip(".")
                    if not text:
                        continue
                    lower = text.lower()
                    if any(lower in s or s in lower for s in seen):
                        continue
                    seen.add(lower)
                    caption_parts.append(text)
                    if len(caption_parts) >= max_regions:
                        break

            ocr_lines: list[str] = []
            if result.read and result.read.blocks:
                for block in result.read.blocks:
                    for line in (block.lines or []):
                        line_text = (line.text or "").strip()
                        if line_text:
                            ocr_lines.append(line_text)

            ocr_text = " ".join(ocr_lines) if ocr_lines else ""
            caption_str = "; ".join(caption_parts)

            if caption_str and ocr_text:
                return f"{caption_str} [text in image: {ocr_text}]"
            return caption_str or (f"[text in image: {ocr_text}]" if ocr_text else "")

        except (ConnectionError, ConnectionResetError, OSError, TimeoutError) as e:
            # Transient network errors (includes requests.ConnectionError,
            # urllib3.ProtocolError, and Azure ServiceRequestError which wraps these)
            if attempt < _max_retries - 1:
                delay = 2 ** attempt  # 1s, 2s, 4s
                logger.warning(f"Vision captioning transient error (attempt {attempt+1}/{_max_retries}, retrying in {delay}s): {e}")
                _time.sleep(delay)
            else:
                logger.warning(f"Vision captioning failed after {_max_retries} attempts: {e}")
                return ""
        except Exception as e:
            # Check if it's a wrapped transient error (Azure SDK wraps network errors)
            err_str = str(e).lower()
            if any(kw in err_str for kw in ("connection", "reset", "aborted", "timeout", "broken pipe")):
                if attempt < _max_retries - 1:
                    delay = 2 ** attempt
                    logger.warning(f"Vision captioning transient error (attempt {attempt+1}/{_max_retries}, retrying in {delay}s): {e}")
                    _time.sleep(delay)
                    continue
            logger.warning(f"Vision captioning failed (non-retryable): {e}")
            return ""
    return ""


def _build_combined_caption(vision_caption: str, nearby_text: str) -> str:
    """Combine Vision caption and nearby text. Drops garbled text when vision is available."""
    v = vision_caption.strip()
    n = nearby_text.strip()
    if v and n and _text_garble_score(n) < _GARBLE_THRESHOLD:
        return f"{v} | {n}"
    if v:
        return v
    return n or "(no caption)"


# ── Public API ───────────────────────────────────────────────────────────────

def caption_image(image_bytes: bytes, vision_endpoint: str) -> str:
    """Caption a single image via Azure AI Vision. Returns '' on failure."""
    if not vision_endpoint:
        return ""
    return _get_vision_caption(image_bytes, _create_vision_client(vision_endpoint))


def build_combined_caption(vision_caption: str, nearby_text: str) -> str:
    """Public wrapper around _build_combined_caption."""
    return _build_combined_caption(vision_caption, nearby_text)


def extract_images_from_pdf(
    pdf_bytes: bytes,
    vision_endpoint: str = "",
    enable_vision: bool = True,
    raster_dpi: int = _RASTER_DPI,
    max_images: int = 1000,
        page_range: Optional[range] = None,
) -> list[ImageRegion]:
    """
    Extract all image regions from a PDF, rasterize them, generate captions.

    This is sync — call via asyncio.to_thread() from async code.

    Args:
        pdf_bytes:       Raw PDF bytes.
        vision_endpoint: Azure Vision endpoint URL. Required if enable_vision=True.
        enable_vision:   Whether to call Azure Vision for dense captions + OCR.
        raster_dpi:      DPI for rasterizing image regions.
        max_images:      Cap on total images extracted (cost control).
        page_range:      Optional range of page indices (0-based) to process.

    Returns:
        List of ImageRegion with image_bytes, combined_caption, bounding_polygons,
        pixel dimensions, and all metadata ready for index push.
    """
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    all_regions: list[ImageRegion] = []

    indices = page_range if page_range is not None else range(len(doc))
    for page_idx in indices:
        if page_idx >= len(doc):
            break
        page = doc[page_idx]
        page_num = page_idx + 1
        regions = _extract_page_regions(page, page_num)

        for region in regions:
            if len(all_regions) >= max_images:
                logger.warning(f"Hit max_images={max_images} at page {page_num}")
                break

            rasterized = _rasterize_region(page, region.rect, dpi=raster_dpi)
            if rasterized is None:
                continue
            region.image_bytes, region.image_ext, region.pixel_width, region.pixel_height = rasterized
            region.nearby_text = _find_nearby_text(region.rect, page)
            all_regions.append(region)

        if len(all_regions) >= max_images:
            break

    doc.close()

    # Vision captioning pass (parallelized)
    if enable_vision and vision_endpoint and all_regions:
        logger.info(f"Running Vision captioning on {len(all_regions)} images...")
        client = _create_vision_client(vision_endpoint)
        max_workers = min(_VISION_MAX_WORKERS, len(all_regions))
        results: dict[int, str] = {}
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            future_to_idx = {
                pool.submit(_get_vision_caption, r.image_bytes, client): idx
                for idx, r in enumerate(all_regions)
            }
            for future in as_completed(future_to_idx):
                idx = future_to_idx[future]
                try:
                    results[idx] = future.result()
                except Exception as e:
                    logger.warning(f"Vision caption failed for image {idx}: {e}")
                    results[idx] = ""
        for idx, region in enumerate(all_regions):
            region.vision_caption = results.get(idx, "")

    # Build combined captions
    for region in all_regions:
        region.combined_caption = _build_combined_caption(region.vision_caption, region.nearby_text)

    logger.info(f"Extracted {len(all_regions)} image regions from PDF")
    return all_regions
