import csv
import json
from datetime import date
from itertools import pairwise
from pathlib import Path

import numpy as np
import pytest

from weedseg.config import load_config
from weedseg.mesocosm import (
    GRASS,
    OFF_PLAN,
    OTHER_PLANT,
    SOWN,
    Photo,
    campaign_of,
    find_photos,
    kept_plants,
    load_plots,
    load_treatments,
    near_edge,
    parse_name,
    plant_kind,
    predict_tiled,
    single_species_rows,
    tile_starts,
    tile_windows,
    tray_row,
    write_report,
)
from weedseg.paths import resolve

FAMILIES = {"ALOMY": "Poaceae", "LOLPE": "Poaceae", "SINAR": "Brassicaceae",
            "VERPE": "Plantaginaceae", "VERHE": "Plantaginaceae", "CHEAL": "Amaranthaceae",
            "other_plant": ""}


def plant(species, probability=0.9, score=0.9, box=(100, 100, 20, 20)):
    return {"species": species, "species_probability": probability, "plant_score": score,
            "box": list(box), "send_to_zero_shot": probability < 0.7}


def photo(treatment="t5", sown=("SINAR",), stem="20250210_A05"):
    day, plot = parse_name(stem)
    return Photo(Path(f"{stem}.JPG"), day, plot, campaign_of(day), treatment, sown)


def test_parse_name_and_campaign():
    assert parse_name("20250210_B02") == (date(2025, 2, 10), "B02")
    assert campaign_of(date(2024, 12, 13)) == campaign_of(date(2025, 2, 10)) == "2024-2025"
    assert campaign_of(date(2025, 10, 1)) == "2025-2026"
    with pytest.raises(ValueError):
        parse_name("IMG_0001")


def test_shipped_tables_cover_every_tray_of_both_campaigns():
    plots = load_plots(resolve("configs/mesocosm/plots.csv"))
    treatments = load_treatments(resolve("configs/mesocosm/treatments.csv"))
    for campaign in ("2024-2025", "2025-2026"):
        trays = {plot: t for (c, plot), t in plots.items() if c == campaign}
        assert len(trays) == 36  # A-C rows 1-8, D-E rows 1-6
        assert set(trays.values()) == set(treatments)  # t1-t9, 4 trays each
        assert all(list(trays.values()).count(t) == 4 for t in treatments)
    assert treatments["t1"] == () and treatments["t2"] == ("SINAR", "VERPE")


def test_plant_kind_uses_the_predicted_family():
    assert plant_kind("SINAR", ("SINAR",), FAMILIES) == SOWN
    assert plant_kind("CHEAL", ("SINAR",), FAMILIES) == OFF_PLAN
    assert plant_kind("ALOMY", ("SINAR",), FAMILIES) == GRASS  # wheat or ALOMY: not scored
    assert plant_kind("other_plant", ("SINAR",), FAMILIES) == OTHER_PLANT


def test_rim_and_low_scores_are_left_out():
    assert near_edge([0, 0, 10, 10], 1000, 1000, 0.03)
    assert not near_edge([490, 490, 20, 20], 1000, 1000, 0.03)
    record = {"width": 1000, "height": 1000,
              "plants": [plant("SINAR"), plant("SINAR", score=0.3),
                         plant("SINAR", box=(980, 500, 10, 10))]}
    assert len(kept_plants(record, 0.5, 0.03)) == 1


def test_tray_row_counts_kinds_and_cap():
    plants = [plant("SINAR"), plant("SINAR", 0.5), plant("CHEAL"), plant("ALOMY"),
              plant("other_plant")]
    row = tray_row(photo(), plants, FAMILIES, at_cap=True)
    assert (row["plants"], row["grass"], row["other_plant"], row["broadleaf"]) == (5, 1, 1, 3)
    assert row["broadleaf_sown_share"] == pytest.approx(2 / 3)
    assert row["handed_off"] == 1 and row["at_cap"]
    assert row["per_sown"] == "SINAR 2" and row["top_off_plan"] == "CHEAL 1"


def test_single_species_skips_trays_with_two_broadleaf_weeds():
    one = photo("t4", ("ALOMY", "VERHE"), "20250210_A06")  # ALOMY is a grass: one broadleaf
    two = photo("t2", ("SINAR", "VERPE"), "20250210_B02")
    plants = {one.stem: [plant("VERHE"), plant("VERPE", 0.5), plant("ALOMY")],
              two.stem: [plant("SINAR")]}
    known = set(FAMILIES)
    rows = single_species_rows([one, two], plants, FAMILIES, known, hand_off_below=0.7)
    assert len(rows) == 1
    row = rows[0]
    assert (row["species"], row["expected"], row["trays"], row["plants"]) == (
        "VERHE", "VERHE", 1, 2)
    assert row["right"] == 0.5 and row["sure"] == 1 and row["sure_right"] == 1.0


def test_single_species_without_a_class_is_right_as_other_plant():
    tray = photo("t8", ("VERHE",), "20250210_A08")
    plants = {tray.stem: [plant("other_plant"), plant("VERPE"), plant("ALOMY")]}
    known = set(FAMILIES) - {"VERHE"}
    [row] = single_species_rows([tray], plants, FAMILIES, known, hand_off_below=0.7)
    assert (row["expected"], row["plants"], row["right"]) == ("other_plant", 2, 0.5)


