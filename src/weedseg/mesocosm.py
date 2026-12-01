"""Species check on the partner's mesocosm photos: trays of wheat sown with one or two known
weeds, photographed from above, with no labels (docs/datasets/mesocosm.md).

What was sown in each tray is known, so the two-stage model's species can be checked without
labels:

- **Broadleaf plants.** Wheat, the only crop, and ALOMY are grasses, so every broadleaf plant
  in a tray should be one of the tray's sown broadleaf weeds (SINAR, VERHE, VERPE). A broadleaf
  plant named anything else is wrong ("off plan"), unless weeds that weren't sown came up from
  the soil (to ask the partner).
- **One sown broadleaf** (t3, t4, t5, t8, t9): the tray's broadleaf plants are all that
  species, so the share named so is an accuracy for it. A weed the classifier has no class
  for (VERHE, trained inside other_plant) is right as other_plant.
- **Grasses** (Poaceae) can be wheat or ALOMY, and the classifier has no wheat class: they are
  counted, not scored. The wheat-only trays (t1) show what the model calls wheat.

Broadleaf and grass come from the plant's predicted class (its family in the package's
model.json), not from the truth, which nobody labelled. So a SINAR named as a grass is missed,
not counted wrong: the broadleaf shares are precisions. Plants of `other_plant` are counted
apart.

The model is an exported package (scripts/twostage/export_twostage.py), run by its own
weed_model.py, on each whole photo or on overlapping tiles of it (`tiles`). The detector
resizes what it is given to a short side of 1088 px, so a whole tray reaches it at about
0.6 mm/px; tiles show it the plants larger. A plant found by several tiles is kept from the
tile whose core (the tile minus half of each overlap) holds its box centre. Its predictions are cached per photo, with every detection the detector keeps
(min_plant_score 0), so the scoring settings can change without running the model again.
scripts/evaluate/evaluate_mesocosm.py runs it.
"""

import csv
import json
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

from weedseg.eppo import load_taxa
from weedseg.paths import resolve

OTHER = "other_plant"
GRASS_FAMILY = "Poaceae"
NAME = re.compile(r"^(\d{8})_([A-Z]\d{2})$")  # e.g. 20250210_B02: date, plot
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}
# What a plant is, from its predicted class and the tray's sowing.
SOWN, OFF_PLAN, GRASS, OTHER_PLANT = "sown", "off_plan", "grass", "other_plant"


@dataclass(frozen=True)
class Photo:
    """One tray on one day."""

    path: Path
    day: date
    plot: str
    campaign: str
    treatment: str
    sown: tuple[str, ...]  # the weeds sown (EPPO codes); wheat is in every tray

    @property
    def stem(self) -> str:
        return self.path.stem


def parse_name(stem: str) -> tuple[date, str]:
    """Day and plot of a photo named like 20250210_B02."""
    match = NAME.match(stem)
    if not match:
        raise ValueError(f"Not a mesocosm photo name (YYYYMMDD_<plot>): {stem}")
    digits, plot = match.groups()
    return date(int(digits[:4]), int(digits[4:6]), int(digits[6:])), plot


def campaign_of(day: date) -> str:
    """The winter-wheat campaign of a day: August to July, e.g. 2024-12-13 -> 2024-2025."""
    start = day.year if day.month >= 8 else day.year - 1
    return f"{start}-{start + 1}"


def load_plots(path: Path) -> dict[tuple[str, str], str]:
    """{(campaign, plot): treatment} from configs/mesocosm/plots.csv."""
    with open(path, newline="", encoding="utf-8") as f:
        return {(row["campaign"], row["plot"]): row["treatment"] for row in csv.DictReader(f)}


def load_treatments(path: Path) -> dict[str, tuple[str, ...]]:
    """{treatment: sown weeds} from configs/mesocosm/treatments.csv."""
    with open(path, newline="", encoding="utf-8") as f:
        return {row["treatment"]: tuple(row["sown_weeds"].split())
                for row in csv.DictReader(f)}


