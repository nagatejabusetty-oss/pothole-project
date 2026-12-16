"""Load windows from both datasets and split BY SESSION (never by row)."""
from typing import Dict, Tuple

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold, GroupShuffleSplit

from features import CLASSES, FEATURES, SPEED_FEATURES
from make_windows import load_windows

SEED = 42
PVS_TRAIN = {f"pvs_{i}" for i in range(1, 7)}  # sessions 1-6 train, 7-9 test


def load_all() -> Tuple[pd.DataFrame, np.ndarray]:
    """One table + channel array. Row i of the table matches channel i."""
    parts = [load_windows(s) for s in ("roadsens", "pvs")]
    table = pd.concat([p[0] for p in parts], ignore_index=True)
    chans = np.concatenate([p[1] for p in parts])
    table["y"] = table["label"].map({c: i for i, c in enumerate(CLASSES)})
    return table, chans


def split_masks(table: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray]:
    """Boolean masks (train, test). RoadSens 80/20 by session, PVS 1-6 / 7-9."""
    is_rs = (table["source"] == "roadsens").to_numpy()
    sessions = np.array(sorted(table.loc[is_rs, "session_id"].unique()))
    gss = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=SEED)
    tr_i, _ = next(gss.split(sessions, groups=sessions))
    rs_train = set(sessions[tr_i])
    train = np.where(is_rs, table["session_id"].isin(rs_train), table["session_id"].isin(PVS_TRAIN))
    test = ~train
    assert not set(table.loc[train, "session_id"]) & set(table.loc[test, "session_id"]), "leak!"
    return train, test


def roadsens_group_folds(table: pd.DataFrame, k: int = 5):
    """Yield (train_idx, test_idx) over RoadSens windows only, grouped by session."""
    rs = table[table["source"] == "roadsens"]
    for tr, te in GroupKFold(n_splits=k).split(rs, groups=rs["session_id"]):
        yield rs.index[tr].to_numpy(), rs.index[te].to_numpy()


def feature_set(name: str) -> list:
    """'speed' = all features. 'nospeed' = without speed, speed drop, jolt/speed."""
    return FEATURES if name == "speed" else [f for f in FEATURES if f not in SPEED_FEATURES]


def usable(table: pd.DataFrame, variant: str) -> np.ndarray:
    """With speed features we must drop windows with no GPS speed (never invent speed)."""
    return table["speed"].notna().to_numpy() if variant == "speed" else np.ones(len(table), bool)


def class_counts(table: pd.DataFrame, mask: np.ndarray) -> Dict[str, int]:
    return table.loc[mask, "label"].value_counts().to_dict()
