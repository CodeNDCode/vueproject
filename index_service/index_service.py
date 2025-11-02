# index_service.py
import os
import json
import time
from typing import Optional, List, Any
from fastapi import FastAPI, HTTPException, Body
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import numpy as np
import scann
import requests

# -----------------------
# Config (adjust if needed)
# -----------------------
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")   # expected: vectors.npy + metadata.json
EMBED_SERVICE_URL = "http://127.0.0.1:8001/embed/audio"  # your embed service endpoint (optional)
DEFAULT_K = 5

# -----------------------
# App + Models
# -----------------------
app = FastAPI(title="Index Service (ScaNN)")

# Allow requests from local dev (adjust origins for production)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:8080",
        "http://localhost:3000",
        "http://localhost",
        "http://127.0.0.1:8080",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class BuildRequest(BaseModel):
    vectors: Optional[List[List[float]]] = None
    ids: Optional[List[str]] = None
    num_neighbors: Optional[int] = DEFAULT_K
    # tuning params (optional)
    num_leaves: Optional[int] = 2000
    num_leaves_to_search: Optional[int] = 100
    training_sample_size: Optional[int] = 250000
    reorder: Optional[int] = 100

class SearchRequest(BaseModel):
    query: Optional[List[float]] = None
    k: Optional[int] = DEFAULT_K
    # allow client to request metadata-only results
    return_metadata: Optional[bool] = False

class AddRequest(BaseModel):
    id: str
    vector: Optional[List[float]] = None
    audio_base64: Optional[str] = None   # if you want service to fetch embedding for you

# -----------------------
# Internal state
# -----------------------
_vectors: Optional[np.ndarray] = None     # numpy array shape (N, D)
_ids: Optional[List[str]] = None          # list of ids (length N)
_metadata: List[dict] = []                # optional metadata per id
_scann_searcher = None
_dim: Optional[int] = None

# -----------------------
# Utilities
# -----------------------
def data_files_exist() -> bool:
    return os.path.exists(os.path.join(DATA_DIR, "vectors.npy")) and os.path.exists(os.path.join(DATA_DIR, "ids.json"))

def save_to_disk(path: str = DATA_DIR):
    global _vectors, _ids, _metadata
    if _vectors is None or _ids is None:
        raise RuntimeError("No index to save")
    os.makedirs(path, exist_ok=True)
    np.save(os.path.join(path, "vectors.npy"), _vectors)
    with open(os.path.join(path, "ids.json"), "w", encoding="utf-8") as f:
        json.dump(_ids, f)
    # optional metadata
    with open(os.path.join(path, "metadata.json"), "w", encoding="utf-8") as f:
        json.dump(_metadata, f)
    return True

def load_from_disk(path: str = DATA_DIR):
    global _vectors, _ids, _metadata, _dim, _scann_searcher
    vec_path = os.path.join(path, "vectors.npy")
    ids_path = os.path.join(path, "ids.json")
    meta_path = os.path.join(path, "metadata.json")
    if not os.path.exists(vec_path) or not os.path.exists(ids_path):
        raise FileNotFoundError("Saved vectors or ids not found")
    _vectors = np.load(vec_path)
    with open(ids_path, "r", encoding="utf-8") as f:
        _ids = json.load(f)
    if os.path.exists(meta_path):
        with open(meta_path, "r", encoding="utf-8") as f:
            _metadata = json.load(f)
    else:
        _metadata = [{} for _ in range(len(_ids))]
    _dim = int(_vectors.shape[1]) if _vectors is not None else None
    _scann_searcher = rebuild_searcher(_vectors)
    return True

