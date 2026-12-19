# Source Collection Report

**Inspected:** 2026-12-19
**Folder:** `/home/blackenemy/aniwall` (collection files are directly at root)
**Treatment:** read-only; never modified by this project

## Summary

| Property | Result |
|---|---|
| Valid still images | 107 |
| Total size | 452,690,884 bytes (431.7 MiB) |
| Formats | 66 PNG, 41 JPEG |
| Subdirectories | none (flat collection) |
| Unreadable/corrupt files | 0 |
| Unsupported image files | 0 |
| Exact SHA-256 duplicates | 0 |
| Perceptual dHash near-duplicates (distance ≤ 8) | 0 |
| Weak aHash similarities noted during audit | 4 (not treated as duplicates) |
| Color modes | 55 RGBA, 52 RGB |
| EXIF | 15 JPEGs contain EXIF metadata; 26 JPEGs do not; PNGs have no EXIF |

The collection is cyberpunk/anime/car artwork. Every file is landscape; 90 of
107 images are 16:9. Filenames include `blackenemy-.jpg` and
`blackenemy-.png`; exact names and casing are preserved by installation.

## Resolution breakdown

| Resolution | Count |
|---|---:|
| 1920×1080 | 47 |
| 2560×1440 | 24 |
| 3840×2160 | 15 |
| 3440×1440 | 3 |
| 3200×1800 | 2 |
| 1920×1280 | 1 |
| 3840×1635 | 1 |
| 3500×1575 | 1 |
| 4854×2160 | 1 |
| 4220×1836 | 1 |
| 4425×2654 | 1 |
| 1920×1269 | 1 |
| 5697×3045 | 1 |
| 3840×2400 | 1 |
| 3840×1920 | 1 |
| 6400×3200 | 1 |
| 1920×1307 | 1 |
| 5120×2880 | 1 |
| 1920×846 | 1 |
| 2880×1620 | 1 |
| 2730×1534 | 1 |
| **Total** | **107** |

Average size is about 4.35 megapixels. The collection is predominantly 16:9
with ultrawide, 3:2, 2:1, and other aspect ratios mixed in.

## Validation and duplicates

- Every candidate was opened and fully decoded with Pillow (`verify()` plus
  `load()`), and dimensions, format, mode, frames, and file size were recorded.
- No corrupted, truncated, animated-multi-frame, or unsupported candidates were
  found.
- Exact duplicate check: SHA-256 over complete file bytes — no matches.
- Perceptual duplicate check: 64-bit dHash (9×8 grayscale difference hash after
  EXIF transpose and alpha compositing) — no pairs at Hamming distance ≤ 8.
- Four weak average-hash (aHash) similarities were observed during the audit;
  they are not close matches and are not flagged as duplicates.

## Read-only verification digest

The digest below covers sorted `(filename + NUL + raw SHA-256)` pairs for all
107 images directly inside the collection folder. Reproduce it with:

```bash
python3 scripts/source_digest.py /home/blackenemy/aniwall
```

```json
{
  "count": 107,
  "total_size": 452690884,
  "digest": "3c59f39a64c87760a8c0395ce37d4ce815de5a1790c49dbd13ba992c34236e6a"
}
```

The end-to-end verification re-runs this digest after installation and
uninstallation to ensure the source collection was untouched.

## Installation implications

- The collection is flat, so installed files land directly under the app-owned
  install root. Nested folders are supported by the installer for other
  collections and preserve relative paths.
- Because there are no duplicates, installing all images installs all 107.
- 55 PNG files carry an alpha channel; the installer copies bytes verbatim and
  never flattens or re-encodes them. Thumbnails composite alpha onto a dark
  background only in the cache.
- No source file needs conversion; PNG and JPEG are both supported by every
  backend.
- The full collection is about 432 MiB, so progress reporting and background
  scanning/thumbnail generation matter for a responsive GUI.
