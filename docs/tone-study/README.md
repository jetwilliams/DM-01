# Tone study 01: the target look

30 November 2026

Before tuning how George develops a frame, measure the look it should aim for. Source: 284 black and white photographs from the archive, all keepers from about a year of shooting: 189 on a digital compact, 89 on film (lab scans), 6 unknown. Each photo's tone histogram was measured, then all 284 were averaged.

![Mean histogram of 284 photographs](mean-histogram.png)

The line is the mean histogram (black left, white right). The grey band is where the middle half of the photos sit at each tone. Percentages are the share of all pixels in each tonal zone.

| Measure | Value |
|---|---|
| Average tone (0 black, 255 white) | 109.5 |
| Median tone | 97 |
| Darkest 5% of pixels below / brightest 5% above | 9 / 246 |
| Typical contrast (standard deviation of tones in one photo) | 67.6 |
| Typical share of pure black / pure white | 0% / 0.52% |

## The target: the median photo

The pooled mean above mixes the darkest photos' blacks with the brightest photos' whites, so it is more extreme than any single frame. The tone-curve target is the median photo instead: each photo's tone at every 1% of its pixels, then the median across all 284 at each step. One odd photo cannot drag it.

| Share of pixels darker than | 1% | 5% | 25% | 50% | 75% | 95% | 99% |
|---|---|---|---|---|---|---|---|
| Pooled mean | 2 | 9 | 43 | 97 | 170 | 246 | 254 |
| Median photo (target) | 9 | 17 | 48 | 96 | 160 | 231 | 249 |

Same middle, softer ends: blacks lifted a touch, whites held back. The full 101-point curve is `median_photo_quantiles` in the script's `summary.json`.

The two real photos closest to the median photo, the most typical frames by tone (marked in the PDF):

| 078 | 245 |
|---|---|
| ![Photo 078](median-photo-078.jpg) | ![Photo 245](median-photo-245.jpg) |

What it shows:

- **Darker than middle grey.** Half of all pixels sit below 97, under a camera's neutral 128.
- **Strong contrast, full range.** Deep black to bright white in almost every frame.
- **Blacks deep, not crushed.** 15% of pixels are near black, but almost none are pure black.
- **Highlights burn a little.** About half a percent pure white: lamps, sky, windows.

Every photo with its own histogram: [`tone-study.pdf`](tone-study.pdf) (small images, metadata stripped).

## How

`scripts/tone/histograms.py <photo folder> <output folder>` measures each photo and writes the mean histogram, the middle-half band, the mean cumulative curve and the stats above.

## Next

1. Measure what George produces now, with the same script on a batch of its frames.
2. Build a tone curve that moves George's tones onto the median photo (histogram matching).
3. Each new version of the recipe gets its own before and after histograms here, so the progress shows.