def find_photos(images_dir: Path, plots: dict[tuple[str, str], str],
                treatments: dict[str, tuple[str, ...]],
                days: list[str] | None = None) -> list[Photo]:
    """The photos under `images_dir` (any depth), with their tray's sowing; only those of
    `days` (YYYY-MM-DD) when given. A photo of a plot or treatment the tables lack stops it."""
    wanted = {date.fromisoformat(d) for d in days} if days else None
    photos = []
    for path in sorted(images_dir.rglob("*")):
        if path.suffix.lower() not in IMAGE_SUFFIXES:
            continue
        day, plot = parse_name(path.stem)
        if wanted is not None and day not in wanted:
            continue
        campaign = campaign_of(day)
        treatment = plots.get((campaign, plot))
        if treatment is None:
            raise KeyError(f"{path.name}: plot {plot} of campaign {campaign} is not in the "
                           f"plot table")
        if treatment not in treatments:
            raise KeyError(f"{path.name}: treatment {treatment} is not in the treatment table")
        photos.append(Photo(path, day, plot, campaign, treatment, treatments[treatment]))
    stems = Counter(p.stem for p in photos)
    if clashes := [s for s, n in stems.items() if n > 1]:
        raise ValueError(f"Several photos named {clashes}: their cached predictions would clash")
    if wanted is not None and (missing := wanted - {p.day for p in photos}):
        raise FileNotFoundError(f"No photos of {sorted(d.isoformat() for d in missing)} under "
                                f"{images_dir}")
    return photos


def plant_kind(species: str, sown: tuple[str, ...], families: dict[str, str]) -> str:
    """SOWN, OFF_PLAN (broadleaf, not sown here), GRASS or OTHER_PLANT, from the predicted
    class `species` (families: {class: family name} of the package)."""
    if species == OTHER:
        return OTHER_PLANT
    if families.get(species) == GRASS_FAMILY:
        return GRASS
    return SOWN if species in sown else OFF_PLAN


def near_edge(box: list[float], width: int, height: int, margin: float) -> bool:
    """Whether a box's centre lies in the outer `margin` (share of the side) of the photo:
    the tray's rim, which the hand-made crops leave in."""
    x, y, w, h = box
    cx, cy = (x + w / 2) / width, (y + h / 2) / height
    return min(cx, cy, 1 - cx, 1 - cy) < margin


def kept_plants(record: dict[str, Any], min_plant_score: float,
                edge_margin: float) -> list[dict[str, Any]]:
    """The plants of a cached prediction that count: plant score >= min_plant_score, centre
    off the rim."""
    return [p for p in record["plants"] if p["plant_score"] >= min_plant_score
            and not near_edge(p["box"], record["width"], record["height"], edge_margin)]


def tray_row(photo: Photo, plants: list[dict[str, Any]], families: dict[str, str],
             at_cap: bool) -> dict[str, Any]:
    """One photo's counts: plants, kinds, plants handed off, and each sown weed's count.
    `at_cap`: the detector stopped at its cap on the photo (or on one of its tiles)."""
    kinds = Counter(plant_kind(p["species"], photo.sown, families) for p in plants)
    named = Counter(p["species"] for p in plants)
    broadleaf = kinds[SOWN] + kinds[OFF_PLAN]
    return {
        "photo": photo.stem, "day": photo.day.isoformat(), "plot": photo.plot,
        "treatment": photo.treatment, "sown": " ".join(photo.sown) or "-",
        "plants": len(plants),
        "handed_off": sum(p["send_to_zero_shot"] for p in plants),
        "grass": kinds[GRASS], "other_plant": kinds[OTHER_PLANT],
        "broadleaf": broadleaf, "broadleaf_sown": kinds[SOWN],
        "broadleaf_sown_share": kinds[SOWN] / broadleaf if broadleaf else None,
        "per_sown": " ".join(f"{code} {named[code]}" for code in photo.sown),
        "top_off_plan": ", ".join(f"{code} {n}" for code, n in Counter(
            p["species"] for p in plants
            if plant_kind(p["species"], photo.sown, families) == OFF_PLAN).most_common(3)),
        "at_cap": at_cap,
    }


