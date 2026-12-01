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

Checked on the exported packages (2026-10-23 to 2026-11-05), all of which have the same
detector:

- **Three of the four sown weeds are classes**: ALOMY and VERPE, which come only from OPPD
  (trays too, at 0.15 mm/px, [oppd.md](oppd.md)), and SINAR (OPPD, ACRE, CropAndWeed).
- **VERHE is not a class.** CropAndWeed has it, but with too few images, so it was trained
  inside `other_plant` (the package README lists it among other_plant's taxa). For a VERHE
  plant, `other_plant` is the right answer. Its closest classes are VERAR and VERPE.
- **Wheat (TRZAX) is in none of our datasets**, so the right answer for it is also
  `other_plant`. In practice it may be named a grass (e.g. LOLPE, POAAN).
- None of the packages was trained on these photos or on the partner's images, so any of them
  is a fair test. 2026-10-28/-29 share their weights, as do 2026-11-02/-05. The check uses
  **2026-11-05** (public7, DINOv3), the most recent; 2026-11-02, with the same weights, is
  the one uploaded to the platform.

## The species check

`scripts/evaluate/evaluate_mesocosm.py` (settings: `configs/evaluate_mesocosm.yaml`, code:
`weedseg.mesocosm`) runs an exported package on the photos of 10 Jan and 10 Feb. It scores the
species against each tray's sowing:

- **Broadleaf plants named as a sown weed.** Wheat and ALOMY are grasses, so every broadleaf
  plant in a tray should be one of its sown broadleaf weeds. Broadleaf or grass is taken from
  the predicted class's family. So this is a precision: a SINAR called a grass is missed, not
  counted wrong. The headline counts only the trays whose sown weeds are all classes: t2, t3,
  t5, t6 and t9 (in t6, ALOMY only, any broadleaf name is wrong). In the VERHE trays (t4, t7,
  t8), no broadleaf name can be right. A sown class that the classifier gives to any
  broadleaf inflates it (SINAR does, see Results), so read it with the table below.
- **One sown broadleaf weed** (t3 and t9 VERPE, t4 and t8 VERHE, t5 SINAR; ALOMY in t3 and t4
  is a grass, and t6 has no broadleaf weed): every broadleaf plant is that species. So the
  share named so is an accuracy per species and day. It is given for all plants and for those
  at the export's hand-off probability (0.7) or more. For VERHE the expected name is
  `other_plant`, and its plants are the broadleaf ones plus those called `other_plant`. Wheat
  called `other_plant` is among them, so compare with `other_plant` in the wheat-only trays.
- **Grasses** (wheat or ALOMY) are counted, not scored. In the wheat-only trays (t1), the
  table of predicted classes shows what the model calls wheat.
- Plants on the rim (box centre in the outer 3%) and under the package's `min_plant_score`
  don't count. Trays whose detections reach the cap are flagged.

**Whole photos or tiles** (`tiles`). The detector resizes what it is given to a short side of
1088 px. A whole tray (~3500 px) reaches it at ~0.6 mm/px; a 2400 px tile at ~0.44 mm/px,
CropAndWeed's scale; a 1200 px tile at ~0.22 mm/px, finer than any training image. Tiles
overlap by `overlap` px, at least the largest single plant. Each plant is kept from the one
tile whose core holds its box centre; the core is the tile minus half of each overlap. The
300-detection cap then applies per tile. The classifier's crops come from the tile. A kept
plant's centre is at least half the overlap from an inner tile edge, and its crop reaches 0.75
times its box's longer side from the centre. So only plants longer than two-thirds of the
overlap (~270 px at 400) can get a crop padded with grey where a whole photo would show soil.

Predictions are cached in `runs/mesocosm/<package>/<view>/predictions/` with every detection,
so changing the scoring settings needs no new run. `<view>` is `whole` or
`tiles<size>_<overlap>`. Drawn photos go to `drawings/`.

On a GPU, the detector's masks are pasted on the CPU (`weedseg.deploy.inference.masks_on_cpu`).
torchvision pastes each detection's mask as a float image of the full photo: at 300
detections on a 15 MP photo that is about 18 GB, more than any card holds. Results are
unchanged; this was checked on a crop small enough for both ways. On the GTX 1060 a photo
takes about 12 s.

Limits:

- Weeds that weren't sown (seedbank, volunteers) would count as wrong. Whether they came up,
  and whether they were removed, is not known yet (to ask).
- The VERPE trays are denser than any field, with several hundred plants each. On whole
  photos the detector merges them; on 1200 px tiles it finds them one by one, and no tile
  reaches the cap.
- Trays, soil and the red rim are not a field. The check says whether the classifier tells
  these species apart in a new setting; it doesn't measure field performance. OPPD's trays
  may make ALOMY and VERPE look easier than they will in fields.
- Not a detector test: there are no boxes.

## Results

**2026-12-01, `weed_twostage_2026-11-05`** (10 Jan and 10 Feb, 72 photos; report in
`runs/mesocosm/weed_twostage_2026-11-05/whole/mesocosm_20261201_151910.md`, drawings next to it).
**The model is not usable on these photos as it is.**

- **Almost everything goes to the zero-shot model**: of 1,807 plants at plant score >= 0.5,
  the export would name 3. Nine reach species probability >= 0.7, and 8 of them are surely
  wrong: MATCH, BEAVA, SOLNI, FUMOF, and ALOMY in a wheat-only tray. The ninth is ALOMY in an
  ALOMY tray, which could be wheat. The median species probability per treatment is
  0.09-0.22. Reasons: low species probability 1,390, low plant score 1,011,
  other_plant 408.
- **Detection fails on dense or small plants.**
  - VERPE carpets (t2, t3, t9) come out as a few huge regions that merge hundreds of
    seedlings: 13-25 "plants" per 4 trays, median box 940 px in t9.
  - Wheat rows come out as row stretches rather than single plants, and many tufts are
    missed.
  - No photo reaches the 300-detection cap.
  - At the detector the trays are about 0.6 mm/px, inside the training range. Yet 1200 px
    tiles separate the seedlings (below), so plants this small need a finer scale than the
    training range.
- **SINAR is recognised but not trusted.** In the SINAR-only trays (t5), 83% (Jan) and 72%
  (Feb) of the broadleaf plants are named SINAR as top class, at probabilities of 0.1-0.4.
  The headline, 48.7% of 191 broadleaf plants named as a sown weed, is mostly these.
- **VERPE is never named** (0 of 40 broadleaf plants in VERPE-only trays). Its plants were not
  found singly (see the carpets above), so this does not test the classifier on VERPE.
- **VERHE is not recognised as "other".** Its trays (t4, t7, t8) give SOLNI, SINAR, BEAVA,
  POROL and ECHCG. other_plant is 15-30% of the plants there, no more than in the wheat-only
  trays.
- **Wheat** is mostly ECHCG or other_plant (t1: ECHCG 95, other_plant 74, ALOMY 22). Since
  ALOMY is named more in wheat-only trays (22) than in ALOMY-only ones (7), no ALOMY
  prediction here means anything.

**2026-12-01, same package on tiles** (same photos; reports in
`runs/mesocosm/weed_twostage_2026-11-05/tiles2400_400/mesocosm_20261201_154408.md` and
`tiles1200_400/mesocosm_20261201_155920.md`). **Small tiles fix the detection of the
broadleaf seedlings, not their species.**

| View | Plants | At probability >= 0.7 | Named by the export | Median probability | VERPE trays: plants, median box | Time per photo (GTX 1060) |
|---|---|---|---|---|---|---|
| whole photo | 1,807 | 9 | 3 | 0.13 | 114, 257-940 px | ~12 s |
| 2400 px tiles | 4,125 | 32 | 14 | 0.13 | 633, ~165 px | ~12 s |
| 1200 px tiles | 18,346 | 13 | 11 | 0.07 | 11,177, 75 px (~15 mm) | ~37 s |

- **Detection.** Only 1200 px tiles find the VERPE seedlings one by one, at the size seedlings
  should have; 2400 px tiles still give clumps (VERPE trays: t2, t3 and t9). No tile reaches
  the cap. Wheat stays row
  stretches at every size (median box ~700 px in the wheat-only trays), so the wheat counts
  mean little. The config uses 1200 px tiles since then.
- **No confident name is right.** At 1200 px the export would name 11 plants, all as species
  that weren't sown (SOLNI, BEAVA, ECHCG, GASPA). At 2400 px, 22 of the 32 confident plants are
  ALOMY, half of them in the wheat-only trays.
- **VERPE is not recognised, now that its plants are found singly.** In the trays where it is the
  only broadleaf weed (t3, t9), 0.3% (Jan) and 1.3% (Feb) of 6,298 broadleaf plants are named
  VERPE. Its probability has a
  median of 0.02, and it ranks a median 10th of 68 classes. They are named SINAR, GASPA, BEAVA
  and SOLNI. This is the classifier's failure, not the detector's.
- **SINAR is the default broadleaf name.** It is the top class for 36% of the broadleaf plants
  in the VERPE-only trays and 30% in the VERHE-only ones, against 67% in the SINAR-only trays.
  So there is some SINAR signal, but always under 0.7. The headline, 15% (1200) and 24%
  (2400), and t2's 23-43% come mostly from VERPE called SINAR, so they mean nothing.
- **VERHE** is `other_plant` for 10-21% of its plants, less than wheat is in the wheat-only
  trays (32%).
- **ALOMY** has no signal: at 1200 px it is named 72 times in the wheat-only trays and 64 in the
  ALOMY-only ones.

So on these trays the classifier does not know these species at this stage, at any scale. As a
test, the photos now show that; fixing it needs examples like them in training, e.g. the
partner's cutouts, which rules these same trays out as a test (see the top of this page).

## Open questions for the partner

1. What is t9? (VERPE alone, inferred.)
2. Inner size of the trays, for the mm/px.
3. Do weeds that weren't sown come up, and were they removed or recorded?
4. Which photos and days were the cutouts of the library cut from?
5. Photos of the 2025-2026 campaign when available: a cleaner test (another year and layout).
6. Site, institution and terms of use.
