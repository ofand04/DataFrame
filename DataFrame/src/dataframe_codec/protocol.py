import hashlib
import math
import os
import struct
from pathlib import Path

import google_crc32c
from reedsolo import RSCodec

FRAME_WIDTH = 1920
FRAME_HEIGHT = 1080
FPS = 30
CELL_SIZE = 16
TILE_CELLS = 32
TILE_SIZE = CELL_SIZE * TILE_CELLS
TILE_COLUMNS = FRAME_WIDTH // TILE_SIZE
TILE_ROWS = FRAME_HEIGHT // TILE_SIZE
TILES_PER_FRAME = TILE_COLUMNS * TILE_ROWS

PACKET_MAGIC = b"DF"
PACKET_VERSION = 1
PACKET_HEADER = struct.Struct(">2sBBIHIH")
PACKET_SIZE = 80
PAYLOAD_SIZE = 60
PARITY_SIZE = 16
CODEWORD_SIZE = PACKET_SIZE + PARITY_SIZE
INNER_CELLS = 28
INNER_BITS = INNER_CELLS * INNER_CELLS
CALIBRATION_BITS = INNER_BITS - CODEWORD_SIZE * 8
CALIBRATION_PATTERN = bytes([0xAA, 0x55])

FILE_MAGIC = b"DFILE001"
FILE_HEADER = struct.Struct(">8sHQ32sH")
FILE_VERSION = 1
RS = RSCodec(PARITY_SIZE)


class ProtocolError(Exception):
    pass


def _bits_to_bytes(bits):
    return bytes(int("".join(str(int(bit)) for bit in bits[index:index + 8]), 2)
                 for index in range(0, len(bits), 8))


def _bytes_to_bits(data):
    result = []
    for value in data:
        result.extend((value >> shift) & 1 for shift in range(7, -1, -1))
    return result


def build_file_stream(source_path):
    source = Path(source_path)
    filename = source.name.encode("utf-8")
    if len(filename) > 65535:
        raise ProtocolError("The filename is too long for this protocol version.")
    size = source.stat().st_size
    digest = hashlib.sha256()
    with source.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    header = FILE_HEADER.pack(FILE_MAGIC, FILE_VERSION, size, digest.digest(), len(filename))
    with source.open("rb") as handle:
        return header + filename + handle.read()


def split_packets(stream, transfer_id=None):
    if transfer_id is None:
        transfer_id = int.from_bytes(os.urandom(4), "big")
    packets = []
    for sequence, offset in enumerate(range(0, len(stream), PAYLOAD_SIZE)):
        payload = stream[offset:offset + PAYLOAD_SIZE]
        padded = payload.ljust(PAYLOAD_SIZE, b"\x00")
        header = PACKET_HEADER.pack(
            PACKET_MAGIC,
            PACKET_VERSION,
            0,
            transfer_id,
            0,
            sequence,
            len(payload)
        )
        body = header + padded
        checksum = google_crc32c.value(body).to_bytes(4, "big")
        packet = body + checksum
        if len(packet) != PACKET_SIZE:
            raise ProtocolError("Internal packet size mismatch.")
        packets.append(RS.encode(packet))
    return transfer_id, packets


def decode_packet(codeword):
    if len(codeword) != CODEWORD_SIZE:
        raise ProtocolError("Unexpected codeword length.")
    try:
        packet = bytes(RS.decode(codeword)[0])
    except Exception as error:
        raise ProtocolError("Reed-Solomon correction failed.") from error
    body = packet[:-4]
    expected = int.from_bytes(packet[-4:], "big")
    actual = google_crc32c.value(body)
    if actual != expected:
        raise ProtocolError("Packet checksum mismatch.")
    fields = PACKET_HEADER.unpack(body[:PACKET_HEADER.size])
    magic, version, flags, transfer_id, block_id, sequence, payload_length = fields
    if magic != PACKET_MAGIC or version != PACKET_VERSION:
        raise ProtocolError("Unsupported packet identifier or version.")
    if payload_length > PAYLOAD_SIZE:
        raise ProtocolError("Invalid payload length.")
    payload = body[PACKET_HEADER.size:PACKET_HEADER.size + PAYLOAD_SIZE]
    return {
        "transfer_id": transfer_id,
        "block_id": block_id,
        "sequence": sequence,
        "payload": payload[:payload_length]
    }


