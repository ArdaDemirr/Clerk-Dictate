import os
import wave
import io
import numpy as np
from groq import Groq

# Genel bağlam ipucu - spesifik kelime listesi değil, modelin
# "İngilizce teknik terimler gelebilir" diye tetikte olmasını sağlıyor
CONTEXT_PROMPT = (
    "Yazılım geliştirme ile ilgili bir konuşma. Türkçe konuşma içinde "
    "İngilizce teknik terimler, kütüphane isimleri, framework isimleri ve "
    "kod ile ilgili kelimeler geçebilir."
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

def transcribe(client: Groq, audio_data: np.ndarray, language: str = "tr") -> str:
    """WAV dosyasını Groq API'ye ileterek metni geri döndürür."""
    wav_buf = ndarray_to_wav_bytes(audio_data)
    
    try:
        transcription = client.audio.transcriptions.create(
            file=("audio.wav", wav_buf.read()),
            model="whisper-large-v3",
            language=language,
            prompt=CONTEXT_PROMPT,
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
            "İzlediğiniz için teşekkürler!"
        ]
        
        for h in hallucinations:
            if text.endswith(h):
                text = text[:-len(h)].strip()
            if text == h:
                return ""
                
        return text
    except Exception as e:
        print(f"\n[Groq Hata] {e}")
        return ""