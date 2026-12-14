from pathlib import Path
import json
import random
import numpy as np
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import Dataset, DataLoader
import os
from model_def import GestureTransformer, FEATURES

MAX_SEQ_LEN = 30
NUM_CLASSES = 3
LABEL_MAP = {"pedra": 0, "papel": 1, "tesoura": 2}
LABEL_MAP_INV = {0: "pedra", 1: "papel", 2: "tesoura"}

dataset_path = str(Path(__file__).resolve().parent / "sequence_dataset.json")
model_path = str(Path(__file__).resolve().parent / "transformer_model.pt")

with open(dataset_path) as f:
    data = json.load(f)["sequences"]

all_frames = torch.stack([torch.tensor(d["frames"][:MAX_SEQ_LEN], dtype=torch.float32) for d in data])
all_labels = torch.tensor([LABEL_MAP[d["label"]] for d in data])

# Class weights to balance imbalanced data
class_counts = torch.bincount(all_labels)
class_weights = 1.0 / class_counts.float()
class_weights = class_weights / class_weights.sum() * NUM_CLASSES
print(f"Class counts: {class_counts}")
print(f"Class weights: {class_weights}")

n = len(all_labels)
perm = torch.randperm(n)
split = int(n * 0.8)
train_frames = all_frames[perm[:split]]
train_labels = all_labels[perm[:split]]
test_frames = all_frames[perm[split:]]
test_labels = all_labels[perm[split:]]
print(f"Treino: {len(train_frames)}, Teste: {len(test_frames)}")

class VarSeqDataset(Dataset):
    def __init__(self, frames, labels, augment=True):
        self.frames = frames
        self.labels = labels
        self.augment = augment

    def __len__(self):
        return len(self.labels)

    def __getitem__(self, idx):
        seq = self.frames[idx]
        seq_len = len(seq)
        win_len = random.randint(2, MAX_SEQ_LEN)
        start = max(0, seq_len - win_len)

        out = seq[start:seq_len].clone()
        if self.augment and random.random() < 0.3:
            noise = torch.randn_like(out) * 0.01
            out = out + noise
        return out, self.labels[idx]

def collate_fn(batch):
    seqs, labels = zip(*batch)
    lengths = torch.tensor([len(s) for s in seqs])
    max_len = lengths.max().item()
    padded = torch.zeros(len(seqs), max_len, FEATURES)
    mask = torch.ones(len(seqs), max_len, dtype=torch.bool)
    for i, (s, l) in enumerate(zip(seqs, lengths)):
        padded[i, :l] = s
        mask[i, :l] = False
    return padded, torch.tensor(labels), mask

train_ds = VarSeqDataset(train_frames, train_labels, augment=True)
test_ds = VarSeqDataset(test_frames, test_labels, augment=False)
train_loader = DataLoader(train_ds, batch_size=16, shuffle=True, collate_fn=collate_fn)
test_loader = DataLoader(test_ds, batch_size=16, collate_fn=collate_fn)

model = GestureTransformer()
optimizer = optim.AdamW(model.parameters(), lr=0.001, weight_decay=1e-4)
scheduler = optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=80)
criterion = nn.CrossEntropyLoss(weight=class_weights)

best_acc = 0
for epoch in range(120):
    model.train()
    total_loss = 0
    for Xb, yb, mask in train_loader:
        optimizer.zero_grad()
        loss = criterion(model(Xb, mask), yb)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        total_loss += loss.item()
    scheduler.step()

    model.eval()
    correct = 0
    total = 0
    with torch.no_grad():
        for Xb, yb, mask in test_loader:
            preds = model(Xb, mask).argmax(dim=1)
            correct += (preds == yb).sum().item()
            total += yb.size(0)
    acc = correct / total * 100

    if epoch % 10 == 0:
        print(f"Epoch {epoch:3d} | loss={total_loss/len(train_loader):.4f} | acc={acc:.1f}%")

    if acc > best_acc:
        best_acc = acc
        torch.save(model.state_dict(), model_path)

print(f"\nMelhor acuracia: {best_acc:.1f}%")

print("\n=== Predicao (ultimos N frames) ===")
model.load_state_dict(torch.load(model_path, map_location="cpu", weights_only=True))
model.eval()
with torch.no_grad():
    for nf in [2, 3, 5, 10, 15, 20, 30]:
        correct = 0
        total = 0
        for i in range(len(test_frames)):
            seq = test_frames[i]
            start = max(0, len(seq) - nf)
            inp = seq[start:start+nf].unsqueeze(0)
            mask = torch.zeros(1, inp.size(1), dtype=torch.bool)
            pred = model(inp, mask).argmax(dim=1).item()
            if pred == test_labels[i].item():
                correct += 1
            total += 1
        print(f"  {nf:2d} frames: {correct/total*100:.1f}%")

print(f"\nSalvo em {model_path} (melhor: {best_acc:.1f}%)")
