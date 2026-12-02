# DataFrame Video Protocol: prototype notes

This document describes the current implementation, not a finalized wire standard.

## Transport model

The transport layer treats the input as an opaque byte sequence. File format parsing is outside the protocol. The container records the original filename, byte length, and SHA-256 digest, followed by the unchanged file bytes.

## File container

All integer fields use network byte order.

| Field | Size |
|---|---:|
| Magic (`DFILE001`) | 8 bytes |
| Container version | 2 bytes |
| Original file length | 8 bytes |
| SHA-256 | 32 bytes |
| UTF-8 filename length | 2 bytes |
| UTF-8 filename | Variable |
| Original file bytes | Variable |

The current implementation stores the complete container in memory. This is acceptable only for the first proof of concept.

## Packet format

Each packet contains an 80-byte message followed by 16 Reed–Solomon parity bytes. The code uses `reedsolo` with GF(256), producing a 96-byte codeword.

| Field | Size |
|---|---:|
| Magic (`DF`) | 2 bytes |
| Packet version | 1 byte |
| Flags | 1 byte |
| Transfer identifier | 4 bytes |
| Block identifier | 2 bytes |
| Symbol sequence | 4 bytes |
| Payload length | 2 bytes |
| Payload | 60 bytes |
| CRC-32C | 4 bytes |

The CRC-32C covers the first 76 bytes of the packet. The payload is zero-padded for transmission; the payload-length field identifies the meaningful bytes in the final packet.

The current prototype uses one block identifier. The symbol sequence identifies packets within a transfer.

## Visual tile

A tile contains 32×32 cells. Each cell is 16×16 pixels, making a tile 512×512 pixels.

The outer two-cell border is black. The remaining 28×28 cells carry 784 bits. The first 768 bits represent the 96-byte Reed–Solomon codeword. The final 16 cells contain a calibration pattern reserved for future decoder improvements.

Black represents zero and white represents one. Bits are written most-significant-bit first, in row-major order.

## Frame layout

The prototype frame is 1920×1080 pixels. Three tiles fit across and two fit vertically, for six tiles per frame. Unused positions in the final frame remain white.

The MP4 encoder uses H.264, yuv420p, 30 fps, and a configurable CRF value. These settings are starting parameters, not a claim of platform robustness.

## Recovery

A receiver extracts each tile from its fixed frame position, samples the center of every data cell, reconstructs the 96-byte codeword, applies Reed–Solomon correction, and checks CRC-32C.

Packets with invalid correction or checksums are discarded. Duplicate packet sequences are ignored if their payloads agree. Conflicting duplicates are treated as an error.

Once the first packet provides the container header, the decoder calculates the required packet count. It refuses to write output if any required sequence is missing. It then checks the reconstructed file length and SHA-256 digest before writing the file.

## Known limitations

- No inter-frame fountain code or RaptorQ repair symbols.
- No geometry recovery after resizing, cropping, rotation, or perspective distortion.
- No adaptive thresholding or confidence-based cell decisions.
- No streaming file I/O.
- No encryption or compression.
- No platform-transcoding test results.
- Fixed 1080p dimensions and fixed tile coordinates.
