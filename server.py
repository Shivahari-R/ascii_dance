import cv2
import numpy as np
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
VIDEO_PATH = os.path.join(BASE_DIR, "dance.mp4")

WIDTH = 130
TARGET_FPS = 16  # Smooth playback with far less network congestion
CHARS = " .'`^\",:;Il!i><~+_-?][}{1)(|\\/tfjrxnuvczXYUJCLQ0OZmwqpdbkhao*#MW&8%B@$"

print("Pre-rendering and compressing frames...")
cap = cv2.VideoCapture(VIDEO_PATH)
if not cap.isOpened():
    print("Error: Could not open dance.mp4")
    sys.exit(1)

orig_fps = cap.get(cv2.CAP_PROP_FPS) or 24
step = max(1, round(orig_fps / TARGET_FPS))
frame_delay = 1.0 / TARGET_FPS
frames = []

frame_idx = 0
while True:
    ret, frame = cap.read()
    if not ret:
        break
    if frame_idx % step != 0:
        frame_idx += 1
        continue
    frame_idx += 1

    h, w, _ = frame.shape
    new_h = int((h / w) * WIDTH * 0.48)
    resized = cv2.resize(frame, (WIDTH, new_h), interpolation=cv2.INTER_AREA)

    hsv = cv2.cvtColor(resized, cv2.COLOR_BGR2HSV).astype(np.float32)
    hsv[:, :, 1] = np.clip(hsv[:, :, 1] * 1.35, 0, 255)
    hsv[:, :, 2] = np.clip(hsv[:, :, 2] * 1.25, 0, 255)
    vibrant = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)

    gray = cv2.cvtColor(vibrant, cv2.COLOR_BGR2GRAY)
    gray = cv2.normalize(gray, None, 0, 255, cv2.NORM_MINMAX)

    lines = []
    last_color = None
    for y in range(new_h):
        row_chars = []
        for x in range(WIDTH):
            b, g, r = vibrant[y, x]
            brightness = gray[y, x]
            if brightness < 28:
                row_chars.append(" ")
            else:
                # Quantize RGB slightly (nearest 8) so identical sky tones share one ANSI code
                qr, qg, qb = (int(r) // 8) * 8, (int(g) // 8) * 8, (int(b) // 8) * 8
                color = (qr, qg, qb)
                if color != last_color:
                    row_chars.append(f"\033[38;2;{qr};{qg};{qb}m")
                    last_color = color
                idx = min(len(CHARS) - 1, int(brightness / 256 * len(CHARS)))
                row_chars.append(CHARS[idx])
        # \033[K clears any leftover characters at the end of a line without blanking the screen
        lines.append("".join(row_chars) + "\033[K")

    # \033[H overwrites in place (no \033[2J screen wipe = zero flicker!)
    frame_bytes = ("\033[H" + "\n".join(lines) + "\033[0m\n").encode("utf-8")
    frames.append(frame_bytes)

cap.release()
avg_kb = sum(len(f) for f in frames) / max(1, len(frames)) / 1024
print(f"Loaded {len(frames)} frames (~{avg_kb:.1f} KB/frame).")

class AsciiStreamHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        user_agent = self.headers.get("User-Agent", "").lower()

        if "curl" not in user_agent and "wget" not in user_agent and "powershell" not in user_agent:
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            host = self.headers.get("Host", "your-url")
            msg = f"Open your terminal and run:\n\n    curl -N https://{host}\n"
            self.wfile.write(msg.encode("utf-8"))
            return

        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()

        # Clear screen and hide cursor once at the start of the stream
        self.wfile.write(b"\033[2J\033[?25l")
        self.wfile.flush()

        try:
            while True:
                for frame_data in frames:
                    start = time.time()
                    self.wfile.write(frame_data)
                    self.wfile.flush()
                    elapsed = time.time() - start
                    if elapsed < frame_delay:
                        time.sleep(frame_delay - elapsed)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, format, *args):
        pass

port = int(os.environ.get("PORT", 8080))
print(f"Server listening on 0.0.0.0:{port}")
ThreadingHTTPServer(("0.0.0.0", port), AsciiStreamHandler).serve_forever()
