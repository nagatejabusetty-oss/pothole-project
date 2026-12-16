"""Per-model, per-source metrics + confusion matrices.

Run from ai/:  python evaluate.py     (evaluates every saved model that exists)
"""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support

from features import CLASSES

REPORTS = Path(__file__).resolve().parent / "reports"
POTHOLE = CLASSES.index("pothole")


def metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    labels = list(range(len(CLASSES)))
    p, r, f, s = precision_recall_fscore_support(y_true, y_pred, labels=labels, zero_division=0)
    cm = confusion_matrix(y_true, y_pred, labels=labels)
    non_pothole = y_true != POTHOLE
    out = {
        "n_windows": int(len(y_true)),
        "support": {c: int(s[i]) for i, c in enumerate(CLASSES)},
        "precision": {c: round(float(p[i]), 4) for i, c in enumerate(CLASSES)},
        "recall": {c: round(float(r[i]), 4) for i, c in enumerate(CLASSES)},
        "f1": {c: round(float(f[i]), 4) for i, c in enumerate(CLASSES)},
        "confusion_matrix": cm.tolist(),
        "classes": CLASSES,
        # bump / normal windows wrongly called pothole (the only number PVS can give us)
        "false_pothole_rate": round(float((y_pred[non_pothole] == POTHOLE).mean()), 4) if non_pothole.any() else None,
    }
    return out


def save_report(model: str, source: str, y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    REPORTS.mkdir(exist_ok=True)
    m = metrics(y_true, y_pred)
    (REPORTS / f"{model}_{source}.json").write_text(json.dumps(m, indent=2))
    fig, ax = plt.subplots(figsize=(4, 3.6))
    cm = np.array(m["confusion_matrix"])
    ax.imshow(cm, cmap="Blues")
    ax.set_xticks(range(3), CLASSES)
    ax.set_yticks(range(3), CLASSES)
    ax.set_xlabel("predicted")
    ax.set_ylabel("true")
    ax.set_title(f"{model} on {source}")
    for i in range(3):
        for j in range(3):
            ax.text(j, i, cm[i, j], ha="center", va="center", color="black" if cm[i, j] < cm.max() / 2 else "white")
    fig.tight_layout()
    fig.savefig(REPORTS / f"{model}_{source}_cm.png", dpi=120)
    plt.close(fig)
    return m


def write_summary() -> None:
    """reports/summary.md - built ONLY from the saved <model>_<source>.json files."""
    lines = ["| model | test set | pothole windows | pothole recall | pothole precision | false-pothole rate |",
             "|---|---|---|---|---|---|"]
    for f in sorted(REPORTS.glob("*_roadsens.json")) + sorted(REPORTS.glob("*_pvs.json")):
        model, source = f.stem.rsplit("_", 1)
        m = json.loads(f.read_text())
        has = m["support"]["pothole"] > 0
        lines.append(f"| {model} | {source} | {m['support']['pothole']} | "
                     f"{m['recall']['pothole'] if has else 'n/a'} | {m['precision']['pothole'] if has else 'n/a'} | "
                     f"{m['false_pothole_rate']} |")
    (REPORTS / "summary.md").write_text("\n".join(lines) + "\n")


def print_row(model: str, source: str, m: dict) -> None:
    rec, prec = m["recall"]["pothole"], m["precision"]["pothole"]
    shown = f"recall {rec:.2f}  precision {prec:.2f}" if m["support"]["pothole"] else "no potholes in this set"
    print(f"{model:<12}{source:<10}pothole {shown}   false-pothole {m['false_pothole_rate']}")


def main() -> None:
    import joblib

    from data_split import load_all, split_masks, usable

    table, chans = load_all()
    _, test = split_masks(table)
    for path in sorted((Path(__file__).resolve().parent / "models").glob("rf*.joblib")):
        bundle = joblib.load(path)
        name, variant = path.stem, bundle["variant"]
        for source in ("roadsens", "pvs"):
            mask = test & (table["source"] == source).to_numpy() & usable(table, variant)
            pred = bundle["model"].predict(table.loc[mask, bundle["features"]])
            print_row(name, source, save_report(name, source, table.loc[mask, "y"].to_numpy(), pred))
    cnn_path = Path(__file__).resolve().parent / "models/cnn.pt"
    if cnn_path.exists():
        from train_cnn import predict_cnn

        for source in ("roadsens", "pvs"):
            mask = test & (table["source"] == source).to_numpy() & usable(table, "speed")
            pred = predict_cnn(cnn_path, chans[mask], table.loc[mask, "speed"].to_numpy())
            print_row("cnn", source, save_report("cnn", source, table.loc[mask, "y"].to_numpy(), pred))
    write_summary()


if __name__ == "__main__":
    main()
