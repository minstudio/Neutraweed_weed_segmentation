import csv
import json
from datetime import date
from pathlib import Path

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
    single_species_rows,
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
    row = tray_row(photo(), plants, FAMILIES, detections=300, cap=300)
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
