import queue
import numpy as np
import sounddevice as sd

SAMPLE_RATE = 16000
CHANNELS = 1
BLOCK_DURATION_MS = 30  # webrtcvad ile uyumlu olsun diye 30ms bloklar

class AudioStream:
    def __init__(self):
        self.q = queue.Queue()
        self.stream = None

    def _callback(self, indata, frames, time_info, status):
        self.q.put(indata.copy().flatten())

    def start(self):
        block_size = int(SAMPLE_RATE * BLOCK_DURATION_MS / 1000)
        self.stream = sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=CHANNELS,
            dtype="float32",
            blocksize=block_size,
            callback=self._callback,
        )
        self.stream.start()

    def stop(self):
        if self.stream:
            self.stream.stop()
            self.stream.close()
            self.stream = None
        with self.q.mutex:
            self.q.queue.clear()

    def get_block(self, timeout=0.5):
        try:
            return self.q.get(timeout=timeout)
        except queue.Empty:
            return None