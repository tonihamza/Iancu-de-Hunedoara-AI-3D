import os
import requests
import torch
import sounddevice as sd
import soundfile as sf
import re
import numpy as np
import time
import threading
from faster_whisper import WhisperModel
from pythonosc import udp_client
from openai import OpenAI

# === CONFIGURARE CHEI API (API KEYS) ===
OPENAI_API_KEY = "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"
ELEVENLABS_API_KEY = "sk_10463e75f46d9e6934dcb9b5f70c5353aeb0964a43b455c9"
VOICE_ID = "BU11nS65VSkqf9BFavHu"

# === CONFIGURARE CĂI & MODELE ===
BASE_OUTPUT_DIR = r"C:\Users\AgentAI"
LLM_MODEL = "gpt-4o-mini"

print("[INIT] Se încarcă Whisper pentru recunoaștere vocală...")
whisper_model = WhisperModel("small", device="cuda" if torch.cuda.is_available() else "cpu", compute_type="int8")

# Inițializare clienți
openai_client = OpenAI(api_key=OPENAI_API_KEY)
osc_client = udp_client.SimpleUDPClient("127.0.0.1", 9000)

def clean_text(text):
    text = re.sub(r'["\'\(\)\[\]*]', '', text)
    text = re.sub(r'\.{2,}', '.', text)
    return text.strip()

def generate_speech_elevenlabs(text, output_path):
    print("🗣️  ElevenLabs generează vocea...")
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE_ID}?output_format=pcm_24000"
    headers = {
        "Accept": "audio/pcm",
        "Content-Type": "application/json",
        "xi-api-key": ELEVENLABS_API_KEY
    }
    data = {
        "text": text,
        "model_id": "eleven_multilingual_v2",
        "voice_settings": {"stability": 0.5, "similarity_boost": 0.75, "style": 0.0, "use_speaker_boost": True}
    }
    
    try:
        response = requests.post(url, json=data, headers=headers)
        if response.status_code == 200:
            audio_data = np.frombuffer(response.content, dtype=np.int16)
            sf.write(output_path, audio_data, 24000)
            print(f"✅ Voce WAV generată cu succes la: {output_path}")
            return True
        else:
            print(f"❌ Eroare ElevenLabs: {response.status_code} - {response.text}")
            return False
    except Exception as e:
        print(f"❌ Eroare la conectarea cu ElevenLabs: {e}")
        return False

def play_audio_on_device(data, fs, device_id):
    """Funcție helper pentru a reda sunet pe un dispozitiv specificat."""
    try:
        sd.play(data, fs, device=device_id)
        sd.wait()
    except Exception as e:
        print(f"⚠️ Nu am putut reda pe dispozitivul {device_id}. Eroare: {e}")

# === BUCLA PRINCIPALĂ ===
def main_loop():
    print("\n[START] Sistem online (GPT-4o-mini + ElevenLabs). Comunicare OSC pornită spre Unreal Engine...")
    
    # ID-urile extrase corect pentru a evita eroarea de Sample Rate (-9997)
    MIC_ID = 48        # Microfon Jabra (WASAPI)
    CABLE_ID = 26      # CABLE Input (DirectSound) -> Trimite spre Unreal
    SPEAKER_ID = 34    # Boxa Jabra (DirectSound) -> Auzi tu
    
    while True:
        input("\n[ENTER] Apasă Enter ca să vorbești...")
        
        print("🎙️ Înregistrez... Vorbește acum!")
        myrecording = sd.rec(int(6 * 48000), samplerate=48000, channels=2, dtype='int16', device=MIC_ID)
        sd.wait()
        sf.write("temp_input.wav", myrecording, 48000)
        
        segments, _ = whisper_model.transcribe("temp_input.wav", language="ro")
        user_text = " ".join([s.text for s in segments])
        print(f"👤 Tu ai spus: {user_text}")
        
        if not user_text.strip():
            print("Nu am auzit nimic. Încearcă din nou.")
            continue

        print("🧠 GPT-4o-mini gândește...")
        try:
            response = openai_client.chat.completions.create(
                model=LLM_MODEL,
                messages=[
                    {"role": "system", "content": "Ești Iancu de Hunedoara, nobil și strateg militar din Transilvania secolului 15. Răspunde scurt, ferm, autoritar și captivant în limba română. Fără texte lungi sau introduceri."},
                    {"role": "user", "content": user_text}
                ],
                max_tokens=150,
                temperature=0.7
            )
            res = response.choices[0].message.content
            print(f"👑 Iancu: {res}")
        except Exception as e:
            print(f"❌ Eroare OpenAI: {e}")
            continue
        
        iancu_reply = clean_text(res)
        timestamp = int(time.time())
        output_audio_path = os.path.join(BASE_OUTPUT_DIR, f"voce_iancu_{timestamp}.wav")
        
        success = generate_speech_elevenlabs(iancu_reply, output_audio_path)
        
        if success:
            print("🔊 Redau sunetul simultan în Unreal Engine și în boxe...")
            data, fs = sf.read(output_audio_path)
            
            # Creăm două fire de execuție ca să trimitem sunetul în ambele locuri simultan
            thread_cable = threading.Thread(target=play_audio_on_device, args=(data, fs, CABLE_ID))
            thread_speaker = threading.Thread(target=play_audio_on_device, args=(data, fs, SPEAKER_ID))
            
            thread_cable.start()
            thread_speaker.start()
            
            # Așteptăm să termine ambele "difuzoare" înainte să trecem mai departe
            thread_cable.join()
            thread_speaker.join()
            
            osc_client.send_message("/play_audio", "vorbeste")
            print("🚀 Mesaj trimis spre Unreal Engine!")

if __name__ == "__main__":
    main_loop()
