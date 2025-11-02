from fastapi import FastAPI
from pydantic import BaseModel
import numpy as np
import base64
import soundfile as sf
import tempfile
import tensorflow as tf
import tensorflow_hub as hub

app = FastAPI(title="Embed Service")

# -----------------------------
# Model Load
# -----------------------------
YAMNET_HANDLE = "https://tfhub.dev/google/yamnet/1"
yamnet = hub.load(YAMNET_HANDLE)
TARGET_SR = 16000

# -----------------------------
# Input Models
# -----------------------------
class TextReq(BaseModel):
    text: str
    model: str = "clap"

class AudioReq(BaseModel):
    audio_base64: str
    model: str = "yamnet"

# -----------------------------
# Utility
# -----------------------------
def load_audio_mono(data: bytes, target_sr: int = TARGET_SR):
    """Read audio bytes → mono waveform → resample to 16 kHz."""
    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
        tmp.write(data)
        tmp_path = tmp.name

    wav, sr = sf.read(tmp_path, dtype='float32')
    if wav.ndim > 1:
        wav = np.mean(wav, axis=1)
    if sr != target_sr:
        desired_len = int(round(len(wav) * float(target_sr) / sr))
        wav = tf.signal.resample(wav, desired_len).numpy()
    return wav.astype(np.float32)

def embedding_for_waveform(waveform: np.ndarray):
    """Compute YAMNet embedding (mean pooled)."""
    scores, embeddings, spec = yamnet(waveform)
    emb = np.mean(embeddings.numpy(), axis=0)
    emb = emb / np.linalg.norm(emb)
    return emb.astype(np.float32).tolist()

# -----------------------------
# Endpoints
# -----------------------------
@app.get("/")
def root():
    return {"msg": "Embed Service is running (YAMNet enabled)"}

@app.post("/embed/text")
def embed_text(req: TextReq):
    # Still using fake embeddings for text for now
    np.random.seed(abs(hash(req.text)) % (2**32))
    emb = np.random.rand(512).tolist()
    return {"embedding": emb}

@app.post("/embed/audio")
def embed_audio(req: AudioReq):
    """Generate real YAMNet embeddings for base64 audio input."""
    try:
        audio_bytes = base64.b64decode(req.audio_base64)
    except Exception:
        return {"error": "Invalid audio data"}

    try:
        waveform = load_audio_mono(audio_bytes)
        emb = embedding_for_waveform(waveform)
        return {"embedding": emb}
    except Exception as e:
        return {"error": f"Failed to embed audio: {str(e)}"}