def fetch_embedding_from_service(audio_base64: str) -> List[float]:
    """
    If you prefer to have the index service call your embed service,
    this helper will POST the base64 audio and expect JSON {embedding: [...]}
    """
    if not EMBED_SERVICE_URL:
        raise RuntimeError("EMBED_SERVICE_URL not configured")
    try:
        resp = requests.post(EMBED_SERVICE_URL, json={"audio_base64": audio_base64}, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        emb = data.get("embedding") or data.get("embeddings") or data.get("vector")
        if emb is None:
            raise RuntimeError("embedding key not present in embed service response")
        return emb
    except Exception as e:
        raise RuntimeError(f"Failed to fetch embedding: {e}")

# -----------------------
# ScaNN builder
# -----------------------
def rebuild_searcher(vectors: np.ndarray,
                     k_default: int = DEFAULT_K,
                     num_leaves: int = 2000,
                     num_leaves_to_search: int = 100,
                     training_sample_size: int = 250000,
                     reorder: int = 100):
    """
    Build and return a ScaNN searcher for the given vectors.
    Contains fallbacks for builder options that may throw on some builds.
    """
    global _scann_searcher
    if vectors is None or vectors.size == 0:
        raise ValueError("vectors is empty")
    db = vectors.astype(np.float32)
    try:
        builder = scann.builder(db, k_default, "dot_product")
        builder = builder.tree(num_leaves=num_leaves,
                               num_leaves_to_search=num_leaves_to_search,
                               training_sample_size=training_sample_size)
        # try adding AH and reorder - optional steps
        try:
            builder = builder.score_ah(2, anisotropic_quantization_threshold=0.2)
        except Exception:
            # not all builds support score_ah
            pass
        try:
            builder = builder.reorder(reorder)
        except Exception:
            pass
        searcher = builder.build()
    except Exception as e:
        # last-resort: simple brute-force scann (less efficient).
        # scann has a simple searcher for brute-force in some versions, otherwise fallback to numpy crop.
        raise RuntimeError(f"ScaNN build failed: {e}")
    _scann_searcher = searcher
    return searcher

# -----------------------
# API Endpoints
# -----------------------
@app.post("/build")
async def build_index(req: BuildRequest):
    """
    Build the index from a full set of vectors (N x D) and optional ids list.
    """
    global _vectors, _ids, _metadata, _dim
    if not req.vectors:
        raise HTTPException(status_code=400, detail="vectors are required")
    try:
        arr = np.array(req.vectors, dtype=np.float32)
        if arr.ndim != 2:
            raise HTTPException(status_code=400, detail="vectors must be 2D (N x D)")
        _vectors = arr
        if req.ids:
            if len(req.ids) != len(arr):
                raise HTTPException(status_code=400, detail="ids length must match vectors length")
            _ids = req.ids
        else:
            _ids = [str(i) for i in range(len(arr))]
        # align metadata length
        _metadata = [{} for _ in range(len(_ids))]
        _dim = int(_vectors.shape[1])
        # Build searcher
        rebuild_searcher(_vectors,
                         k_default=req.num_neighbors or DEFAULT_K,
                         num_leaves=req.num_leaves,
                         num_leaves_to_search=req.num_leaves_to_search,
                         training_sample_size=req.training_sample_size,
                         reorder=req.reorder)
        return {"status": "ok", "n": len(_vectors), "dim": _dim}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/add")
async def add_item(req: AddRequest):
    """
    Add a single id+vector. If audio_base64 is provided, will fetch embedding
    from EMBED_SERVICE_URL and use that vector.
    """
    global _vectors, _ids, _metadata, _dim
    try:
        if req.vector is None:
            if req.audio_base64 is None:
                raise HTTPException(status_code=400, detail="Either vector or audio_base64 must be provided")
            vec = fetch_embedding_from_service(req.audio_base64)
        else:
            vec = req.vector
        vec = np.array(vec, dtype=np.float32)
        if _vectors is None:
            # initialize
            _vectors = np.expand_dims(vec, axis=0)
            _ids = [req.id]
            _metadata = [{}]
            _dim = int(_vectors.shape[1])
        else:
            if vec.shape[0] != _dim:
                raise HTTPException(status_code=400, detail=f"vector dim mismatch: expected {_dim}")
            _vectors = np.vstack([_vectors, np.expand_dims(vec, axis=0)])
            _ids.append(req.id)
            _metadata.append({})
        # rebuild searcher (you may optimize by incremental rebuild strategies)
        rebuild_searcher(_vectors)
        return {"status": "added", "n": len(_ids)}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/search")
async def search(req: SearchRequest):
    """
    Query nearest neighbors. Provide query vector (or use audio_base64 via embed service if you extend).
    """
    global _scann_searcher, _vectors, _ids, _metadata
    if _scann_searcher is None:
        raise HTTPException(status_code=400, detail="index not built")
    if not req.query:
        raise HTTPException(status_code=400, detail="query vector required")
    q = np.array(req.query, dtype=np.float32)
    if q.ndim != 1:
        raise HTTPException(status_code=400, detail="query must be 1D vector")
    k = int(req.k) if req.k is not None else DEFAULT_K
    try:
        neighbors, distances = _scann_searcher.search_batched(np.expand_dims(q, axis=0), final_num_neighbors=k)
        neigh_indices = neighbors[0].tolist()
        dists = distances[0].tolist()
        # map indices to ids, guard out-of-range slots (ScaNN can return -1 or large sentinel)
        mapped = []
        for idx, dist in zip(neigh_indices, dists):
            try:
                if int(idx) < 0 or int(idx) >= len(_ids):
                    mapped.append({"id": None, "index": int(idx), "distance": float(dist), "metadata": None})
                else:
                    mapped.append({"id": _ids[int(idx)], "index": int(idx), "distance": float(dist),
                                   "metadata": _metadata[int(idx)] if req.return_metadata else None})
            except Exception:
                mapped.append({"id": None, "index": int(idx), "distance": float(dist), "metadata": None})
        return {"results": mapped}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/save")
async def save_endpoint(path: str = Body(DATA_DIR)):
    try:
        save_to_disk(path)
        return {"status": "saved", "path": path}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/load")
async def load_endpoint(path: str = Body(DATA_DIR)):
    try:
        load_from_disk(path)
        return {"status": "loaded", "n": len(_ids) if _ids else 0}
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/status")
async def status():
    return {
        "has_index": _scann_searcher is not None,
        "n": int(_vectors.shape[0]) if _vectors is not None else 0,
        "dim": int(_vectors.shape[1]) if _vectors is not None else 0
    }

# -----------------------
# Startup: try to auto-load existing data
# -----------------------
@app.on_event("startup")
def startup_event():
    try:
        if data_files_exist():
            load_from_disk()
            print("Loaded existing index from disk.")
        else:
            print("No saved index found on startup.")
    except Exception as e:
        print("Warning: failed to auto-load index:", e)

# End of file
