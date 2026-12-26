"""Key the navy studio background of the recording to white (same key as build.py).

usage: python3 reel_key.py source/original.mp4 build/keyed.mp4
"""
import subprocess, sys
import numpy as np

SRC, OUT = sys.argv[1:3]
W, H, FPS = 1080, 1920, 30
NAVY = np.array([85, 33, 24], np.float32)  # BGR
LO, HI = 8.0, 66.0
dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", SRC, "-vf", f"fps={FPS},scale={W}:{H}",
                        "-pix_fmt", "bgr24", "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
                        "-r", str(FPS), "-i", "-", "-i", SRC, "-map", "0:v", "-map", "1:a", "-c:v", "libx264",
                        "-crf", "16", "-pix_fmt", "yuv420p", "-c:a", "copy", OUT], stdin=subprocess.PIPE)
while len(buf := dec.stdout.read(W * H * 3)) == W * H * 3:
    f = np.frombuffer(buf, np.uint8).reshape(H, W, 3).astype(np.float32)
    d = np.linalg.norm(f - NAVY, axis=2)
    f = np.clip(f + np.clip((HI - d) / (HI - LO), 0, 1)[..., None] * (255 - NAVY), 0, 255)
    b, m = f[..., 0], np.maximum(f[..., 1], f[..., 2])
    f[..., 0] = np.where((d < 95) & (b > m), m, b)
    enc.stdin.write(f.astype(np.uint8).tobytes())
enc.stdin.close()
if enc.wait():
    sys.exit("ffmpeg failed")
