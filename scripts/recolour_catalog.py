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
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
HTML_PATH = ROOT / "index.html"
ASSET_DIR = ROOT / "assets" / "catalog"

# Site palette: --navy #071b33, --blue #0755a4, --blue2 #0876cf.
NAVY = np.array([7.0, 27.0, 51.0], dtype=np.float32)
HIGHLIGHTS = (
    np.array([7.0, 85.0, 164.0], dtype=np.float32),
    np.array([8.0, 118.0, 207.0], dtype=np.float32),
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
        body = match.group(2)
        image_match = IMAGE_RE.search(body)
        if not image_match:
            # After the first successful pass, the card already points to its
            # generated asset. Leave it untouched on later site deployments.
            expected_asset = f'/assets/catalog/piece-{index + 1:02d}.webp'
            if f'src="{expected_asset}"' in body:
                continue
            raise RuntimeError(f"O cartão {index + 1} não contém uma imagem incorporada nem o respetivo recurso gerado.")

        source_bytes = base64.b64decode(image_match.group(1), validate=True)
        with Image.open(io.BytesIO(source_bytes)) as source:
            result = recolour(source, HIGHLIGHTS[index % len(HIGHLIGHTS)])
            output_path = ASSET_DIR / f"piece-{index + 1:02d}.webp"
            result.save(output_path, format="WEBP", quality=91, method=6)

        filename = f"/assets/catalog/piece-{index + 1:02d}.webp"
        new_body, count = SRC_RE.subn(f'src="{filename}"', body, count=1)
        if count != 1:
            raise RuntimeError(f"Não foi possível atualizar a imagem do cartão {index + 1}.")

        replacement = match.group(1) + new_body + match.group(3)
        updated = updated[:match.start()] + replacement + updated[match.end():]

    HTML_PATH.write_text(html[:start] + updated + html[end:], encoding="utf-8")
    print(f"Atualizadas {len(matches)} imagens genéricas do catálogo.")


if __name__ == "__main__":
    main()