def treatment_rows(trays: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The tray rows summed per day and treatment."""
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in trays:
        groups[row["day"], row["treatment"]].append(row)
    rows = []
    for (day, treatment), group in sorted(groups.items()):
        total = {key: sum(r[key] for r in group)
                 for key in ("plants", "handed_off", "grass", "other_plant", "broadleaf",
                             "broadleaf_sown")}
        rows.append({"day": day, "treatment": treatment, "sown": group[0]["sown"],
                     "trays": len(group), **total,
                     "broadleaf_sown_share": (total["broadleaf_sown"] / total["broadleaf"]
                                              if total["broadleaf"] else None),
                     "trays_at_cap": sum(r["at_cap"] for r in group)})
    return rows


def single_species_rows(photos: list[Photo], plants: dict[str, list[dict[str, Any]]],
                        families: dict[str, str], known: set[str],
                        hand_off_below: float) -> list[dict[str, Any]]:
    """Per day and species, over the trays where it is the only sown broadleaf weed: the share
    of broadleaf plants named as it, of all of them and of those at `hand_off_below` or more
    (those the export names rather than hands off).

    A species the classifier lacks (not in `known`, e.g. VERHE, trained inside other_plant)
    is right as other_plant, so its plants are the broadleaf ones plus those called
    other_plant. Wheat called other_plant counts there too: compare with the wheat-only trays."""
    counts: dict[tuple[str, str], Counter] = defaultdict(Counter)
    for photo in photos:
        broadleaf_sown = [c for c in photo.sown if families.get(c, "") != GRASS_FAMILY]
        if len(broadleaf_sown) != 1:
            continue
        species = broadleaf_sown[0]
        expected = species if species in known else OTHER
        kinds = (SOWN, OFF_PLAN) if species in known else (SOWN, OFF_PLAN, OTHER_PLANT)
        key = photo.day.isoformat(), species
        counts[key]["trays"] += 1
        for p in plants[photo.stem]:
            if plant_kind(p["species"], photo.sown, families) not in kinds:
                continue
            sure = p["species_probability"] >= hand_off_below
            right = p["species"] == expected
            counts[key].update(plants=1, right=right, sure=sure, sure_right=sure and right)
    return [{"day": day, "species": species,
             "expected": species if species in known else OTHER, "trays": c["trays"],
             "plants": c["plants"],
             "right": c["right"] / c["plants"] if c["plants"] else None,
             "sure": c["sure"],
             "sure_right": c["sure_right"] / c["sure"] if c["sure"] else None}
            for (day, species), c in sorted(counts.items())]


def confusion(photos: list[Photo],
              plants: dict[str, list[dict[str, Any]]]) -> dict[str, Counter]:
    """{treatment (with its sown weeds): Counter of predicted classes}, over all photos."""
    table: dict[str, Counter] = defaultdict(Counter)
    for photo in photos:
        label = f"{photo.treatment} ({' '.join(photo.sown) or 'wheat only'})"
        table[label].update(p["species"] for p in plants[photo.stem])
    return dict(sorted(table.items()))


# --- running the model ---


def tile_starts(length: int, size: int, overlap: int) -> list[int]:
    """Starts of the tiles along one side: as few as cover `length` with tiles of `size`
    overlapping by at least `overlap`, spread evenly from 0 to length - size."""
    if length <= size:
        return [0]
    if not 0 <= overlap < size:
        raise ValueError(f"overlap must be at least 0 and less than size, not {overlap}")
    n = math.ceil((length - overlap) / (size - overlap))  # >= 2, since length > size
    return [round(i * (length - size) / (n - 1)) for i in range(n)]


def tile_cores(length: int, size: int, starts: list[int]) -> list[tuple[float, float]]:
    """Each tile's core along one side: from the middle of the overlap with the previous
    tile to the middle of the overlap with the next (the photo's edges at the ends)."""
    ends = [min(start + size, length) for start in starts]
    cuts = [(ends[i] + starts[i + 1]) / 2 for i in range(len(starts) - 1)]
    return list(zip([0.0, *cuts], [*cuts, float(length)]))


def tile_windows(width: int, height: int,
                 size: int, overlap: int) -> list[tuple[int, int, int, int, tuple]]:
    """The tiles of a photo: (x0, y0, x1, y1, core) with core = (cx0, cy0, cx1, cy1); the
    cores cover the photo once."""
    xs, ys = tile_starts(width, size, overlap), tile_starts(height, size, overlap)
    x_cores, y_cores = tile_cores(width, size, xs), tile_cores(height, size, ys)
    return [(x, y, min(x + size, width), min(y + size, height), (cx0, cy0, cx1, cy1))
            for y, (cy0, cy1) in zip(ys, y_cores) for x, (cx0, cx1) in zip(xs, x_cores)]


def shift_plant(plant: dict[str, Any], dx: int, dy: int) -> dict[str, Any]:
    """A tile's plant in the photo's pixels (box and polygons moved, mask dropped)."""
    x, y, w, h = plant["box"]
    moved = {k: v for k, v in plant.items() if k != "mask"}
    moved["box"] = [round(x + dx, 1), round(y + dy, 1), w, h]
    moved["polygons"] = [[[px + dx, py + dy] for px, py in polygon]
                         for polygon in plant["polygons"]]
    return moved


def predict_tiled(model: Any, image: np.ndarray, size: int,
                  overlap: int) -> tuple[list[dict[str, Any]], bool]:
    """The package's plants on the tiles of an RGB photo, in the photo's pixels, each from
    the tile whose core holds its box centre, most certain first; and whether the detector
    stopped at its cap on any tile."""
    height, width = image.shape[:2]
    cap = model.info["detector"]["detections_per_image"]
    plants, at_cap = [], False
    for x0, y0, x1, y1, (cx0, cy0, cx1, cy1) in tile_windows(width, height, size, overlap):
        found = model.predict(np.ascontiguousarray(image[y0:y1, x0:x1]), min_plant_score=0.0,
                              masks=False)
        at_cap |= len(found) >= cap
        for plant in found:
            x, y, w, h = plant["box"]
            cx, cy = x0 + x + w / 2, y0 + y + h / 2
            if cx0 <= cx < cx1 and cy0 <= cy < cy1:
                plants.append(shift_plant(plant, x0, y0))
    return sorted(plants, key=lambda p: -p["plant_score"]), at_cap


def view_name(tiles: dict[str, int] | None) -> str:
    """How the photos are shown to the model, for folder names: whole or tiles<size>_<overlap>."""
    return "whole" if not tiles else f"tiles{tiles['size']}_{tiles['overlap']}"


def output_folder(config: dict[str, Any]) -> Path:
    """<output_dir> with its placeholders {model} and {view} filled."""
    return resolve(config["output_dir"].format(model=resolve(config["model"]).name,
                                               view=view_name(config["tiles"])))


def predict_photos(photos: list[Photo], config: dict[str, Any], cache_dir: Path,
                   drawings_dir: Path | None) -> dict[str, dict[str, Any]]:
    """{photo stem: cached prediction}, running the package on the photos not cached yet.
    Every detection the detector keeps is cached (min_plant_score 0); scoring filters."""
    records, todo = {}, []
    for photo in photos:
        cached = cache_dir / f"{photo.stem}.json"
        if cached.is_file():
            records[photo.stem] = json.loads(cached.read_text(encoding="utf-8"))
        else:
            todo.append(photo)
    if not todo:
        return records

    import cv2  # the model's libraries load only when the model runs
    from tqdm import tqdm

    from weedseg.deploy.inference import load_package, masks_on_cpu
    from weedseg.visualize import draw_plants

    model = load_package(resolve(config["model"]), config["device"], config["amp"])
    if model.device.type == "cuda":  # full-size masks of 300 plants don't fit on the GPU
        masks_on_cpu(model)
    cache_dir.mkdir(parents=True, exist_ok=True)
    if drawings_dir is not None:
        drawings_dir.mkdir(parents=True, exist_ok=True)
    min_score = config["min_plant_score"]
    if min_score is None:
        min_score = model.info["handoff"]["min_plant_score"]
    for photo in tqdm(todo, desc=f"predicting on {model.device}"):
        image = cv2.imread(str(photo.path), cv2.IMREAD_COLOR)
        if image is None:
            raise FileNotFoundError(f"Can't read the image {photo.path}")
        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        tiles = config["tiles"]
        if tiles:
            plants, at_cap = predict_tiled(model, rgb, tiles["size"], tiles["overlap"])
        else:
            plants = model.predict(rgb, min_plant_score=0.0)
            at_cap = len(plants) >= model.info["detector"]["detections_per_image"]
        record = {"image": str(photo.path), "width": image.shape[1], "height": image.shape[0],
                  "model": resolve(config["model"]).name, "view": view_name(tiles),
                  "at_cap": at_cap, "plants": model.to_json(plants)}
        (cache_dir / f"{photo.stem}.json").write_text(json.dumps(record), encoding="utf-8")
        records[photo.stem] = record
        if drawings_dir is not None:
            shown = [p for p in plants if p["plant_score"] >= min_score]
            cv2.imwrite(str(drawings_dir / f"{photo.stem}.jpg"),
                        draw_plants(image, shown, model.codes, "code", 0.35))
    return records


def package_info(folder: Path) -> dict[str, Any]:
    """The package's model.json."""
    return json.loads((folder / "model.json").read_text(encoding="utf-8"))


# --- report ---


def _share(value: float | None) -> str:
    return "-" if value is None else f"{value:.1%}"


def _table(rows: list[dict[str, Any]], columns: dict[str, str]) -> list[str]:
    lines = ["| " + " | ".join(columns.values()) + " |",
             "|" + "---|" * len(columns)]
    for row in rows:
        cells = [_share(row[k]) if k.endswith(("share", "right")) else str(row[k])
                 for k in columns]
        lines.append("| " + " | ".join(cells) + " |")
    return lines


def _write_csv(rows: list[dict[str, Any]], path: Path) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def write_report(config: dict[str, Any], stem: Path) -> str:
    """Run (or reuse) the predictions, score them, write <stem>.md, <stem>_trays.csv,
    <stem>_treatments.csv and <stem>_confusion.csv; return the markdown."""
    folder = resolve(config["model"])
    info = package_info(folder)
    # the sown weeds' families even when the classifier lacks one of them
    families = {code: row["family_name"]
                for code, row in load_taxa(resolve(config["eppo_taxa"])).items()}
    families.update({c["code"]: c["family"] for c in info["classes"]})
    photos = find_photos(resolve(config["images_dir"]), load_plots(resolve(config["plots"])),
                         load_treatments(resolve(config["treatments"])), config["days"])
    if not photos:
        raise SystemExit(f"No photos under {config['images_dir']}")
    out_dir = output_folder(config)
    records = predict_photos(photos, config, out_dir / "predictions",
                             out_dir / "drawings" if config["save_drawings"] else None)

    min_score = config["min_plant_score"]
    if min_score is None:
        min_score = info["handoff"]["min_plant_score"]
    hand_off = config["hand_off_below"]
    if hand_off is None:
        hand_off = info["handoff"]["zero_shot_below_species_probability"]
    cap = info["detector"]["detections_per_image"]
    plants = {p.stem: kept_plants(records[p.stem], min_score, config["edge_margin"])
              for p in photos}
    # the detector stops at `cap` detections: a photo (or tile) that reaches it has more
    # plants. Whole-photo records made before 2026-12-01's tiling lack "at_cap".
    trays = [tray_row(p, plants[p.stem], families,
                      records[p.stem].get("at_cap", len(records[p.stem]["plants"]) >= cap))
             for p in photos]
    treatments = treatment_rows(trays)
    known = {c["code"] for c in info["classes"]}
    single = single_species_rows(photos, plants, families, known, hand_off)
    table = confusion(photos, plants)

    stem.parent.mkdir(parents=True, exist_ok=True)
    _write_csv(trays, stem.with_name(stem.name + "_trays.csv"))
    _write_csv(treatments, stem.with_name(stem.name + "_treatments.csv"))
    totals = Counter()
    for counts in table.values():
        totals.update(counts)
    classes = [code for code, _ in totals.most_common()]
    _write_csv([{"treatment": label, **{c: counts[c] for c in classes}}
                for label, counts in table.items()],
               stem.with_name(stem.name + "_confusion.csv"))

    # the headline: trays with weeds sown, all of them classes of the classifier
    scored = [r for r, p in zip(trays, photos) if p.sown and set(p.sown) <= known]
    broadleaf = sum(r["broadleaf"] for r in scored)
    sown = sum(r["broadleaf_sown"] for r in scored)
    scored_treatments = sorted({r["treatment"] for r in scored})
    unknown = sorted({c for p in photos for c in p.sown} - known)
    shown = classes[:config["confusion_columns"]]
    lines = [
        f"# Mesocosm species check, {folder.name}, {view_name(config['tiles'])}", "",
        (f"{len(photos)} photos ({', '.join(sorted({p.day.isoformat() for p in photos}))}), "
        f"plants at plant score >= {min_score}, centre outside the outer "
        f"{config['edge_margin']:.0%} of the photo. Broadleaf and grass come from the "
        f"predicted class. See docs/datasets/mesocosm.md."), "",
        (f"**Broadleaf plants named as a sown weed**: "
        f"{_share(sown / broadleaf if broadleaf else None)} of {broadleaf}, in the trays "
        f"whose sown weeds are all classes of the classifier "
        f"({', '.join(scored_treatments) or 'none'})."
        + (f" Sown but not a class (right as other_plant): {', '.join(unknown)}."
           if unknown else "")), "",
        (f"Photos whose detections reached the detector's cap ({cap}): "
        f"{sum(r['at_cap'] for r in trays)} of {len(trays)}; they hold more plants than found."),
        "", "## One sown broadleaf weed", "",
        (f"Trays where a single broadleaf weed was sown: share of the broadleaf plants named "
        f"as expected; `sure`: plants at species probability >= {hand_off} (the export "
        f"names these, the rest go to the zero-shot model). A species the classifier lacks "
        f"is expected as other_plant, and its plants include those called other_plant, "
        f"wheat among them: compare with other_plant in the wheat-only trays (t1)."), "",
        *_table(single, {"day": "day", "species": "species", "expected": "expected",
                         "trays": "trays", "plants": "plants", "right": "named as expected",
                         "sure": "sure", "sure_right": "sure, named as expected"}),
        "", "## Per treatment", "",
        *_table(treatments, {"day": "day", "treatment": "treatment", "sown": "sown",
                             "trays": "trays", "plants": "plants",
                             "handed_off": "handed off", "grass": "grass",
                             "other_plant": "other_plant", "broadleaf": "broadleaf",
                             "broadleaf_sown_share": "broadleaf sown",
                             "trays_at_cap": "at cap"}),
        "", "## Predicted classes per treatment (all days)", "",
        f"The {len(shown)} most frequent classes; all of them in the _confusion.csv.", "",
        "| treatment | " + " | ".join(f"`{c}`" for c in shown) + " | rest |",
        "|" + "---|" * (len(shown) + 2),
        *[f"| {label} | " + " | ".join(str(counts[c]) for c in shown)
          + f" | {counts.total() - sum(counts[c] for c in shown)} |"
          for label, counts in table.items()],
        "", "## Per tray", "", f"In {stem.name}_trays.csv.",
    ]
    text = "\n".join(lines) + "\n"
    stem.with_suffix(".md").write_text(text, encoding="utf-8")
    return text
