import threading
import time
import numpy as np
import sounddevice as sd
import pyperclip
import re
import os
from dotenv import load_dotenv, set_key

load_dotenv() # .env dosyasını yükle

# Eğer vocabulary.txt yoksa (örn: proje yeni klonlandıysa) örneklerle oluştur
if not os.path.exists("vocabulary.txt"):
    with open("vocabulary.txt", "w", encoding="utf-8") as f:
        f.write("# Clerk Dictate - Özel Kural Sözlüğü\n")
        f.write("# Sesli komutlarla (Kural sözlük) veya buraya elle kural ekleyebilirsiniz.\n")
        f.write("# Format: Yanlış Kelime -> Doğru Kelime\n")
        f.write("# Örnek:\n")
        f.write("# - Memori -> Memory\n")
        f.write("# - Bitab -> github\n\n")

from src.audio_capture import AudioStream, SAMPLE_RATE, BLOCK_DURATION_MS
from src.vad import load_vad_model, is_speech_frame
from src.transcriber import load_model, transcribe
from src.typer import type_text
from src.tray import build_tray, create_icon
import keyboard

# Kısayol tuşunu .env dosyasından okuyoruz, yoksa varsayılan olarak 'alt+q' kullanıyoruz
HOTKEY = os.getenv("DICTATION_HOTKEY", "alt+q")
SILENCE_TIMEOUT_MS = 400  # bu kadar sessizlik sonra segmenti kapat (hızlı tepki için 400'e düşürüldü)

listening = False
running = True
recording_hotkey = False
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
                    if text:
                        process_transcription(text)
                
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
            if text:
                process_transcription(text)


def play_ui_sound(is_start=True, count=1):
    """Platform bağımsız, yumuşak bir bildirim sesi üretir (Numpy & Sounddevice)."""
    sample_rate = 44100
    duration = 0.15  # 150ms
    t = np.linspace(0, duration, int(sample_rate * duration), False)
    
    # Başlangıçta ince (880Hz), bitişte tok (440Hz) ve yumuşak bir frekans
    freq = 880 if is_start else 440
    note = np.sin(freq * t * 2 * np.pi)
    
    # Seste patlama/çatlama (click) olmaması için yumuşak giriş/çıkış (Envelope)
    fade = int(sample_rate * 0.03)  # 30ms fade
    if fade > 0:
        envelope = np.ones_like(note)
        envelope[:fade] = np.linspace(0, 1, fade)
        envelope[-fade:] = np.linspace(1, 0, fade)
        note *= envelope
        
    # Birden fazla çalınması isteniyorsa araya 150ms sessizlik koyarak birleştir
    if count > 1:
        silence = np.zeros(int(sample_rate * 0.15))
        parts = []
        for i in range(count):
            parts.append(note)
            if i < count - 1:
                parts.append(silence)
        note = np.concatenate(parts)
        
    volume = 0.5  # Ses seviyesi iyice belirgin olması için %50'ye (0.5) çıkarıldı
    sd.play(note * volume, samplerate=sample_rate)
    # sd.wait() kullanmıyoruz ki asenkron (arkada) çalsın, programı bekletmesin.

command_mode = False
clipboard_mode = False
clipboard_text_buffer = []

def play_command_sound(is_enter=True):
    # Çift bip sesi (komut modu onayı)
    play_ui_sound(is_start=is_enter, count=2)

