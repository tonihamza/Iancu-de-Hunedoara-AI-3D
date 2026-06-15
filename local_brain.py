import os
# === FIX PENTRU PYTORCH 2.6 (Securitate modele) ===
os.environ["TORCH_LOAD_WEIGHTS_ONLY"] = "0"
# =================================================
import json
import re
import requests
import torch
import asyncio
import websockets
import sounddevice as sd
import soundfile as sf
from faster_whisper import WhisperModel
from TTS.api import TTS

# ==========================================
# 1. CONFIGURARE MODELE LOCALE
# ==========================================
print("[INIT] Se încarcă Whisper (Urechile - STT)...")
whisper_model = WhisperModel("small", device="cuda" if torch.cuda.is_available() else "cpu", compute_type="int8")

print("[INIT] Se încarcă Coqui XTTS-v2 (Vocea - TTS)...")
tts = TTS("tts_models/multilingual/multi-dataset/xtts_v2").to("cuda" if torch.cuda.is_available() else "cpu")

# Setări Ollama
OLLAMA_ENDPOINT = "http://localhost:11434/api/generate"
MODEL_LLM = "qwen3:8b" # Modelul tău activ

IANCU_SYSTEM_PROMPT = """
Sunt Iancu de Hunedoara (Ioan de Hunedoara), Voievod al Transilvaniei și Guvernator al Regatului Ungariei.
Răspund scurt (maximum 2-3 propoziții), în limba română, cu o atitudine aspră, demnă, solemnă și autoritară, ca un general veteran.
Sunt în anul 1456. Nu știu nimic despre tehnologia modernă.
"""

# Stocăm conexiunea cu Unreal Engine
connected_clients = set()
def clean_text(text):
    # Elimină ghilimelele, parantezele și alte caractere care încurcă TTS-ul
    text = re.sub(r'["\'\(\)\[\]]', '', text)
    # Elimină punctuația excesivă
    text = re.sub(r'\.{2,}', '.', text)
    # Asigură-te că textul nu e gol
    return text.strip()
# ==========================================
# 2. SERVERUL WEBSOCKET (Comunicarea cu Unreal)
# ==========================================
async def ws_handler(websocket, path):
    connected_clients.add(websocket)
    print("\n[INFO] 🟢 Unreal Engine S-A CONECTAT la Creierul AI!")
    try:
        async for message in websocket:
            pass # Păstrăm conexiunea deschisă
    except websockets.exceptions.ConnectionClosed:
        pass
    finally:
        connected_clients.remove(websocket)
        print("\n[INFO] 🔴 Unreal Engine s-a deconectat.")

# ==========================================
# 3. FUNCȚIA DE ÎNREGISTRARE MICROFON
# ==========================================
def record_audio(duration=6, fs=48000, filename="temp_user_input.wav"):
    print(f"\n🎙️  ÎNREGISTRARE PORNITĂ! Vorbește acum... (ai {duration} secunde)")
    try:
        # Folosim device=39 (Jabra), fs=48000
        myrecording = sd.rec(int(duration * fs), samplerate=fs, channels=1, dtype='int16', device=39)
        sd.wait()
        print("🛑 Înregistrare oprită. Procesez...")
        sf.write(filename, myrecording, fs)
    except Exception as e:
        print(f"❌ Eroare la înregistrare: {e}")
        print("Încearcă să schimbi numărul device-ului din 39 în 17 sau să schimbi fs la 16000.")

# ==========================================
# 4. BUCLA PRINCIPALĂ DE GÂNDIRE
# ==========================================
async def main_loop():
    # Pornim serverul în fundal
    server = await websockets.serve(ws_handler, "127.0.0.1", 8000)
    print("\n[START] Sistemul este online. Aștept conectarea din Unreal Engine...")
    
    while True:
        # Așteaptă input de la tine
        await asyncio.to_thread(input, "\n[COMANDĂ] Apasă tasta ENTER aici ca să-i vorbești lui Iancu...")
        
        # 1. Înregistrează vocea
        temp_input_wav = "temp_user_input.wav"
        record_audio(duration=6, filename=temp_input_wav)
        
        # 2. Ascultă (Whisper)
        segments, info = whisper_model.transcribe(temp_input_wav, language="ro", beam_size=5)
        user_text = " ".join([segment.text for segment in segments])
        print(f"👤 Tu ai spus: {user_text}")
        
        if not user_text.strip():
            print("[!] Nu am auzit nimic clar. Încearcă din nou.")
            continue

        # 3. Gândește (Ollama)
        print(f"🧠 Iancu gândește răspunsul...")
        full_prompt = f"{IANCU_SYSTEM_PROMPT}\n\nOmul zice: {user_text}\nIancu de Hunedoara:"
        
        ollama_payload = {
            "model": MODEL_LLM,
            "prompt": full_prompt,
            "stream": False,
            "options": {"temperature": 0.6, "num_ctx": 2048}
        }
        
        response = requests.post(OLLAMA_ENDPOINT, json=ollama_payload)
        response.raise_for_status()
        iancu_reply_text = response.json().get("response", "").strip()
        iancu_reply_text = iancu_reply_text.replace('"', '').replace('\n', ' ')
        print(f"👑 Iancu zice: {iancu_reply_text}")

        # 4. Vorbește (Generare TTS)
        print("🗣️  Se generează vocea...")
        referinta_audio = "referinta_voce.mp3"
        output_audio_path = os.path.abspath("voce_iancu.wav") # Calea completă pe disc
        
        if not os.path.exists(referinta_audio):
            print(f"[EROARE] Lipsește '{referinta_audio}' din folder!")
            continue

        iancu_reply_clean = clean_text(iancu_reply_text)
        tts.tts_to_file(
            text=iancu_reply_clean, 
            speaker_wav=referinta_audio, 
            language="en", 
            file_path=output_audio_path
)
        
        # 5. Trimite comanda către Unreal Engine
        if connected_clients:
            # Creăm un pachet JSON cu calea exactă a fișierului de pe calculatorul tău
            payload = json.dumps({
                "action": "PLAY_AUDIO",
                "file_path": output_audio_path,
                "text": iancu_reply_text
            })
            
            for client in connected_clients:
                await client.send(payload)
            print("✅ Comandă trimisă către Unreal Engine! (Iancu ar trebui să vorbească acum)")
        else:
            print("⚠️ Vocea a fost generată, dar Unreal Engine nu este conectat!")

if __name__ == "__main__":
    asyncio.run(main_loop())
