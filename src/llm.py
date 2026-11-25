import re
import sys

import requests

import config

PERINTAH_TANPA_BERPIKIR = "/no_think"


class OllamaError(RuntimeError):
    pass


def _post(endpoint, payload):
    url = f"{config.OLLAMA_URL}{endpoint}"
    try:
        respons = requests.post(url, json=payload, timeout=config.TIMEOUT_DETIK)
    except requests.exceptions.ConnectionError:
        raise OllamaError(
            f"Tidak dapat terhubung ke Ollama di {config.OLLAMA_URL}. "
            "Pastikan Ollama sudah terpasang dan berjalan."
        )
    if respons.status_code == 404:
        raise OllamaError(
            f"Model tidak ditemukan. Jalankan 'ollama pull {payload.get('model')}' terlebih dahulu."
        )
    if respons.status_code != 200:
        raise OllamaError(f"Ollama mengembalikan status {respons.status_code}: {respons.text}")
    return respons.json()


def _buang_think(teks):
    if "</think>" in teks:
        teks = teks.rsplit("</think>", 1)[1]
    teks = re.sub(r"<think>.*", "", teks, flags=re.DOTALL)
    return teks.strip()


def chat(pesan_sistem, pesan_pengguna, format_json=False):
    payload = {
        "model": config.MODEL_LLM,
        "messages": [
            {"role": "system", "content": f"{pesan_sistem}\n{PERINTAH_TANPA_BERPIKIR}"},
            {"role": "user", "content": pesan_pengguna},
        ],
        "stream": False,
        "think": False,
        "options": {"temperature": config.TEMPERATURE, "num_ctx": config.NUM_CTX, "num_predict": config.NUM_PREDICT},
    }
    if format_json:
        payload["format"] = "json"
    data = _post("/api/chat", payload)
    return _buang_think(data["message"]["content"])


def embed(daftar_teks):
    if isinstance(daftar_teks, str):
        daftar_teks = [daftar_teks]
    data = _post("/api/embed", {"model": config.MODEL_EMBEDDING, "input": daftar_teks})
    return data["embeddings"]


def cek_ollama():
    try:
        respons = requests.get(f"{config.OLLAMA_URL}/api/tags", timeout=10)
    except requests.exceptions.ConnectionError:
        print(f"[GAGAL] Ollama tidak berjalan di {config.OLLAMA_URL}", file=sys.stderr)
        return False
    nama_model = {m["name"] for m in respons.json().get("models", [])}
    aman = True
    for model in (config.MODEL_LLM, config.MODEL_EMBEDDING):
        ada = model in nama_model or f"{model}:latest" in nama_model
        status = "OK" if ada else "BELUM ADA"
        print(f"[{status}] {model}", file=sys.stderr)
        if not ada and model == config.MODEL_LLM:
            aman = False
    return aman


if __name__ == "__main__":
    if not cek_ollama():
        sys.exit(1)
    print(chat("Jawab dengan singkat.", "Sebutkan satu buah berwarna kuning."))
