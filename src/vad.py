import numpy as np
import webrtcvad

SAMPLE_RATE = 16000

def load_vad_model(aggressiveness: int = 2):
    return webrtcvad.Vad(aggressiveness)

def is_speech_frame(vad_model, frame: np.ndarray) -> bool:
    clipped = np.clip(frame, -1.0, 1.0)
    pcm16 = (clipped * 32767).astype(np.int16).tobytes()
    return vad_model.is_speech(pcm16, SAMPLE_RATE)