def process_transcription(text):
    global command_mode, clipboard_mode, clipboard_text_buffer
    
    cleaned_text = text.lower().replace(",", "").replace(".", "").replace(":", "").strip()
    
    if not command_mode and not clipboard_mode:
        if cleaned_text.startswith("kural sözlük") or cleaned_text.startswith("command dictionary"):
            command_mode = True
            play_command_sound(True)
            print("[Sistem] Kural Moduna Girildi.")
            
            # Eğitilen cümleyi bul (Türkçe veya İngilizce başlangıç ile)
            start_len = len("kural sözlük") if cleaned_text.startswith("kural sözlük") else len("command dictionary")
            
            # Eğer cümlede komut haricinde (devamında) bir şey varsa onu kaydet
            if len(cleaned_text) > start_len:
                # "yerine" veya "replaced by" kelimesini "->" işaretine çevir (kısa ve net olması için)
                formatted_rule = re.sub(r'(?i)\s*,?\s*(yerine|replaced by)\s+', ' -> ', text)
                with open("vocabulary.txt", "a", encoding="utf-8") as f:
                    f.write(f"- {formatted_rule}\n")
                print(f"[Sözlük] Kural eklendi: {formatted_rule}")
            return
            
        if cleaned_text.startswith("kural kopyala") or cleaned_text.startswith("command copy"):
            clipboard_mode = True
            clipboard_text_buffer = []
            play_command_sound(True)
            print("[Sistem] Kopyalama Moduna Girildi.")
            
            start_cmd = "kural kopyala" if cleaned_text.startswith("kural kopyala") else "command copy"
            if len(cleaned_text) > len(start_cmd):
                # "Kural kopyala, deneme 1 2 3" dendiğinde "deneme 1 2 3" kısmını kurtaralım
                lower_text = text.lower()
                idx = lower_text.find(start_cmd)
                if idx != -1:
                    remainder = text[idx + len(start_cmd):].strip(" ,.:;")
                    if remainder:
                        clipboard_text_buffer.append(remainder)
                        print(f"[Kopyalama] Buffera eklendi (Giriş ile): {remainder}")
            return
            
        # Normal yazdırma
        type_text(text)
        return

    if command_mode:
        # Kural modundan çıkış kelimeleri
        exit_commands = ["kural sonu", "kural bitti", "sözlük sonu", "sözlükten çık", "kural kapat", "komut sonu", "command end", "end command"]
        if any(cmd in cleaned_text for cmd in exit_commands):
            command_mode = False
            play_command_sound(False)
            print("[Sistem] Kural Modundan Çıkıldı.")
            return
            
        # Kuralı kaydet
        formatted_rule = re.sub(r'(?i)\s*,?\s*(yerine|replaced by)\s+', ' -> ', text)
        with open("vocabulary.txt", "a", encoding="utf-8") as f:
            f.write(f"- {formatted_rule}\n")
        print(f"[Sözlük] Kural eklendi: {formatted_rule}")
        return

    if clipboard_mode:
        # Pano modundan çıkış kelimeleri
        exit_commands = ["kural sonu", "kural bitti", "kopyalama sonu", "panodan çık", "kopyala bitti", "command end", "end command"]
        
        exit_cmd_found = None
        for cmd in exit_commands:
            if cmd in cleaned_text:
                exit_cmd_found = cmd
                break
                
        if exit_cmd_found:
            # Çıkış kelimesinden hemen önceki kısmı da kurtaralım (Örn: "son kelime kural bitti")
            lower_text = text.lower()
            idx = lower_text.find(exit_cmd_found)
            if idx > 0:
                remainder = text[:idx].strip(" ,.:;")
                if remainder:
                    clipboard_text_buffer.append(remainder)
                    print(f"[Kopyalama] Buffera eklendi (Çıkış öncesi): {remainder}")
                    
            clipboard_mode = False
            if clipboard_text_buffer:
                final_text = " ".join(clipboard_text_buffer)
                try:
                    pyperclip.copy(final_text)
                    print(f"[Sistem] Panoya Kopyalandı: {final_text}")
                except Exception as e:
                    print(f"[HATA] Pano kopyalama hatası: {e}")
            else:
                print("[Sistem] Pano boş olduğu için kopyalama yapılmadı.")
                
            play_command_sound(False)
            print("[Sistem] Kopyalama Modundan Çıkıldı.")
            return
            
        # Metni buffera kaydet
        clipboard_text_buffer.append(text)
        print(f"[Kopyalama] Buffera eklendi: {text}")
        return

def toggle_listening():
    global listening
    listening = not listening
    if listening:
        audio_stream.start()
        icon_ref.icon = create_icon("green")
        print("Dinleme BAŞLADI")
        play_ui_sound(is_start=True)
    else:
        audio_stream.stop()
        icon_ref.icon = create_icon("gray")
        print("Dinleme DURDU")
        play_ui_sound(is_start=False)


def on_stop(icon):
    global running
    running = False
    keyboard.unhook_all()
    if audio_stream:
        audio_stream.stop()
    icon.stop()

def get_hotkey_text():
    global recording_hotkey, HOTKEY
    if recording_hotkey:
        return "Dinleniyor... (Yeni tusa basin)"
    return f"Kısayolu Değiştir ({HOTKEY})"

def on_change_hotkey(icon, item):
    global recording_hotkey
    if recording_hotkey:
        return
    
    def record_thread():
        global recording_hotkey, HOTKEY
        recording_hotkey = True
        if hasattr(icon, 'update_menu'):
            icon.update_menu()
            
        play_ui_sound(is_start=True, count=3) # Yeni tuş dinlemeye başlandığını bildir
        
        # Fare/klavye basımlarını temizlemek için çok kısa bir bekleme
        time.sleep(0.3)
        
        try:
            new_hotkey = keyboard.read_hotkey(suppress=True)
            if new_hotkey:
                try:
                    keyboard.remove_hotkey(HOTKEY)
                except Exception:
                    pass # Hatayı yoksay
                
                HOTKEY = new_hotkey
                set_key(".env", "DICTATION_HOTKEY", HOTKEY)
                
                keyboard.add_hotkey(HOTKEY, toggle_listening)
                print(f"[Sistem] Yeni kısayol kaydedildi: {HOTKEY}")
                play_ui_sound(is_start=False, count=3) # Başarıyla kaydedildiğini tok 3 biple bildir

        except Exception as e:
            print(f"[Hata] Kısayol değiştirme hatası: {e}")
        finally:
            recording_hotkey = False
            if hasattr(icon, 'update_menu'):
                icon.update_menu()
            
    threading.Thread(target=record_thread, daemon=True).start()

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

    icon_ref = build_tray(on_stop, get_hotkey_text, on_change_hotkey)
    icon_ref.run()  # bloklayan çağrı, tray ikonu burada yaşıyor


if __name__ == "__main__":
    main()