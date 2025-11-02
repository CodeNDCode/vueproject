<template>
  <div class="app">
  <!-- 🌀 Loading overlay goes right here -->
  <div :class="['loading-overlay', { active: loading }]" aria-hidden="true">
    <div class="spinner" role="status" aria-live="polite">
      <small>Searching</small>
    </div>
  </div>

  <header class="header">
    <h1>Audio ScaNN Search</h1>
    <small class="help">Record, upload, or type to find matching audio</small>
  </header>


    <!-- Search controls -->
    <section class="search-controls frosted">
      <input
        v-model="textQuery"
        @keyup.enter="submitTextQuery"
        placeholder="Type a query (e.g., 'birdsong', 'chorus at 0:45')"
        aria-label="Text search"
        class="text-input"
      />

      <div class="controls-row">
        <button @click="toggleRecording" :class="{ recording: isRecording }" aria-pressed="false">
          <span v-if="!isRecording">🎤 Record</span>
          <span v-else>⏺️ Recording...</span>
        </button>

        <input type="file" accept="audio/*" @change="onFileChange" id="afile" hidden ref="fileInput" />
        <button @click="$refs.fileInput.click()">📁 Upload</button>

        <select v-model="selectedModel" class="model-select" aria-label="Choose model">
          <option value="clap">CLAP (text↔audio)</option>
          <option value="wav2vec">Wav2Vec (audio only)</option>
        </select>

        <button class="search-btn" @click="submitTextQuery">🔎 Search</button>
      </div>
    </section>

    <!-- Filters -->
    <section class="filters frosted">
      <label>
        <input type="checkbox" v-model="onlyHighConfidence" />
        Only > 0.7 confidence
      </label>
    </section>

    <!-- Results -->
    <section class="results">
      <div v-if="loading" class="status">Searching…</div>
      <div v-else class="meta">
        Found {{ results.length }} results — latency: {{ lastLatency }} ms
      </div>

      <!-- 🌀 Animated list -->
      <transition-group name="list" tag="ul" class="result-list">
        <li
          v-for="(r, idx) in filteredResults"
          :key="r.id"
          class="result-card"
        >
          <div class="audio-left">
            <button @click="togglePlay(idx)">
              <span v-if="playingIndex !== idx">▶️</span>
              <span v-else>⏸️</span>
            </button>
            <div class="duration">{{ formatDuration(r.duration) }}</div>
          </div>

          <div class="audio-main">
            <div class="title-row">
              <strong class="title">{{ r.title || 'Untitled clip' }}</strong>
              <span class="score">Score: {{ r.score.toFixed(3) }}</span>
            </div>

            <div class="meta-row">
              <small>{{ r.source }} • {{ r.start ? `${r.start}s - ${r.end}s` : '' }}</small>
            </div>

            <div class="actions">
              <button @click="toggleTranscript(idx)">
                {{ r.showTranscript ? 'Hide' : 'Show' }} transcript
              </button>
              <a :href="r.url" target="_blank" rel="noopener">Open</a>
            </div>

            <div v-if="r.showTranscript" class="transcript">
              <pre>{{ r.transcript || 'No transcript available.' }}</pre>
            </div>
          </div>

          <!-- Hidden audio element for playback -->
          <audio
            :ref="`audio_${idx}`"
            :src="r.preview_url"
            preload="none"
          ></audio>
        </li>
      </transition-group>

      <div v-if="!loading && results.length === 0" class="no-results">
        No results — try a different query.
      </div>
    </section>
        

    <footer class="footer">
      <small>Tip: use a short recording (3–10s) for best match.</small>
    </footer>
  </div>
</template>

<script>
import "../style.css";

export default {
  name: "AudioSearch",
  data() {
    return {
      textQuery: "",
      selectedModel: "clap",
      isRecording: false,
      recorder: null,
      recordedBlob: null,
      loading: false,
      results: [],
      lastLatency: 0,
      playingIndex: null,
      onlyHighConfidence: false,
    };
  },
  computed: {
    filteredResults() {
      return this.onlyHighConfidence
        ? this.results.filter((r) => (r.score || 0) >= 0.7)
        : this.results;
    },
  },
  methods: {
    async submitTextQuery() {
      if (!this.textQuery.trim()) return;
      await this.search({ type: "text", text: this.textQuery });
    },
    async onFileChange(e) {
      const f = e.target.files[0];
      if (!f) return;
      this.recordedBlob = f;
      await this.search({ type: "file", file: f });
    },
    async toggleRecording() {
      if (!this.isRecording) {
        try {
          const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
          this.recorder = new MediaRecorder(stream);
          const chunks = [];
          this.recorder.ondataavailable = (ev) => chunks.push(ev.data);
          this.recorder.onstop = async () => {
            const blob = new Blob(chunks, { type: "audio/webm" });
            this.recordedBlob = blob;
            await this.search({ type: "file", file: blob });
          };
          this.recorder.start();
          this.isRecording = true;
        } catch (err) {
          alert("Microphone access denied or unavailable.");
        }
      } else {
        this.recorder.stop();
        this.isRecording = false;
      }
    },
    async search(payload) {
      this.loading = true;
      const t0 = performance.now();
      try {
        const form = new FormData();
        form.append("model", this.selectedModel);
        if (payload.type === "text") form.append("text", payload.text);
        else if (payload.type === "file") form.append("file", payload.file, "query_audio.webm");

        const res = await fetch("/api/search", { method: "POST", body: form });
        const json = await res.json();
        this.results = json.results || [];
      } catch (err) {
        console.error("Search error", err);
        alert("Search failed. Check console.");
      } finally {
        this.loading = false;
        this.lastLatency = Math.round(performance.now() - t0);
      }
    },
    togglePlay(idx) {
      const audioEl = this.$refs[`audio_${idx}`];
      if (!audioEl || !audioEl[0]) return;
      const el = audioEl[0];
      if (this.playingIndex === idx) {
        el.pause();
        this.playingIndex = null;
      } else {
        if (this.playingIndex !== null) {
          const prev = this.$refs[`audio_${this.playingIndex}`];
          if (prev && prev[0]) prev[0].pause();
        }
        el.play();
        this.playingIndex = idx;
        el.onended = () => (this.playingIndex = null);
      }
    },
    toggleTranscript(idx) {
      this.$set(this.results[idx], "showTranscript", !this.results[idx].showTranscript);
    },
    formatDuration(sec) {
      if (!sec && sec !== 0) return "";
      const s = Math.round(sec);
      const m = Math.floor(s / 60);
      const r = s % 60;
      return m > 0 ? `${m}:${r.toString().padStart(2, "0")}` : `${r}s`;
    },
  },
};
</script>
