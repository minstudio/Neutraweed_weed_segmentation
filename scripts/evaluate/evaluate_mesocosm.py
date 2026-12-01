"""Does the two-stage model name the weeds that were sown? A check on the partner's mesocosm
photos, which have no labels but a known sowing per tray. Settings:
configs/evaluate_mesocosm.yaml. See weedseg.mesocosm for what is measured, and
docs/datasets/mesocosm.md for the photos.

Runs an exported package on the photos (a GPU is much faster, a CPU works); its predictions are
cached, so a second run only re-scores. Writes <output_dir>/mesocosm_<date>_<time>.md and its
CSVs, and prints the report.
"""

from datetime import datetime

from weedseg.config import load_config
from weedseg.mesocosm import write_report
from weedseg.paths import resolve

CONFIG = "configs/evaluate_mesocosm.yaml"


def main(config_path: str = CONFIG) -> None:
    config = load_config(config_path)
    out_dir = resolve(config["output_dir"].format(model=resolve(config["model"]).name))
    stem = out_dir / f"mesocosm_{datetime.now():%Y%m%d_%H%M%S}"
    print(write_report(config, stem))
    print(f"-> {stem}.md and its CSVs")


if __name__ == "__main__":
    main()
