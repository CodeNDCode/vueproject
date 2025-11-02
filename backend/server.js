// backend/server.js
const express = require("express");
const multer = require("multer");
const axios = require("axios");
const cors = require("cors");
const upload = multer();
const app = express();

app.use(cors());
app.use(express.json({ limit: "20mb" })); // allow large JSON payloads if needed

const EMBED_URL = process.env.EMBED_URL || "http://localhost:8001";
const INDEX_URL = process.env.INDEX_URL || "http://localhost:8002";

/**
 * POST /api/search
 * Accepts multipart/form-data:
 *  - text field "text"
 *  - file field "file" (audio blob)
 *  - optional "model" field
 */
app.post("/api/search", upload.single("file"), async (req, res) => {
  try {
    const model = req.body.model || "clap";
    let embedding;

    if (req.body.text) {
      // forward text to embed service
      const r = await axios.post(`${EMBED_URL}/embed/text`, { text: req.body.text, model });
      embedding = r.data.embedding;
    } else if (req.file) {
      // send audio bytes as base64 to embed service
      const base64 = req.file.buffer.toString("base64");
      const r = await axios.post(`${EMBED_URL}/embed/audio`, { audio_base64: base64, model });
      embedding = r.data.embedding;
    } else {
      return res.status(400).json({ error: "Please provide 'text' or upload 'file'." });
    }

    // forward embedding to index service
    const idxResp = await axios.post(`${INDEX_URL}/search`, { embedding, top_k: 10 });
    return res.json(idxResp.data);
  } catch (err) {
    console.error("Backend error:", err && (err.response?.data || err.message) ? (err.response?.data || err.message) : err);
    const detail = err.response?.data || err.message || String(err);
    return res.status(500).json({ error: "backend_error", detail });
  }
});

// health / index-status proxy
app.get("/api/index-status", async (req, res) => {
  try {
    const r = await axios.get(`${INDEX_URL}/index-status`);
    res.json(r.data);
  } catch (e) {
    res.status(500).json({ ok: false, detail: e.message });
  }
});

const port = process.env.PORT || 3000;
app.listen(port, () => console.log(`Node proxy listening on ${port}`));
