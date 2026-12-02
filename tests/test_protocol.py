import hashlib

import pytest

from dataframe_codec.protocol import (
    PACKET_SIZE,
    CODEWORD_SIZE,
    PAYLOAD_SIZE,
    split_packets,
    decode_packet,
    encode_tile,
    decode_tile,
    build_file_stream,
    recover_file,
    ProtocolError
)


def test_packet_round_trip():
    transfer_id, packets = split_packets(b"DataFrame test payload")
    decoded = decode_packet(packets[0])
    assert decoded["transfer_id"] == transfer_id
    assert decoded["sequence"] == 0
    assert decoded["payload"] == b"DataFrame test payload"


def test_tile_round_trip():
    _, packets = split_packets(b"tile test")
    tile = encode_tile(packets[0])
    codeword = decode_tile(tile)
    decoded = decode_packet(codeword)
    assert decoded["payload"] == b"tile test"


def test_file_container_round_trip(tmp_path):
    source = tmp_path / "report with spaces.pdf"
    content = bytes(range(256)) * 7
    source.write_bytes(content)
    stream = build_file_stream(source)
    _, packets = split_packets(stream)
    packet_map = {}
    for packet in packets:
        decoded = decode_packet(packet)
        packet_map[decoded["sequence"]] = decoded["payload"]
    output = tmp_path / "recovered.bin"
    filename, size, digest = recover_file(packet_map, output)
    assert filename == source.name
    assert size == len(content)
    assert output.read_bytes() == content
    assert digest == hashlib.sha256(content).hexdigest()


def test_missing_packet_is_rejected(tmp_path):
    source = tmp_path / "source.bin"
    source.write_bytes(b"x" * 500)
    _, packets = split_packets(build_file_stream(source))
    packet_map = {}
    for packet in packets:
        decoded = decode_packet(packet)
        packet_map[decoded["sequence"]] = decoded["payload"]
    packet_map.pop(1)
    with pytest.raises(ProtocolError, match="Missing"):
        recover_file(packet_map, tmp_path / "out.bin")


def test_reed_solomon_corrects_eight_byte_errors():
    _, packets = split_packets(b"correction test")
    damaged = bytearray(packets[0])
    for index in range(8):
        damaged[index * 7] ^= (index + 1)
    decoded = decode_packet(bytes(damaged))
    assert decoded["payload"] == b"correction test"
