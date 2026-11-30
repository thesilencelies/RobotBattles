#!/usr/bin/env python3
"""
remove_art_backgrounds.py

Removes white and off-white backgrounds from card art images used in
Robot Battles cards, producing transparent RGBA PNGs with anti-aliased,
de-fringed edges.

Also updates card definitions CSVs (cardDefinitions/*.csv) so that the
`Picture` fields point to the newly created transparent .png files.

Usage:
    python scripts/remove_art_backgrounds.py
    python scripts/remove_art_backgrounds.py --all-components
    python scripts/remove_art_backgrounds.py --dry-run
"""

import argparse
import csv
import glob
import os
import sys
from pathlib import Path
from typing import Optional, Tuple

import cv2
import numpy as np
from PIL import Image

WORKSPACE = Path(__file__).resolve().parent.parent
CARD_DEFS_DIR = WORKSPACE / "cardDefinitions"
COMPONENTS_DIR = WORKSPACE / "components"


def remove_white_background(
    img_bgr: np.ndarray,
    tolerance: float = 16.0,
    min_white_val: int = 235,
    border_threshold: float = 180.0,
) -> Optional[np.ndarray]:
    """
    Detects white/light background in an image, isolates it via connected
    components from image borders and interior holes, and produces an
    RGBA image with smooth anti-aliased edge matting and de-fringing.

    Returns RGBA numpy array, or None if the image border is not white/light.
    """
    h, w = img_bgr.shape[:2]
    if h < 5 or w < 5:
        return None

    # 1. Inspect border pixels to verify if image has a white/light background
    t = min(5, h // 2, w // 2)
    borders = np.concatenate(
        [img_bgr[:t, :], img_bgr[-t:, :], img_bgr[:, :t], img_bgr[:, -t:]],
        axis=None,
    ).reshape(-1, 3)
    mean_border = borders.mean(axis=0)  # BGR
    max_border_val = mean_border.max()

    # Skip if border is not light/white (e.g. photos of robots in arena)
    if max_border_val < border_threshold:
        return None

    # Reference background color (at least 240 in all channels)
    bg_color = np.maximum(mean_border, [240.0, 240.0, 240.0])

    img_f = img_bgr.astype(np.float32)
    diff_bg = np.max(np.abs(img_f - bg_color), axis=2)
    diff_white = np.max(np.abs(img_f - 255.0), axis=2)
    diff = np.minimum(diff_bg, diff_white)
    min_ch = np.min(img_bgr, axis=2)

    # Candidate background pixels (either close to detected border color or very bright)
    bg_candidate = (min_ch >= min_white_val) | (diff <= tolerance)

    # 2. Find all background pixels connected to the outer boundary
    padded = np.pad(bg_candidate.astype(np.uint8), 1, mode="constant", constant_values=1)
    num_labels, labels = cv2.connectedComponents(padded)
    outer_label = labels[0, 0]
    is_outer_bg = labels[1:-1, 1:-1] == outer_label

    # 3. Detect internal background cutouts/holes (e.g., inside loops, rings, cutouts)
    num_cand_labels, cand_labels, stats, _ = cv2.connectedComponentsWithStats(
        bg_candidate.astype(np.uint8)
    )
    is_hole_bg = np.zeros((h, w), dtype=bool)
    for i in range(1, num_cand_labels):
        comp_mask = cand_labels == i
        if not np.any(comp_mask & is_outer_bg):
            area = stats[i, cv2.CC_STAT_AREA]
            if area >= 12 and np.mean(min_ch[comp_mask]) >= 242:
                is_hole_bg |= comp_mask

    full_bg = is_outer_bg | is_hole_bg
    is_fg = ~full_bg

    # 4. Generate anti-aliased alpha mask using distance transforms
    dist_from_bg = cv2.distanceTransform(is_fg.astype(np.uint8), cv2.DIST_L2, 3)

    # Smooth transition across boundary (~1.4 px width)
    alpha = np.clip((dist_from_bg - 0.2) / 1.4, 0.0, 1.0) * 255.0
    alpha = alpha.astype(np.uint8)

    # 5. Color de-fringing: unblend the background color from translucent edge pixels
    alpha_f = (alpha.astype(np.float32) / 255.0)[:, :, np.newaxis]
    img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB).astype(np.float32)

    defringe_mask = (alpha_f > 0.05) & (alpha_f < 0.98)
    defringe_mask_2d = defringe_mask[:, :, 0]

    bg_rgb = cv2.cvtColor(
        bg_color.reshape(1, 1, 3).astype(np.uint8), cv2.COLOR_BGR2RGB
    ).reshape(3).astype(np.float32)

    img_rgb_defringed = img_rgb.copy()
    a_val = alpha_f[defringe_mask_2d]
    c_obs = img_rgb[defringe_mask_2d]
    c_unblended = (c_obs - (1.0 - a_val) * bg_rgb) / np.maximum(a_val, 0.15)
    img_rgb_defringed[defringe_mask_2d] = np.clip(c_unblended, 0.0, 255.0)

    rgba = np.dstack([img_rgb_defringed.astype(np.uint8), alpha])
    return rgba


