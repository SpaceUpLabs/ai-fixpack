# ImageLock

[По-русски](imagelock.ru.md)

Keep a revised logo while restoring the exact original pixels everywhere else. ImageLock runs locally with Node.js 20 or later. It needs no packages, account or network. You supply both images and decide where changes are allowed.

## Run it

From the repository root, copy a 320 × 96 rectangle starting 40 pixels from the left and 80 pixels from the top.

```sh
node plugins/ai-fixpack/scripts/imagelock.mjs --original original.png --edited revised.png --out protected.png --rect 40,80,320,96
```

The format is `--rect x,y,width,height`. Coordinates begin at zero in the upper left. This example includes columns 40–359 and rows 80–175. Repeat the flag up to 128 times to combine areas. Rectangles must fit completely inside the image. Overlaps count once.

For irregular areas, use a mask instead of rectangles.

```sh
node plugins/ai-fixpack/scripts/imagelock.mjs --original original.png --edited revised.png --out masked.png --mask allowed.png --json
```

- **White** (`#FFFFFF`) takes the entire pixel from the revision, including its alpha.
- **Black** (`#000000`) takes the entire pixel from the original.
- Use only opaque black and white. Disable antialiasing and feathering. An all-white mask protects zero pixels.

Choose a new output name ending in `.png` for every run. ImageLock refuses to replace an existing file, including either input. Run `node plugins/ai-fixpack/scripts/imagelock.mjs --help` for options or add `--lang ru` for Russian messages.

## Read the result

ImageLock encodes a lossless RGBA PNG in memory, decodes it and compares every channel against the intended source before creating the file. The report counts **pixels**, including RGB differences under fully transparent pixels.

| JSON field | Meaning |
| --- | --- |
| `output`, `width`, `height` | Destination and dimensions in pixels |
| `allowedPixels`, `protectedPixels` | Area selected for edits and area kept from the original |
| `changedInside` | Selected pixels that differ from the original |
| `discardedOutside` | Changes in the revision that were removed outside the selection |
| `changedOutside` | Protected pixels differing in the result. Must be zero |
| `verified` | True when both regions match their intended sources |

With `--json`, success writes the report to stdout. On failure the command exits with status 1 and writes an `error` object to stderr. Check the exit status before using the output.

## Limits

All images must have identical dimensions and alignment. The tool copies samples without scaling, aligning, blending or interpreting the subject. If the editor shifted a face inside your selection, that change stays. Inspect edges and ensure the allowed region excludes anything you want to protect.

- Use non-interlaced, 8-bit RGB or grayscale PNG, with optional alpha. Palette, animated and 16-bit PNGs are unsupported. Convert grayscale images with embedded ICC profiles to RGB first.
- Each input can be up to 80 MiB, 8,192 pixels per side, 16,777,216 pixels total and 16,384 PNG chunks. RGB ICC profiles are limited to 4 MiB both compressed and expanded. Processing runs in memory.
- Use matching color spaces and bake in any rotation before export. The output retains the original PNG's supported color tags (`sRGB`, `gAMA`, `cHRM`, RGB `iCCP`). There is no color conversion. Text, EXIF orientation, density and other ancillary metadata are dropped. Verification covers decoded RGBA values. File bytes and appearance in color-managed viewers can differ.

Run synthetic tests with `node --test tests/imagelock.test.mjs`.
