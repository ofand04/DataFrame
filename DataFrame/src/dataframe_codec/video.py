import shutil
import subprocess
from pathlib import Path

import cv2
import numpy as np

from .protocol import (
    FRAME_WIDTH,
    FRAME_HEIGHT,
    FPS,
    TILE_SIZE,
    TILE_COLUMNS,
    TILE_ROWS,
    TILES_PER_FRAME,
    packetize_file,
    encode_tile,
    decode_tile,
    decode_packet,
    recover_file,
    ProtocolError
)


def _require_ffmpeg():
    executable = shutil.which("ffmpeg")
    if executable is None:
        raise RuntimeError("FFmpeg was not found. Install FFmpeg and make it available on PATH.")
    return executable


def _make_frame(codewords):
    frame = np.full((FRAME_HEIGHT, FRAME_WIDTH, 3), 255, dtype=np.uint8)
    for index, codeword in enumerate(codewords):
        row, column = divmod(index, TILE_COLUMNS)
        tile = encode_tile(codeword)
        y = row * TILE_SIZE
        x = column * TILE_SIZE
        frame[y:y + TILE_SIZE, x:x + TILE_SIZE] = tile[:, :, None]
    return frame


def encode_video(source_path, video_path, crf=18):
    ffmpeg = _require_ffmpeg()
    _, codewords = packetize_file(source_path)
    destination = Path(video_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    command = [
        ffmpeg, "-y",
        "-f", "rawvideo",
        "-pix_fmt", "rgb24",
        "-s", f"{FRAME_WIDTH}x{FRAME_HEIGHT}",
        "-r", str(FPS),
        "-i", "-",
        "-an",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", str(crf),
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(destination)
    ]
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        for start in range(0, len(codewords), TILES_PER_FRAME):
            group = codewords[start:start + TILES_PER_FRAME]
            frame = _make_frame(group)
            process.stdin.write(frame.tobytes())
        process.stdin.close()
        stderr = process.stderr.read().decode("utf-8", errors="replace")
        return_code = process.wait()
    except Exception:
        process.kill()
        process.wait()
        raise
    if return_code != 0:
        raise RuntimeError(f"FFmpeg failed: {stderr[-3000:]}")
    return {
        "video": str(destination),
        "packets": len(codewords),
        "frames": (len(codewords) + TILES_PER_FRAME - 1) // TILES_PER_FRAME
    }


def decode_video(video_path, output_path):
    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        raise RuntimeError("The video could not be opened.")
    packet_map = {}
    transfer_id = None
    frame_count = 0
    valid_tiles = 0
    try:
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            frame_count += 1
            if frame.shape[0] != FRAME_HEIGHT or frame.shape[1] != FRAME_WIDTH:
                raise ProtocolError(
                    f"Expected {FRAME_WIDTH}x{FRAME_HEIGHT} video frames; received "
                    f"{frame.shape[1]}x{frame.shape[0]}."
                )
            for row in range(TILE_ROWS):
                for column in range(TILE_COLUMNS):
                    y = row * TILE_SIZE
                    x = column * TILE_SIZE
                    tile = frame[y:y + TILE_SIZE, x:x + TILE_SIZE]
                    try:
                        codeword = decode_tile(tile)
                        packet = decode_packet(codeword)
                    except ProtocolError:
                        continue
                    if transfer_id is None:
                        transfer_id = packet["transfer_id"]
                    if packet["transfer_id"] != transfer_id:
                        continue
                    sequence = packet["sequence"]
                    previous = packet_map.get(sequence)
                    if previous is None:
                        packet_map[sequence] = packet["payload"]
                        valid_tiles += 1
                    elif previous != packet["payload"]:
                        raise ProtocolError(f"Conflicting copies of packet {sequence}.")
    finally:
        capture.release()
    if not packet_map:
        raise ProtocolError("No valid data tiles were recovered.")
    result = recover_file(packet_map, output_path)
    return {
        "output": str(output_path),
        "original_filename": result[0],
        "size": result[1],
        "sha256": result[2],
        "frames_read": frame_count,
        "valid_tiles": valid_tiles
    }