def process_image_file(
    file_path: Path, dry_run: bool = False
) -> Tuple[bool, Optional[Path]]:
    """
    Processes a single image file to remove white background and save as PNG.
    Returns (success, new_png_path).
    """
    if not file_path.is_file():
        return False, None

    img_bgr = cv2.imread(str(file_path))
    if img_bgr is None:
        return False, None

    rgba = remove_white_background(img_bgr)
    if rgba is None:
        return False, None

    target_png = file_path.with_suffix(".png")

    if not dry_run:
        Image.fromarray(rgba).save(target_png, "PNG")

    return True, target_png


def collect_card_pictures() -> list[Tuple[Path, list[Tuple[int, str]]]]:
    """
    Collects all Picture references from cardDefinitions/*.csv and cardDefinitions/set2/*.csv.
    Returns list of (csv_path, [(row_index, pic_rel_path), ...]).
    """
    csv_pics = []
    pattern = str(CARD_DEFS_DIR / "**" / "*.csv")
    for csv_file_str in sorted(glob.glob(pattern, recursive=True)):
        csv_file = Path(csv_file_str)
        with open(csv_file, newline="", encoding="utf-8") as f:
            reader = list(csv.DictReader(f))
            rows = []
            for idx, r in enumerate(reader):
                pic = (r.get("Picture") or "").strip()
                if pic:
                    rows.append((idx, pic))
            if rows:
                csv_pics.append((csv_file, rows))
    return csv_pics


def update_csv_picture_paths(
    csv_file: Path, path_map: dict[str, str], dry_run: bool = False
):
    """Updates Picture column entries in csv_file based on path_map."""
    with open(csv_file, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        rows = list(reader)

    modified = False
    for r in rows:
        old_pic = (r.get("Picture") or "").strip()
        if old_pic in path_map:
            new_pic = path_map[old_pic]
            if new_pic != old_pic:
                r["Picture"] = new_pic
                modified = True

    if modified and not dry_run:
        with open(csv_file, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        print(f"Updated Picture paths in {csv_file.relative_to(WORKSPACE)}")


def main():
    parser = argparse.ArgumentParser(
        description="Remove white background from card art images and produce transparent PNGs."
    )
    parser.add_argument(
        "--all-components",
        action="store_true",
        help="Process all images in components/ catalog, not just those currently in CSVs",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simulate background removal without modifying files",
    )
    args = parser.parse_args()

    print("=== Card Art Background Removal ===")

    # 1. Collect target images
    csv_data = collect_card_pictures()
    referenced_pics = set()
    for _, rows in csv_data:
        for _, pic in rows:
            referenced_pics.add(pic)

    print(f"Found {len(referenced_pics)} unique picture(s) in card CSVs.")

    target_files = []
    if args.all_components:
        for ext in ("*.jpg", "*.jpeg", "*.png", "*.webp"):
            for p in sorted(COMPONENTS_DIR.rglob(ext)):
                target_files.append(p)
        print(f"Found {len(target_files)} total images in {COMPONENTS_DIR}/.")
    else:
        for rel_pic in sorted(referenced_pics):
            p = WORKSPACE / rel_pic
            if p.is_file():
                target_files.append(p)
            else:
                print(f"Warning: File not found: {rel_pic}")

    # 2. Process each image
    processed_count = 0
    skipped_count = 0
    path_map = {}  # old_rel_path -> new_rel_path

    for file_path in target_files:
        rel_path = str(file_path.relative_to(WORKSPACE))
        success, new_png = process_image_file(file_path, dry_run=args.dry_run)

        if success and new_png:
            processed_count += 1
            new_rel = str(new_png.relative_to(WORKSPACE))
            path_map[rel_path] = new_rel
            print(f"  [OK] {rel_path} -> {new_rel}")
        else:
            skipped_count += 1
            print(f"  [SKIPPED / NON-WHITE] {rel_path}")

    print(
        f"\nProcessed: {processed_count} images | Skipped (non-white/missing): {skipped_count} images"
    )

    # 3. Update CSV files
    if path_map:
        for csv_file, _ in csv_data:
            update_csv_picture_paths(csv_file, path_map, dry_run=args.dry_run)

    print("\nDone!")


if __name__ == "__main__":
    main()
