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

# Bright light blue from the SCM PROJECTS website accent palette.
# This is intentionally lighter than RAL 5015, as requested, and is applied
# without mixing the original black plastic back into the product surfaces.
SOURCE_COMMIT = "6f09515183c600f444df66664227259aa75fbc76"
LIGHT_BLUE = np.array([85.0, 182.0, 255.0], dtype=np.float32)  # #55B6FF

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

    # Fully cover the original black plastic and its dark edge pixels.
    # Only the light studio background (and bright metallic parts) stay intact.
    mask = np.clip((220.0 - luminance) / 30.0, 0.0, 1.0)

    # Use one clearly light blue across the entire printed surface. Preserve
    # only a very small positive highlight variation for 3D layer texture;
    # the material is never darkened and the source black is not blended back.
    surface_light = np.clip((luminance - 8.0) / 150.0, 0.0, 1.0)[:, :, None]
    shade = 0.98 + 0.04 * surface_light
    colour = np.clip(LIGHT_BLUE[None, None, :] * shade, 0.0, 255.0)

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
    if len(matches) < len(source_matches):
        raise RuntimeError(f"Esperava pelo menos {len(source_matches)} cartões de catálogo; encontrei {len(matches)}.")

    ASSET_DIR.mkdir(parents=True, exist_ok=True)
    updated = section
    # Replace from the end so earlier match offsets remain valid.
    for index in range(len(matches) - 1, -1, -1):
        match = matches[index]
        if index >= len(source_matches):
            # New catalogue products have their own prepared light-blue assets.
            # Do not recolour them as they are not among the 12 original cards.
            body = match.group(2)
            if re.search(r'src="/assets/catalog/addition-[0-9][0-9][.]webp"', body):
                continue
            raise RuntimeError(f"O cartão adicional {index + 1} não tem um recurso de catálogo reconhecido.")

        source_body = source_matches[index].group(2)
        source_image_match = IMAGE_RE.search(source_body)
        if not source_image_match:
            raise RuntimeError(f"A imagem original do cartão {index + 1} não foi encontrada.")

        source_bytes = base64.b64decode(source_image_match.group(1), validate=True)
        with Image.open(io.BytesIO(source_bytes)) as source:
            result = recolour(source, LIGHT_BLUE)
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
