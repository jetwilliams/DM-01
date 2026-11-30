#!/usr/bin/env python3
# Tone histogram of every photo in a folder, and the folder's mean histogram.
# Needs numpy and Pillow. Read-only on the photos.
# Usage: python3 histograms.py <photo folder> <output folder>
# Writes per-photo.csv (tone stats per photo), summary.json (mean histogram, the middle-half band, mean CDF,
# quantiles, share of pixels per tonal zone) and histograms.npy (every 256-bin histogram).
# Tone = the JPEG's luminance as delivered (0 black to 255 white), the space an editor's histogram shows.
import csv, json, os, sys
import numpy as np
from PIL import Image

if len(sys.argv) < 3:
    sys.exit('usage: python3 histograms.py <photo folder> <output folder>')
src, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)

files = sorted(f for f in os.listdir(src) if f.lower().endswith(('.jpg', '.jpeg')) and not f.startswith('.'))
H, rows = [], []
for f in files:
    im = Image.open(os.path.join(src, f))
    im.draft('RGB', (1200, 1200))  # fast JPEG downscale; the tone distribution is unchanged
    rgb = np.asarray(im.convert('RGB'), dtype=np.float32)
    lum = np.asarray(im.convert('L'))
    h = np.bincount(lum.ravel(), minlength=256).astype(np.float64)
    h /= h.sum()
    H.append(h)
    sat = (rgb.max(axis=2) - rgb.min(axis=2)).mean()  # 0 = pure black and white
    pct = np.percentile(lum, [1, 5, 25, 50, 75, 95, 99])
    rows.append({
        'file': f, 'mean': round(float(lum.mean()), 1), 'std': round(float(lum.std()), 1),
        **{f'p{p}': int(v) for p, v in zip([1, 5, 25, 50, 75, 95, 99], pct)},
        'black_clip_pct': round(100 * float(h[:3].sum()), 2), 'white_clip_pct': round(100 * float(h[253:].sum()), 2),
        'colourfulness': round(float(sat), 1), 'bw': bool(sat < 4),
    })

H = np.array(H)
mean_h = H.mean(axis=0)
mean_cdf = np.cumsum(mean_h)
# the median photo: each photo's tone at every 1% of its pixels, then the median across photos at each step.
# A real, typical frame (robust to outliers); the target for a tone curve. The pooled mean is more extreme at both ends.
Q = np.array([[int(np.searchsorted(c, k / 100)) for k in range(101)] for c in np.cumsum(H, axis=1)])
median_photo = [int(v) for v in np.median(Q, axis=0)]
# the real photos closest to the median photo (mean absolute gap across the 1% to 99% steps)
gap = np.abs(Q[:, 1:100] - np.median(Q, axis=0)[1:100]).mean(axis=1)
closest = [{'file': files[i], 'gap': round(float(gap[i]), 1)} for i in np.argsort(gap)[:2]]
summary = {
    'photos': len(files), 'bw_photos': sum(r['bw'] for r in rows),
    'mean_histogram': [round(float(v), 6) for v in mean_h],
    'band_25': [round(float(v), 6) for v in np.percentile(H, 25, axis=0)],
    'band_75': [round(float(v), 6) for v in np.percentile(H, 75, axis=0)],
    'mean_cdf': [round(float(v), 6) for v in mean_cdf],
    'median_photo_quantiles': median_photo,
    'closest_to_median_photo': closest,
    'median_photo': {f'p{p}': median_photo[p] for p in [1, 5, 25, 50, 75, 95, 99]},
    'mean_tone': round(float((mean_h * np.arange(256)).sum()), 1),
    'quantiles_of_mean': {f'p{p}': int(np.searchsorted(mean_cdf, p / 100)) for p in [1, 5, 25, 50, 75, 95, 99]},
    'median_of_photo_std': round(float(np.median([r['std'] for r in rows])), 1),
    'median_black_clip_pct': round(float(np.median([r['black_clip_pct'] for r in rows])), 2),
    'median_white_clip_pct': round(float(np.median([r['white_clip_pct'] for r in rows])), 2),
    'share_mass': {'blacks_0_25': round(float(mean_h[:26].sum()), 3), 'shadows_26_76': round(float(mean_h[26:77].sum()), 3),
                   'midtones_77_178': round(float(mean_h[77:179].sum()), 3), 'highlights_179_229': round(float(mean_h[179:230].sum()), 3),
                   'whites_230_255': round(float(mean_h[230:].sum()), 3)},
}
with open(os.path.join(out, 'per-photo.csv'), 'w', newline='') as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
    w.writeheader(); w.writerows(rows)
with open(os.path.join(out, 'summary.json'), 'w') as fh:
    json.dump(summary, fh, indent=1)
np.save(os.path.join(out, 'histograms.npy'), H)
print(json.dumps({k: v for k, v in summary.items() if not isinstance(v, list)}, indent=1))
