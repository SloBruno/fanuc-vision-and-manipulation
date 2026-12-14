from pathlib import Path
import json, os, torch, numpy as np
from collections import Counter
from model_def import GestureTransformer

# Check dataset
path = str(Path(__file__).resolve().parent / "sequence_dataset.json")
with open(path) as f:
    data = json.load(f)['sequences']
labels = [d['label'] for d in data]
cnt = Counter(labels)
print('Dataset distribution:', dict(cnt))
print('Total samples:', len(labels))
print('Avg frames per sample:', np.mean([len(d['frames']) for d in data]))

# Check model
model = GestureTransformer()
model_path = str(Path(__file__).resolve().parent / "transformer_model.pt")
model.load_state_dict(torch.load(model_path, map_location='cpu', weights_only=True))
model.eval()

# Test with random inputs
for label in ['pedra-like', 'papel-like', 'tesoura-like']:
    feats = np.random.randn(1, 5, 63)
    inp = torch.tensor(feats, dtype=torch.float32)
    mask = torch.zeros(1, 5, dtype=torch.bool)
    logits = model(inp, mask)
    probs = torch.softmax(logits, dim=1)[0].detach().numpy()
    pred = probs.argmax()
    m = {0:'pedra', 1:'papel', 2:'tesoura'}
    print(f'{label}: pedra={probs[0]:.3f} papel={probs[1]:.3f} tesoura={probs[2]:.3f} -> {m[pred.item()]}')

# Test with zeros
feats = np.zeros((1, 5, 63))
inp = torch.tensor(feats, dtype=torch.float32)
mask = torch.zeros(1, 5, dtype=torch.bool)
logits = model(inp, mask)
probs = torch.softmax(logits, dim=1)[0].detach().numpy()
print(f'zeros: pedra={probs[0]:.3f} papel={probs[1]:.3f} tesoura={probs[2]:.3f}')