def encode_tile(codeword):
    if len(codeword) != CODEWORD_SIZE:
        raise ProtocolError("Unexpected codeword length.")
    bits = _bytes_to_bits(codeword)
    calibration = _bytes_to_bits(CALIBRATION_PATTERN)
    bits.extend(calibration[:CALIBRATION_BITS])
    tile = bytearray([255]) * (TILE_SIZE * TILE_SIZE)
    for row in range(TILE_CELLS):
        for column in range(TILE_CELLS):
            if row < 2 or row >= TILE_CELLS - 2 or column < 2 or column >= TILE_CELLS - 2:
                value = 0
            else:
                index = (row - 2) * INNER_CELLS + (column - 2)
                value = 255 if bits[index] else 0
            y0 = row * CELL_SIZE
            x0 = column * CELL_SIZE
            for y in range(y0, y0 + CELL_SIZE):
                start = y * TILE_SIZE + x0
                tile[start:start + CELL_SIZE] = bytes([value]) * CELL_SIZE
    import numpy as np
    return np.frombuffer(tile, dtype=np.uint8).reshape(TILE_SIZE, TILE_SIZE)


def decode_tile(tile):
    import numpy as np
    if tile.shape[0] != TILE_SIZE or tile.shape[1] != TILE_SIZE:
        raise ProtocolError("Unexpected tile dimensions.")
    if tile.ndim == 3:
        gray = cv2_gray(tile)
    else:
        gray = tile
    bits = []
    for row in range(2, TILE_CELLS - 2):
        for column in range(2, TILE_CELLS - 2):
            y = row * CELL_SIZE + CELL_SIZE // 2
            x = column * CELL_SIZE + CELL_SIZE // 2
            bits.append(1 if int(gray[y, x]) >= 128 else 0)
    return _bits_to_bytes(bits[:CODEWORD_SIZE * 8])


def cv2_gray(tile):
    import cv2
    return cv2.cvtColor(tile, cv2.COLOR_BGR2GRAY)


def packetize_file(source_path):
    stream = build_file_stream(source_path)
    return split_packets(stream)


def recover_file(packet_map, output_path):
    if 0 not in packet_map:
        raise ProtocolError("The first packet is missing.")
    initial = packet_map[0]
    if len(initial) < FILE_HEADER.size:
        raise ProtocolError("The first packet does not contain the file header.")
    magic, version, file_size, expected_hash, filename_length = FILE_HEADER.unpack(
        initial[:FILE_HEADER.size]
    )
    if magic != FILE_MAGIC or version != FILE_VERSION:
        raise ProtocolError("Unsupported file container.")
    stream_length = FILE_HEADER.size + filename_length + file_size
    packet_count = math.ceil(stream_length / PAYLOAD_SIZE)
    missing = [index for index in range(packet_count) if index not in packet_map]
    if missing:
        raise ProtocolError(f"Missing {len(missing)} packet(s); first missing sequence is {missing[0]}.")
    stream = b"".join(packet_map[index] for index in range(packet_count))[:stream_length]
    filename_start = FILE_HEADER.size
    filename_end = filename_start + filename_length
    try:
        filename = stream[filename_start:filename_end].decode("utf-8")
    except UnicodeDecodeError as error:
        raise ProtocolError("The stored filename is not valid UTF-8.") from error
    content = stream[filename_end:]
    if len(content) != file_size:
        raise ProtocolError("Reconstructed file size does not match the manifest.")
    actual_hash = hashlib.sha256(content).digest()
    if actual_hash != expected_hash:
        raise ProtocolError("SHA-256 verification failed.")
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(content)
    return filename, file_size, actual_hash.hex()
