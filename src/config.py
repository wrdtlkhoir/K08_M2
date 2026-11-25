from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

OLLAMA_URL = "http://localhost:11434"
MODEL_LLM = "qwen3:4b-instruct-2507-q4_K_M"
MODEL_EMBEDDING = "bge-m3"
TEMPERATURE = 0
TIMEOUT_DETIK = 300
# Default konteks Ollama terlalu kecil untuk prompt + 5 chunk.
NUM_CTX = 8192
# Batas token keluaran agar model tidak menulis tanpa henti.
NUM_PREDICT = 1024

JUMLAH_CHUNK = 5

PATH_SUMBER = ROOT / "data" / "sumber"
PATH_CHUNKS = ROOT / "data" / "chunks.jsonl"
PATH_PERTANYAAN = ROOT / "eval" / "pertanyaan.json"
PATH_HASIL = ROOT / "eval" / "hasil_evaluasi.json"
PATH_FAITHFULNESS = ROOT / "eval" / "faithfulness.json"
PATH_INDEKS = ROOT / "indeks"
