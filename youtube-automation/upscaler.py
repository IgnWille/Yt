"""
Real-ESRGAN 4x upscaler using torch directly.
Downloads weights on first run, then runs on GPU.
~1-2 sec per image on RTX 3060.
"""
import torch
import torch.nn as nn
import numpy as np
from PIL import Image
import os
import requests

WEIGHTS_URL = "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.0/RealESRGAN_x4plus.pth"
WEIGHTS_PATH = os.path.join(os.path.dirname(__file__), "RealESRGAN_x4plus.pth")

# ── Minimal RRDB architecture (Real-ESRGAN backbone) ─────────────────────────

def make_layer(block, n_layers):
    layers = [block() for _ in range(n_layers)]
    return nn.Sequential(*layers)

class ResidualDenseBlock(nn.Module):
    def __init__(self, nf=64, gc=32):
        super().__init__()
        self.conv1 = nn.Conv2d(nf, gc, 3, 1, 1)
        self.conv2 = nn.Conv2d(nf + gc, gc, 3, 1, 1)
        self.conv3 = nn.Conv2d(nf + gc * 2, gc, 3, 1, 1)
        self.conv4 = nn.Conv2d(nf + gc * 3, gc, 3, 1, 1)
        self.conv5 = nn.Conv2d(nf + gc * 4, nf, 3, 1, 1)
        self.lrelu = nn.LeakyReLU(0.2, inplace=True)

    def forward(self, x):
        x1 = self.lrelu(self.conv1(x))
        x2 = self.lrelu(self.conv2(torch.cat((x, x1), 1)))
        x3 = self.lrelu(self.conv3(torch.cat((x, x1, x2), 1)))
        x4 = self.lrelu(self.conv4(torch.cat((x, x1, x2, x3), 1)))
        x5 = self.conv5(torch.cat((x, x1, x2, x3, x4), 1))
        return x5 * 0.2 + x

class RRDB(nn.Module):
    def __init__(self, nf=64, gc=32):
        super().__init__()
        self.rdb1 = ResidualDenseBlock(nf, gc)
        self.rdb2 = ResidualDenseBlock(nf, gc)
        self.rdb3 = ResidualDenseBlock(nf, gc)
    def forward(self, x):
        out = self.rdb1(x)
        out = self.rdb2(out)
        out = self.rdb3(out)
        return out * 0.2 + x

class RRDBNet(nn.Module):
    def __init__(self, in_nc=3, out_nc=3, nf=64, nb=23, gc=32, scale=4):
        super().__init__()
        self.conv_first = nn.Conv2d(in_nc, nf, 3, 1, 1)
        self.body = make_layer(lambda: RRDB(nf, gc), nb)
        self.conv_body = nn.Conv2d(nf, nf, 3, 1, 1)
        self.conv_up1 = nn.Conv2d(nf, nf, 3, 1, 1)
        self.conv_up2 = nn.Conv2d(nf, nf, 3, 1, 1)
        self.conv_hr = nn.Conv2d(nf, nf, 3, 1, 1)
        self.conv_last = nn.Conv2d(nf, out_nc, 3, 1, 1)
        self.lrelu = nn.LeakyReLU(0.2, inplace=True)

    def forward(self, x):
        fea = self.conv_first(x)
        trunk = self.conv_body(self.body(fea))
        fea = fea + trunk
        fea = self.lrelu(self.conv_up1(torch.nn.functional.interpolate(fea, scale_factor=2, mode='nearest')))
        fea = self.lrelu(self.conv_up2(torch.nn.functional.interpolate(fea, scale_factor=2, mode='nearest')))
        out = self.conv_last(self.lrelu(self.conv_hr(fea)))
        return out

# ── Public API ────────────────────────────────────────────────────────────────

_model = None

def _load_model():
    global _model
    if _model is not None:
        return _model

    if not os.path.exists(WEIGHTS_PATH):
        print("Downloading Real-ESRGAN weights (~64MB)...")
        r = requests.get(WEIGHTS_URL, stream=True)
        with open(WEIGHTS_PATH, "wb") as f:
            for chunk in r.iter_content(chunk_size=8192):
                f.write(chunk)
        print("Downloaded!")

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Loading Real-ESRGAN on {device}...")
    model = RRDBNet(nf=64, nb=23)
    state = torch.load(WEIGHTS_PATH, map_location=device, weights_only=False)
    # Handle different checkpoint formats
    if "params_ema" in state:
        model.load_state_dict(state["params_ema"], strict=False)
    elif "params" in state:
        model.load_state_dict(state["params"], strict=False)
    else:
        model.load_state_dict(state, strict=False)
    model.eval().to(device)
    if device.type == "cuda":
        model.half()  # float16 for much faster GPU inference
    _model = (model, device)
    return _model

def upscale_image(img_path: str, out_path: str = None) -> str:
    """Upscale image 4x using Real-ESRGAN. Returns output path."""
    if out_path is None:
        out_path = img_path  # overwrite in place

    model, device = _load_model()

    img = Image.open(img_path).convert("RGB")
    # Pre-shrink to 640x360 so x4 output = 2560x1440 (faster + right size)
    img = img.resize((640, 360), Image.LANCZOS)
    img_np = np.array(img).astype(np.float32) / 255.0
    img_t = torch.from_numpy(img_np).permute(2, 0, 1).unsqueeze(0).to(device)
    if device.type == "cuda":
        img_t = img_t.half()

    with torch.no_grad():
        out = model(img_t)

    out_np = out.squeeze(0).permute(1, 2, 0).cpu().numpy()
    out_np = np.clip(out_np * 255, 0, 255).astype(np.uint8)
    result = Image.fromarray(out_np)
    # Downsample to 2560x1440 (still 2x original, no need for full 5120x2880)
    result = result.resize((2560, 1440), Image.LANCZOS)
    result.save(out_path)

    # Free VRAM between images
    del img_t, out
    if device.type == "cuda":
        torch.cuda.empty_cache()

    return out_path


if __name__ == "__main__":
    import sys, time
    src = sys.argv[1] if len(sys.argv) > 1 else r"./output/aac539a4/images/10.png"
    dst = sys.argv[2] if len(sys.argv) > 2 else "test_esrgan_out.png"
    t = time.time()
    upscale_image(src, dst)
    print(f"Done in {time.time()-t:.1f}s → {dst}")
    img = Image.open(dst)
    print(f"Size: {img.size}")
