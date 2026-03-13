import urllib.request
import os

base_url = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
files = [
    ("kokoro-v1.0.int8.onnx", "kokoro-v1.0.int8.onnx"),
    ("voices-v1.0.bin", "voices-v1.0.bin"),
]

for fname, outname in files:
    url = f"{base_url}/{fname}"
    print(f"Downloading {fname}...")
    urllib.request.urlretrieve(url, outname)
    size = os.path.getsize(outname) / 1024 / 1024
    print(f"  Saved {outname} ({size:.1f} MB)")

print("All done!")
