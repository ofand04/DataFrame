# Testing

The unit tests cover packet construction, Reed–Solomon correction, tile bit ordering, file-container reconstruction, missing-packet rejection, and byte-for-byte integrity.

Run the test suite with:

```bash
pytest
```

The end-to-end CLI test should be run on a machine with FFmpeg and `libx264` installed:

```bash
dataframe encode ./sample.bin ./sample.mp4
dataframe decode ./sample.mp4 ./recovered.bin
sha256sum ./sample.bin ./recovered.bin
```

The two hashes must match.

A successful local round trip validates only the current fixed-grid prototype. It does not establish that a social video platform preserves the visual data. Platform testing must download the actual processed rendition and run the decoder against that file.
