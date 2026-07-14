import threading
import time
import numpy as np
from dotenv import load_dotenv

load_dotenv() # .env dosyasını yükle

from src.audio_capture import AudioStream, SAMPLE_RATE, BLOCK_DURATION_MS
from src.vad import load_vad_model, is_speech_frame
from src.transcriber import load_model, transcribe
from src.typer import type_text
from src.tray import build_tray, create_icon
import keyboard

HOTKEY = "f12"
SILENCE_TIMEOUT_MS = 400  # bu kadar sessizlik sonra segmenti kapat (hızlı tepki için 400'e düşürüldü)

listening = False
running = True
transcriber_client = None
vad_model = None
audio_stream = None
icon_ref = None


def dictation_worker():
    global listening
    buffer = []
    silence_ms = 0
    has_speech = False
    prev_listening = False

    while running:
        if not listening:
            if prev_listening:
                # dinleme az önce kapatıldı, eğer elde yarım kalmış konuşma varsa çevir
                if has_speech and len(buffer) > 0:
                    print("[DEBUG] Dinleme kapatıldı, birikmiş ses çevriliyor...")
                    audio_data = np.concatenate(buffer)
                    text = transcribe(transcriber_client, audio_data)
                    print(f"[transkript] {text}")
                    type_text(text)
                
                # state'i temizle
                buffer = []
                silence_ms = 0
                has_speech = False
            prev_listening = False
            time.sleep(0.05)
            continue

        prev_listening = True
        block = audio_stream.get_block(timeout=0.5)
        if block is None:
            continue

        speech = is_speech_frame(vad_model, block)

        if not has_speech and not speech:
            # henüz konuşma başlamadı, sessizliği biriktirme
            continue

        buffer.append(block)

        if speech:
            if not has_speech:
                print("[DEBUG] Ses aktivitesi tespit edildi, konuşma kaydediliyor...")
            has_speech = True
            silence_ms = 0
        else:
            silence_ms += BLOCK_DURATION_MS

        if has_speech and silence_ms >= SILENCE_TIMEOUT_MS:
            audio_data = np.concatenate(buffer)
            buffer = []
            has_speech = False
            silence_ms = 0

            text = transcribe(transcriber_client, audio_data)
            print(f"[transkript] {text}")
            type_text(text)


def toggle_listening():
    global listening
    listening = not listening
    if listening:
        audio_stream.start()
        icon_ref.icon = create_icon("green")
        print("Dinleme BAŞLADI")
    else:
        audio_stream.stop()
        icon_ref.icon = create_icon("gray")
        print("Dinleme DURDU")


def on_stop(icon):
    global running
    running = False
    keyboard.unhook_all()
    if audio_stream:
        audio_stream.stop()
    icon.stop()


def main():
    global transcriber_client, vad_model, audio_stream, icon_ref

    print("Model yükleniyor...")
    transcriber_client = load_model()
    vad_model = load_vad_model()
    audio_stream = AudioStream()
    print("Hazır.")

    worker_thread = threading.Thread(target=dictation_worker, daemon=True)
    worker_thread.start()

    keyboard.add_hotkey(HOTKEY, toggle_listening)

    icon_ref = build_tray(on_stop)
    icon_ref.run()  # bloklayan çağrı, tray ikonu burada yaşıyor


if __name__ == "__main__":
    main()