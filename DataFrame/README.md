# DataFrame

DataFrame is an experimental project for transporting arbitrary files through ordinary video files. The sender converts file bytes into machine-readable visual tiles, writes those tiles into an MP4, and the receiver reconstructs the original bytes from the downloaded video.

The first prototype is deliberately narrow. It tests a local encode/decode round trip. It does not yet claim that videos will survive YouTube, Vimeo, messaging apps, arbitrary resizing, or every transcoding profile.

## Current scope

- Accept any input file as bytes; the codec does not need to understand its format.
- Preserve the original filename as UTF-8 metadata.
- Encode data into monochrome visual tiles.
- Apply Reed–Solomon error correction to each tile packet.
- Store a SHA-256 digest in the file container.
- Verify the digest before writing recovered content.
- Generate and read H.264 MP4 files.

Text and image inputs do not need separate transport codecs. They can be supplied as ordinary files or converted to their exact byte representation by a future application layer. No OCR, document conversion, or image re-encoding is involved.

## Requirements

- Python 3.10 or newer
- FFmpeg with `libx264`
- The Python dependencies listed in `pyproject.toml`

## Install

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
```

On Windows, activate the environment with `.venv\\Scripts\\activate`.

## Encode and decode

```bash
dataframe encode ./input.pdf ./transfer.mp4
dataframe decode ./transfer.mp4 ./recovered.pdf
```

The output path is chosen by the caller. The original filename is also retained in the decoder's JSON report.

The decoder refuses to write a recovered file if required packets are missing or the SHA-256 digest does not match.

## Run tests

```bash
pytest
```

## Prototype limits

The v0.1 layout uses 1920×1080 frames at 30 frames per second. A tile is 32×32 cells, with a 16-pixel cell pitch. Each tile carries an 80-byte packet protected by 16 Reed–Solomon parity bytes. Six tiles fit in one frame.

The decoder currently expects the original 1920×1080 frame dimensions and the fixed tile grid. It samples cell centers and does not yet estimate geometry after resizing, rotation, cropping, or perspective changes. Missing packets are detected but not repaired across frames.

The current file container reads the source file into memory. Streaming, large-file segmentation, encryption, compression, RaptorQ repair symbols, and platform-transcoding resilience are later milestones.

## Project status

This is a research prototype, not a finished archival or secure-transfer system. Treat generated videos as experimental until the platform compatibility and recovery tests are complete.
