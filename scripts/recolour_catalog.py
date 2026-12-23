#!/usr/bin/env python3
"""Apply the SCM PROJECTS blue palette to the generic catalogue product photos.

The source WebP images are embedded in index.html. This script extracts only
those 12 catalogue images, recolours the dark printed-plastic surfaces while
preserving light backgrounds and metallic details, then points the catalogue
cards at the generated WebP assets.
"""
from __future__ import annotations

import base64
import io
import re
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
HTML_PATH = ROOT / "index.html"
ASSET_DIR = ROOT / "assets" / "catalog"

# Lighter catalogue treatment requested by SCM PROJECTS:
# use the site's vivid blue as the main print colour and its hero highlight
# for lit surfaces, retaining navy only as natural image shadow/detail.
SOURCE_COMMIT = "6f09515183c600f444df66664227259aa75fbc76"
NAVY = np.array([8.0, 118.0, 207.0], dtype=np.float32)  # #0876cf
HIGHLIGHTS = (
    np.array([85.0, 182.0, 255.0], dtype=np.float32),   # #55b6ff
    np.array([55.0, 163.0, 244.0], dtype=np.float32),   # brighter blue variant
)

ARTICLE_RE = re.compile(r'(<article class="product">)(.*?)(</article>)', re.DOTALL)
IMAGE_RE = re.compile(
    r'<img\b[^>]*src="data:image/(?:webp|png|jpeg);base64,([^"]+)"[^>]*>',
    re.IGNORECASE | re.DOTALL,
)
SRC_RE = re.compile(r'src="data:image/(?:webp|png|jpeg);base64,[^"]+"', re.IGNORECASE)


def recolour(image: Image.Image, highlight: np.ndarray) -> Image.Image:
    rgb = np.asarray(image.convert("RGB"), dtype=np.float32)
    luminance = (
        0.2126 * rgb[:, :, 0]
        + 0.7152 * rgb[:, :, 1]
        + 0.0722 * rgb[:, :, 2]
    )

    # Dark printed-plastic pixels receive the brand tint. The smooth threshold
    # protects the light studio background and most metallic highlights.
    mask = np.clip((178.0 - luminance) / 42.0, 0.0, 1.0)

    # Map the original dark-to-light surface detail from navy to blue.
    tone = np.clip((luminance - 12.0) / 105.0, 0.0, 1.0)[:, :, None]
    colour = NAVY[None, None, :] * (1.0 - tone) + highlight[None, None, :] * tone

    # A gentle lift keeps layer lines and curved surfaces legible after tinting.
    shade = (0.78 + 0.22 * np.clip(luminance / 130.0, 0.0, 1.0))[:, :, None]
    colour = np.clip(colour * shade, 0.0, 255.0)

    output = rgb * (1.0 - mask[:, :, None]) + colour * mask[:, :, None]
    return Image.fromarray(np.uint8(np.clip(output, 0.0, 255.0)), mode="RGB")


def main() -> None:
    html = HTML_PATH.read_text(encoding="utf-8")
    # Always derive the recoloured product images from the original photos in
    # the commit where the updated site branding was first published. This
    # prevents repeatedly recolouring already-coloured outputs.
    source_html = subprocess.check_output(
        ["git", "show", f"{SOURCE_COMMIT}:index.html"],
        cwd=ROOT,
        text=True,
    )
    source_start = source_html.find('<div class="catalog-grid">')
    source_end = source_html.find("</section>", source_start)
    if source_start < 0 or source_end < 0:
        raise RuntimeError("Não foi possível localizar o catálogo original.")
    source_section = source_html[source_start:source_end]
    source_matches = list(ARTICLE_RE.finditer(source_section))
    if len(source_matches) != 12:
        raise RuntimeError(f"Esperava 12 cartões originais; encontrei {len(source_matches)}.")

    start = html.find('<div class="catalog-grid">')
    if start < 0:
        raise RuntimeError("Não foi encontrada a grelha do catálogo.")

    end = html.find("</section>", start)
    if end < 0:
        raise RuntimeError("Não foi encontrado o fim da secção do catálogo.")

    section = html[start:end]
    matches = list(ARTICLE_RE.finditer(section))
    if len(matches) != 12:
        raise RuntimeError(f"Esperava 12 cartões de catálogo; encontrei {len(matches)}.")

    ASSET_DIR.mkdir(parents=True, exist_ok=True)
    updated = section
    # Replace from the end so earlier match offsets remain valid.
    for index in range(len(matches) - 1, -1, -1):
        match = matches[index]
        source_body = source_matches[index].group(2)
        source_image_match = IMAGE_RE.search(source_body)
        if not source_image_match:
            raise RuntimeError(f"A imagem original do cartão {index + 1} não foi encontrada.")

        source_bytes = base64.b64decode(source_image_match.group(1), validate=True)
        with Image.open(io.BytesIO(source_bytes)) as source:
            result = recolour(source, HIGHLIGHTS[index % len(HIGHLIGHTS)])
            output_path = ASSET_DIR / f"piece-{index + 1:02d}.webp"
            result.save(output_path, format="WEBP", quality=91, method=6)

        filename = f"/assets/catalog/piece-{index + 1:02d}.webp"
        body = match.group(2)
        new_body, count = re.subn(r'src="[^"]+"', f'src="{filename}"', body, count=1)
        if count != 1:
            raise RuntimeError(f"Não foi possível atualizar a imagem do cartão {index + 1}.")

        replacement = match.group(1) + new_body + match.group(3)
        updated = updated[:match.start()] + replacement + updated[match.end():]

    HTML_PATH.write_text(html[:start] + updated + html[end:], encoding="utf-8")
    print(f"Atualizadas {len(matches)} imagens genéricas do catálogo.")


if __name__ == "__main__":
    main()
