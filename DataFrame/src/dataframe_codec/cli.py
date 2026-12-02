import argparse
import json
import sys

from .video import encode_video, decode_video


def main():
    parser = argparse.ArgumentParser(prog="dataframe")
    commands = parser.add_subparsers(dest="command", required=True)

    encode = commands.add_parser("encode")
    encode.add_argument("input")
    encode.add_argument("output")
    encode.add_argument("--crf", type=int, default=18)

    decode = commands.add_parser("decode")
    decode.add_argument("input")
    decode.add_argument("output")

    args = parser.parse_args()
    try:
        if args.command == "encode":
            result = encode_video(args.input, args.output, args.crf)
        else:
            result = decode_video(args.input, args.output)
        print(json.dumps(result, indent=2))
    except Exception as error:
        print(f"DataFrame: {error}", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
