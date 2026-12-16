"""1D-CNN on raw 2-sec windows. Channels: vert, hacc, gyro_mag (+ speed as extra input).

Run from ai/:  python train_cnn.py        -> models/cnn.pt
Channels do not depend on how the phone is mounted (RoadSens vertical = y, PVS vertical = z).
Windows with no GPS speed are left out (same rule as rf.joblib).
"""
from pathlib import Path

import numpy as np
import torch
from sklearn.model_selection import GroupShuffleSplit
from torch import nn

from data_split import SEED, class_counts, load_all, split_masks, usable
from features import CLASSES

MODEL_PATH = Path(__file__).resolve().parent / "models/cnn.pt"
EPOCHS, PATIENCE, BATCH, LR = 40, 6, 128, 1e-3


class Net(nn.Module):
    def __init__(self, n_channels: int = 3, n_classes: int = 3):
        super().__init__()
        blocks, c_in = [], n_channels
        for c_out in (16, 32, 64):
            blocks += [nn.Conv1d(c_in, c_out, 5, padding=2), nn.BatchNorm1d(c_out), nn.ReLU(), nn.MaxPool1d(2)]
            c_in = c_out
        self.conv = nn.Sequential(*blocks)
        self.head = nn.Sequential(nn.Linear(64 + 1, 32), nn.ReLU(), nn.Linear(32, n_classes))

    def forward(self, x: torch.Tensor, speed: torch.Tensor) -> torch.Tensor:
        z = self.conv(x).mean(dim=2)  # global average pool
        return self.head(torch.cat([z, speed[:, None]], dim=1))


def prepare(chans: np.ndarray, speed: np.ndarray, scale: dict):
    x = (chans / scale["chan_std"][None, :, None]).astype(np.float32)
    s = ((speed - scale["speed_mean"]) / scale["speed_std"]).astype(np.float32)
    return torch.from_numpy(x), torch.from_numpy(s)


def predict_cnn(path: Path, chans: np.ndarray, speed: np.ndarray) -> np.ndarray:
    ck = torch.load(path, weights_only=False)
    net = Net()
    net.load_state_dict(ck["state"])
    net.eval()
    x, s = prepare(chans, speed, ck["scale"])
    with torch.no_grad():
        return net(x, s).argmax(dim=1).numpy()


def run_epoch(net, x, s, y, loss_fn, opt=None) -> float:
    train = opt is not None
    net.train(train)
    order = torch.randperm(len(y)) if train else torch.arange(len(y))
    total = 0.0
    with torch.set_grad_enabled(train):
        for i in range(0, len(y), BATCH):
            b = order[i:i + BATCH]
            loss = loss_fn(net(x[b], s[b]), y[b])
            if train:
                opt.zero_grad()
                loss.backward()
                opt.step()
            total += loss.item() * len(b)
    return total / len(y)


def main() -> None:
    torch.manual_seed(SEED)
    np.random.seed(SEED)
    table, chans = load_all()
    train, _ = split_masks(table)
    mask = train & usable(table, "speed")
    idx = np.flatnonzero(mask)
    # validation split taken from TRAIN sessions (by session), used only for early stopping
    tr_i, va_i = next(GroupShuffleSplit(1, test_size=0.15, random_state=SEED)
                      .split(idx, groups=table.loc[idx, "session_id"]))
    tr, va = idx[tr_i], idx[va_i]
    assert not set(table.loc[tr, "session_id"]) & set(table.loc[va, "session_id"])

    scale = {"chan_std": chans[tr].std(axis=(0, 2)) + 1e-6,
             "speed_mean": float(table.loc[tr, "speed"].mean()), "speed_std": float(table.loc[tr, "speed"].std())}
    x_tr, s_tr = prepare(chans[tr], table.loc[tr, "speed"].to_numpy(), scale)
    x_va, s_va = prepare(chans[va], table.loc[va, "speed"].to_numpy(), scale)
    y_tr = torch.from_numpy(table.loc[tr, "y"].to_numpy())
    y_va = torch.from_numpy(table.loc[va, "y"].to_numpy())

    counts = np.bincount(y_tr.numpy(), minlength=len(CLASSES)).astype(float)
    weights = torch.tensor(counts.sum() / (len(CLASSES) * np.maximum(counts, 1)), dtype=torch.float32)
    loss_fn = nn.CrossEntropyLoss(weight=weights)
    net = Net()
    opt = torch.optim.Adam(net.parameters(), lr=LR)

    best, best_state, bad = np.inf, None, 0
    for epoch in range(EPOCHS):
        tl = run_epoch(net, x_tr, s_tr, y_tr, loss_fn, opt)
        vl = run_epoch(net, x_va, s_va, y_va, loss_fn)
        if vl < best - 1e-4:
            best, bad = vl, 0
            best_state = {k: v.clone() for k, v in net.state_dict().items()}
        else:
            bad += 1
        print(f"epoch {epoch + 1:2d}  train loss {tl:.3f}  val loss {vl:.3f}")
        if bad >= PATIENCE:
            break
    MODEL_PATH.parent.mkdir(exist_ok=True)
    torch.save({"state": best_state, "scale": scale, "classes": CLASSES, "channels": ["vert", "hacc", "gyro_mag"]},
               MODEL_PATH)
    print(f"saved {MODEL_PATH.name} ({MODEL_PATH.stat().st_size / 1e6:.2f} MB); "
          f"train {class_counts(table, np.isin(np.arange(len(table)), tr))}, "
          f"val {class_counts(table, np.isin(np.arange(len(table)), va))}")


if __name__ == "__main__":
    main()
