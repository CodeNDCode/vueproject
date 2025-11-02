# index_service/build_index.py
import os
import base64
import json
import numpy as np
import requests

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SAMPLES_DIR = os.path.join(PROJECT_ROOT, "samples_to_index")  # place audio files here
OUT_DIR = os.path.join(PROJECT_ROOT, "data")
EMBED_URL = "http://127.0.0.1:8001/embed/audio"  # ensure embed_service is running

os.makedirs(OUT_DIR, exist_ok=True)

files = [f for f in os.listdir(SAMPLES_DIR) if f.lower().endswith((".wav", ".mp3", ".flac", ".ogg"))]
if not files:
    raise SystemExit("No audio files found in samples_to_index/ — add some examples first.")

vectors = []
meta = []
for fname in sorted(files):
    path = os.path.join(SAMPLES_DIR, fname)
    print("Embedding:", fname)
    with open(path, "rb") as fh:
        b64 = base64.b64encode(fh.read()).decode()
    resp = requests.post(EMBED_URL, json={"audio_base64": b64})
    if resp.status_code != 200:
        print("Embed error:", resp.text)
        raise SystemExit(1)
    emb = resp.json().get("embedding")
    vectors.append(np.array(emb, dtype=np.float32))
    meta.append({"filename": fname, "path": path})

vectors = np.stack(vectors)
np.save(os.path.join(OUT_DIR, "vectors.npy"), vectors)
with open(os.path.join(OUT_DIR, "metadata.json"), "w", encoding="utf-8") as f:
    json.dump(meta, f, indent=2)

print("Wrote", vectors.shape, "to", OUT_DIR)
print("Now run index_service and call /rebuild (or restart) to build the ScaNN index.")
