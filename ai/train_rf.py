"""Train Random Forest (two variants) on RoadSens + PVS train sessions.

Run from ai/:  python train_rf.py
  rf.joblib          all features (speed, speed drop, jolt/speed)   <- default, as in CLAUDE.md
  rf_nospeed.joblib  same without the 3 speed features (shortcut check, see reports/)
"""
from pathlib import Path

import joblib
import matplotlib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import RandomForestClassifier

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from data_split import SEED, class_counts, feature_set, load_all, split_masks, usable
from features import CLASSES

HERE = Path(__file__).resolve().parent
MODELS, REPORTS = HERE / "models", HERE / "reports"
MAX_MB = 50


def make_rf(min_samples_leaf: int = 1) -> RandomForestClassifier:
    return RandomForestClassifier(n_estimators=300, class_weight="balanced",
                                  min_samples_leaf=min_samples_leaf, random_state=SEED, n_jobs=-1)


def train_variant(table: pd.DataFrame, train: np.ndarray, variant: str):
    feats = feature_set(variant)
    mask = train & usable(table, variant)
    model = make_rf().fit(table.loc[mask, feats], table.loc[mask, "y"])
    return model, feats, mask


def save_bundle(path: Path, model, feats: list, variant: str) -> float:
    bundle = {"model": model, "features": feats, "classes": CLASSES, "variant": variant,
              "versions": {"sklearn": sklearn.__version__, "numpy": np.__version__, "pandas": pd.__version__,
                           "joblib": joblib.__version__}}
    joblib.dump(bundle, path, compress=3)
    return path.stat().st_size / 1e6


def plot_importance(model, feats: list, out: Path) -> None:
    order = np.argsort(model.feature_importances_)
    fig, ax = plt.subplots(figsize=(5, 3.5))
    ax.barh(np.array(feats)[order], model.feature_importances_[order])
    ax.set_xlabel("importance")
    ax.set_title("Random Forest feature importance")
    fig.tight_layout()
    fig.savefig(out, dpi=120)
    plt.close(fig)


def main() -> None:
    MODELS.mkdir(exist_ok=True)
    REPORTS.mkdir(exist_ok=True)
    table, _ = load_all()
    train, _ = split_masks(table)
    for variant, fname in (("speed", "rf.joblib"), ("nospeed", "rf_nospeed.joblib")):
        model, feats, mask = train_variant(table, train, variant)
        mb = save_bundle(MODELS / fname, model, feats, variant)
        assert mb < MAX_MB, f"{fname} is {mb:.1f} MB (limit {MAX_MB})"
        print(f"{fname}: {mb:.1f} MB, trained on {int(mask.sum())} windows {class_counts(table, mask)}")
        if variant == "speed":
            plot_importance(model, feats, REPORTS / "rf_feature_importance.png")


if __name__ == "__main__":
    main()
