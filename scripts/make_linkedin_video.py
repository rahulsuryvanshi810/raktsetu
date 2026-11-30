"""Turn the 9 LinkedIn slides into a ~35 s MP4 (1080 x 1350, 30 fps, H.264) with a slow zoom on each
slide and cross-fades between them. Needs: pip install imageio-ffmpeg pillow

    python scripts/make_linkedin_video.py [extra_output_folder]
"""
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
PHOTOS = ROOT / "reports" / "linkedin" / "photos"
OUT = ROOT / "reports" / "linkedin" / "RaktSetu_video.mp4"
W, H, FPS, FADE = 1080, 1350, 30, 0.6
HOLD = [4.5, 4.0, 4.0, 4.0, 4.0, 4.0, 4.0, 4.2, 5.5]     # seconds each slide is on screen


def zoomed(im, z):
    w, h = int(W / z), int(H / z)
    x, y = (W - w) // 2, (H - h) // 2
    return im.crop((x, y, x + w, y + h)).resize((W, H), Image.BICUBIC)


def frames():
    slides = []
    for p in sorted(PHOTOS.glob("*-raktsetu.png")):
        im = Image.open(p).convert("RGB").resize((W, H))
        bg = im.getpixel((W - 30, H - 100))
        ImageDraw.Draw(im).rectangle([W - 240, H - 80, W - 40, H - 30], fill=bg)   # no "Swipe" cue in a video
        slides.append(im)
    for i, im in enumerate(slides):
        n = int(HOLD[i] * FPS)
        for f in range(n):
            frame = zoomed(im, 1.0 + 0.035 * f / n)
            fade_n = int(FADE * FPS)
            if i + 1 < len(slides) and f >= n - fade_n:
                a = (f - (n - fade_n)) / fade_n
                frame = Image.blend(frame, zoomed(slides[i + 1], 1.0), a)
            yield frame.tobytes()


def main():
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-shortest",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "medium", "-crf", "18", "-c:a", "aac",
           "-movflags", "+faststart", str(OUT)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    for b in frames():
        p.stdin.write(b)
    p.stdin.close()
    p.wait()
    for extra in sys.argv[1:]:
        Path(extra).write_bytes(OUT.read_bytes())
    print(OUT, f"{OUT.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
