# Mesocosm photos (partner, wheat with sown weeds)

Photos of trays of wheat, each sown with one or two known weeds, sent on 2026-12-01 by the
partner who makes the synthetic images. **Not labelled, and not a training dataset.** We use
them for a species check without labels (`scripts/evaluate/evaluate_mesocosm.py`, below).
This page records what was checked, so the photos don't have to be examined again.

- Received as `mesocosms_data_24-25-26/`: a folder of photos and `mesocosms_data_24-25-26.xlsx`
  (part in French). The local copy is in `data/raw/mesocosm/`, unchanged.
- Owner and site: the partner's. The xlsx gives no place and no institution (to fill in).
- Licence and terms of use: not given (to ask).
- **They are probably the source of the partner's cutouts.** Their cutout library is cut from
  real single plants, and its SINAR and VERPE objects were "being started" in November 2026
  ([provenance](provenance.md#known-links)). So never use these photos as a test while
  training on synthetic images made from the same trays and days.

## Content

Checked on 2026-12-01.

- **108 photos: 36 trays × 3 days**, 13 Dec 2024, 10 Jan 2025 and 10 Feb 2025. **The folder is
  named `2025-2026`, but the photos are of the 2024-2025 campaign**: use that campaign's plan.
  The subfolders are named by day (`13_12_2024`, ...). Each file is named
  `<YYYYMMDD>_<plot>.JPG`, e.g. `20250210_B02`.
- Camera: Canon EOS 760D (24 MP, 6000×4000), focal length 28 mm. Each photo was cropped by
  hand to its tray, giving 3930-4639 × 3242-3791 px. So the scale changes a little from photo
  to photo. Some photos have lost their EXIF data (most of 13 Dec). `20250110_B03` has
  orientation 3 (rotated 180°); OpenCV applies it. GPS is zero.
- **Trays, top-down**: a red rim, potting-like soil, wheat sown in about 7 rows. The rim takes
  1-3% of each side.
- **Scale: about 0.2 mm/px** (estimate). On the wheat-only trays of 10 Feb, the rows are
  about 560 px apart (518-611), and the tray inside is about 4100 px wide. The partner quoted
  0.15-0.19 mm/px for their images. A real value needs the tray's inner size (to ask). The
  exported model resizes a photo's short side to 1088 px, so at the detector a tray is about
  0.6 mm/px. That lies within the detector's training range (0.41-0.94).
- Growth: 13 Dec is mostly cotyledons and first leaves of a few mm, too small for the
  detector. On 10 Jan the plants are small; on 10 Feb wheat has 2-3 leaves and VERPE forms a
  carpet.

### The xlsx

Sheet `plans_semis` gives the layout of each campaign; it is copied into
`configs/mesocosm/plots.csv` (campaign, plot, treatment) and `configs/mesocosm/treatments.csv`.

- Plots: columns A-C have rows 1-8, columns D-E rows 1-6: 36 trays. Each treatment is in 4
  trays per campaign. The legend also names blocks B1-B4 but doesn't say which trays they
  hold; we don't use them.
- Treatments (wheat is in every tray; "Témoin blé" = wheat control):

| Treatment | Weeds sown |
|---|---|
| t1 | none (wheat only) |
| t2 | SINAR, VERPE |
| t3 | ALOMY, VERPE |
| t4 | ALOMY, VERHE |
| t5 | SINAR |
| t6 | ALOMY |
| t7 | SINAR, VERHE |
| t8 | VERHE |
| t9 | **missing from the legend**: VERPE, inferred |

- **t9 is inferred, not given (to confirm).** On 10 Feb, VERPE carpets cover the t2, t3 and t9
  trays and no other tray. The four wheat-only trays (t1) are clean. This also confirms that
  the 2024-2025 plan matches the photos.
- Sheet `densite_semis`, per species: thousand-seed weight (PMG), seed sown (g/m²), expected
  and obtained emergence (plants/m²), for both campaigns. Obtained in 2024-2025 / 2025-2026:

| Species | EPPO | Obtained 2024-25 | Obtained 2025-26 |
|---|---|---|---|
| *Sinapis arvensis* (written "Synapsis arvensys") | SINAR | 34 | 35 |
| *Alopecurus myosuroides* | ALOMY | 224 | 145 |
| *Veronica persica* | VERPE | 1914 | 167 |
| *Veronica hederifolia* | VERHE | 173 | 73 |

  These are means per m². They are not counts per tray, so they can't score the detector. At
  1914 VERPE plants per m², a VERPE tray holds several hundred plants. That is over the
  detector's cap of 300 detections per image.
- The 2025-2026 campaign (in progress) has another layout, also in `plots.csv`. No photos of
  it yet.

### Our classes

All four sown weeds are classes of the classifier: ALOMY and VERPE come only from OPPD, which
are also trays (0.15 mm/px, [oppd.md](oppd.md)); SINAR from ACRE, CropAndWeed and OPPD; VERHE
from CropAndWeed. **Wheat (TRZAX) is in none of our datasets**, so the classifier names it
something else, most likely a grass.

## The species check

`scripts/evaluate/evaluate_mesocosm.py` (settings: `configs/evaluate_mesocosm.yaml`, code:
`weedseg.mesocosm`) runs an exported package on the photos of 10 Jan and 10 Feb. It scores the
species against each tray's sowing:

- **Broadleaf plants named as a sown weed.** Wheat and ALOMY are grasses, so every broadleaf
  plant in a tray should be one of its sown broadleaf weeds. Broadleaf or grass is taken from
  the predicted class's family. So this is a precision: a SINAR called a grass is missed, not
  counted wrong. The headline number is over the trays with weeds sown (t2-t9).
- **One sown broadleaf weed** (t3 and t9 VERPE, t4 and t8 VERHE, t5 SINAR; ALOMY in t3 and t4
  is a grass, and t6 has no broadleaf weed): every broadleaf plant is that species. So the share named so is an accuracy
  per species and day. It is given for all plants and for those at the export's hand-off
  probability (0.7) or more.
- **Grasses** (wheat or ALOMY) are counted, not scored. In the wheat-only trays (t1), the
  table of predicted classes shows what the model calls wheat.
- Plants on the rim (box centre in the outer 3%) and under the package's `min_plant_score`
  don't count. Trays whose detections reach the cap are flagged.

Predictions are cached in `runs/mesocosm/<package>/predictions/` with every detection, so
changing the scoring settings needs no new run; drawn photos go to `drawings/`.

Limits:

- Weeds that weren't sown (seedbank, volunteers) would count as wrong. Whether they came up,
  and whether they were removed, is not known yet (to ask).
- The VERPE trays are denser than any field and over the detection cap. So their counts are
  lower bounds, and their shares come from the plants found.
- Trays, soil and the red rim are not a field. The check says whether the classifier tells
  these species apart in a new setting; it doesn't measure field performance. OPPD's trays
  may make ALOMY and VERPE look easier than they will in fields.
- Not a detector test: there are no boxes.

## Open questions for the partner

1. What is t9? (VERPE alone, inferred.)
2. Inner size of the trays, for the mm/px.
3. Do weeds that weren't sown come up, and were they removed or recorded?
4. Which photos and days were the cutouts of the library cut from?
5. Photos of the 2025-2026 campaign when available: a cleaner test (another year and layout).
6. Site, institution and terms of use.