def test_find_photos_filters_days_and_rejects_unknown_plots(tmp_path):
    plots = {("2024-2025", "A05"): "t5"}
    treatments = {"t5": ("SINAR",)}
    (tmp_path / "10_02_2025").mkdir()
    (tmp_path / "10_02_2025" / "20250210_A05.JPG").touch()
    (tmp_path / "20241213_A05.JPG").touch()
    found = find_photos(tmp_path, plots, treatments, ["2025-02-10"])
    assert [(p.stem, p.treatment, p.sown) for p in found] == [
        ("20250210_A05", "t5", ("SINAR",))]
    (tmp_path / "20250210_B01.JPG").touch()
    with pytest.raises(KeyError):
        find_photos(tmp_path, plots, treatments, None)


def test_write_report_from_cached_predictions(tmp_path):
    """The whole report, with predictions already cached, so no model is loaded."""
    package = tmp_path / "pkg"
    package.mkdir()
    (package / "model.json").write_text(json.dumps({
        "classes": [{"code": c, "family": f} for c, f in FAMILIES.items() if c != "VERHE"],
        "handoff": {"min_plant_score": 0.5, "zero_shot_below_species_probability": 0.7},
        "detector": {"detections_per_image": 300}}), encoding="utf-8")
    images = tmp_path / "images"
    images.mkdir()
    out = tmp_path / "out"
    (out / "predictions").mkdir(parents=True)
    cases = {"20250210_A05": [plant("SINAR"), plant("CHEAL")],   # t5 SINAR
             "20250210_A04": [plant("LOLPE"), plant("CHEAL")],   # t1 wheat only
             "20250210_A08": [plant("CHEAL")]}                   # t8 VERHE, not a class
    for stem, plants in cases.items():
        (images / f"{stem}.JPG").touch()
        (out / "predictions" / f"{stem}.json").write_text(json.dumps(
            {"width": 1000, "height": 1000, "plants": plants}), encoding="utf-8")
    config = load_config("configs/evaluate_mesocosm.yaml")
    config.update(model=str(package), images_dir=str(images), output_dir=str(out),
                  days=None)
    text = write_report(config, out / "report")
    # only t5 counts in the headline: t1 has no weed sown, t8's VERHE is not a class
    assert "Broadleaf plants named as a sown weed**: 50.0% of 2, in the trays" in text
    assert "(t5). Sown but not a class (right as other_plant): VERHE." in text
    with open(out / "report_trays.csv", encoding="utf-8") as f:
        trays = {row["photo"]: row for row in csv.DictReader(f)}
    assert trays["20250210_A04"]["treatment"] == "t1"
    assert trays["20250210_A04"]["grass"] == "1"
    assert (out / "report_confusion.csv").is_file()


def test_tiles_overlap_enough_and_their_cores_cover_the_photo_once():
    assert tile_starts(1000, 2400, 400) == [0]  # a photo smaller than a tile: one tile
    starts = tile_starts(4300, 2400, 400)
    assert starts[0] == 0 and starts[-1] == 4300 - 2400
    assert all(b - a <= 2400 - 400 for a, b in pairwise(starts))
    windows = tile_windows(4300, 3500, 2400, 400)
    assert len(windows) == 4
    covered = np.zeros((3500, 4300), int)
    for x0, y0, x1, y1, (cx0, cy0, cx1, cy1) in windows:
        assert x0 <= cx0 < cx1 <= x1 and y0 <= cy0 < cy1 <= y1  # core inside its tile
        covered[round(cy0):round(cy1), round(cx0):round(cx1)] += 1
    assert (covered == 1).all()


class FakeModel:
    """Finds fixed plants (photo px) wherever a tile shows their whole box."""

    def __init__(self, image, boxes):
        self.image, self.boxes = image, boxes
        self.info = {"detector": {"detections_per_image": 3}}

    def predict(self, tile, min_plant_score, masks):
        # where the tile lies in the photo: each fake pixel holds y * width + x
        y0, x0 = divmod(int(tile[0, 0, 0]), self.image.shape[1])
        h, w = tile.shape[:2]
        return [{"box": [x - x0, y - y0, bw, bh], "plant_score": 0.9 - i / 10,
                 "polygons": [[[x - x0, y - y0], [x - x0 + bw, y - y0], [x - x0, y - y0 + bh]]],
                 "mask": np.zeros((h, w), bool)}
                for i, (x, y, bw, bh) in enumerate(self.boxes)
                if x0 <= x and y0 <= y and x + bw <= x0 + w and y + bh <= y0 + h]


def test_predict_tiled_keeps_each_plant_once_in_photo_pixels():
    height, width = 300, 500
    image = np.arange(height * width, dtype=np.int64).reshape(height, width, 1)
    boxes = [(10, 10, 20, 20),     # in one tile only
             (240, 100, 20, 20)]   # in the overlap of both tiles
    model = FakeModel(image, boxes)
    plants, at_cap = predict_tiled(model, image, size=300, overlap=100)
    assert sorted(p["box"][:2] for p in plants) == [[10, 10], [240, 100]]
    assert all("mask" not in p for p in plants)
    assert plants[1]["polygons"][0][0] == plants[1]["box"][:2]
    assert not at_cap
    model.info = {"detector": {"detections_per_image": 2}}  # the first tile holds both
    assert predict_tiled(model, image, size=300, overlap=100)[1]  # a tile found its cap
