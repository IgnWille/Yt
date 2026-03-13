import soundfile as sf
from kokoro_onnx import Kokoro

kokoro = Kokoro("kokoro-v1.0.int8.onnx", "voices-v1.0.bin")

text = "Welcome to the channel. Today, we're going to explore one of the most fascinating topics in human history. Stay with me, because this is going to change the way you see the world."

samples, sample_rate = kokoro.create(text, voice="am_michael", speed=1.0, lang="en-us")

sf.write("test_kokoro_michael.wav", samples, sample_rate)
print("Done! Saved to test_kokoro_michael.wav")
