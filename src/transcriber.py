import os
import wave
import io
import numpy as np
from groq import Groq

# Genel bağlam ipucu - modele Türkçe-İngilizce karışık konuşulduğunu ve 
# İngilizce kelimelerin orijinal yazılışlarıyla korunması gerektiğini söyler.
CONTEXT_PROMPT = (
    "Bu konuşmada Türkçe ve İngilizce kelimeler yoğun olarak karışık kullanılmaktadır. "
    "Lütfen İngilizce kelimeleri (örneğin: memory, database, server, request) Türkçe okunduğu "
    "gibi DEĞİL, orijinal İngilizce yazılışlarıyla (grameriyle) metne dök. Yazılım terimlerine çok dikkat et."
)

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
    
    # Dinamik Prompt Oluşturma
    dynamic_prompt = CONTEXT_PROMPT
    
    # Özel sözlük kurallarını oku
    try:
        if os.path.exists("vocabulary.txt"):
            with open("vocabulary.txt", "r", encoding="utf-8") as f:
                rules = f.read().strip()
                if rules:
                    dynamic_prompt += "\n\nKullanıcının Özel Kuralları:\n" + rules
    except Exception as e:
        pass

    if transcription_history:
        dynamic_prompt += "\n\nÖnceki Cümleler: " + " ".join(transcription_history)
    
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