import os
import wave
import io
import numpy as np
from groq import Groq

# Sabit Prompt (Kısa): Groq sınırı (896) nedeniyle ultra sıkıştırıldı.
CONTEXT_PROMPT = "TR/EN kod diktesi. Terimleri orijinal İngilizce bırak (örn: TypeScript, React, component). Fonetik yazma."

def load_model() -> Groq:
    """Groq client'ını başlatır. API Key otomatik olarak .env dosyasından alınır."""
    return Groq()

def ndarray_to_wav_bytes(audio_data: np.ndarray, sample_rate: int = 16000) -> io.BytesIO:
    """Numpy array formatındaki sesi bellekte anlık WAV dosyasına dönüştürür."""
    # Ses sinyalini float32'den int16'ya dönüştür
    audio_int16 = (audio_data * 32767).astype(np.int16)
    
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as wf:
        wf.setnchannels(1) # Mono ses
        wf.setsampwidth(2) # 16-bit
        wf.setframerate(sample_rate)
        wf.writeframes(audio_int16.tobytes())
    
    buf.seek(0)
    return buf

# Kısa süreli hafıza (Son 5 cümleyi tutar)
transcription_history = []

def transcribe(client: Groq, audio_data: np.ndarray, language: str = "tr") -> str:
    """WAV dosyasını Groq API'ye ileterek metni geri döndürür."""
    global transcription_history
    wav_buf = ndarray_to_wav_bytes(audio_data)
    dynamic_prompt = CONTEXT_PROMPT
    
    # 1. Sözlük Kurallarını Ekle (Maks 400 karakter, kelime listesi formatında)
    try:
        if os.path.exists("vocabulary.txt"):
            with open("vocabulary.txt", "r", encoding="utf-8") as f:
                lines = f.readlines()
                targets = []
                for line in lines:
                    line = line.strip()
                    if "->" in line:
                        # Oklu kural varsa sadece sağ tarafını al (hedef kelime)
                        target = line.split("->")[-1].strip(" .,;-")
                        if target:
                            targets.append(target)
                    elif line and not line.startswith("#"):
                        # Ok yoksa düz kelime olarak eklenmiştir
                        targets.append(line.replace("-", "").strip(" .,;"))
                
                if targets:
                    glossary = ", ".join(targets)
                    if len(glossary) > 400:
                        glossary = "..." + glossary[-397:]
                    dynamic_prompt += " Sözlük: " + glossary
    except Exception as e:
        pass

    # 2. Önceki Cümleleri Ekle (Kalan boşluğu dolduracak şekilde, maks limite kadar)
    if transcription_history:
        history_text = " ".join(transcription_history)
        remaining_space = 890 - len(dynamic_prompt) - len(" Önceki: ")
        
        if remaining_space > 10:
            if len(history_text) > remaining_space:
                history_text = "..." + history_text[-(remaining_space-3):]
            dynamic_prompt += " Önceki: " + history_text
    
    try:
        transcription = client.audio.transcriptions.create(
            file=("audio.wav", wav_buf.read()),
            model="whisper-large-v3",
            language=language,
            prompt=dynamic_prompt,
            temperature=0.0 # Halüsinasyonu azaltmak için 0.0'a sabitliyoruz
        )
        
        text = transcription.text.strip()
        
        # Whisper Halüsinasyon Filtresi (Sessizlikte uydurulan YouTube cümleleri)
        hallucinations = [
            "İzlediğiniz için teşekkür ederim.",
            "İzlediğiniz için teşekkürler.",
            "İzlediğiniz için teşekkür ederim",
            "İzlediğiniz için teşekkürler",
            "Abone olmayı unutmayın.",
            "İzlediğiniz için teşekkürler!",
            "Altyazı M.K.",
            "Altyazı M.K"
        ]
        
        for h in hallucinations:
            if text.endswith(h):
                text = text[:-len(h)].strip()
            if text == h:
                return ""
                
        # Başarılı ve boş olmayan çeviriyi hafızaya ekle
        if text:
            transcription_history.append(text)
            # Hafızayı son 5 cümleyle sınırla
            if len(transcription_history) > 5:
                transcription_history.pop(0)
                
        return text
    except Exception as e:
        print(f"\n[Groq Hata] {e}")
        return ""