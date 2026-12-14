from pathlib import Path
import json
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import cross_val_score, train_test_split, GridSearchCV
from sklearn.metrics import classification_report
import joblib
import os

dataset_path = str(Path(__file__).resolve().parent / "dataset.json")
model_path = str(Path(__file__).resolve().parent / "gesture_model.pkl")

with open(dataset_path) as f:
    data = json.load(f)

X = np.array([d["landmarks"] for d in data])
y = np.array([d["label"] for d in data])

print(f"Amostras: {len(X)}")
print(f"Features: {X.shape[1]}")

scores = cross_val_score(RandomForestClassifier(n_estimators=100, random_state=42), X, y, cv=5)
print(f"Acurácia cross-validation: {scores.mean()*100:.1f}% (+/- {scores.std()*100:.1f}%)")

X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
clf = RandomForestClassifier(n_estimators=100, random_state=42)
clf.fit(X_train, y_train)
y_pred = clf.predict(X_test)
print("\nRelatório de classificação:")
print(classification_report(y_test, y_pred, digits=3))

joblib.dump(clf, model_path)
print(f"\nModelo salvo em {model_path}")
