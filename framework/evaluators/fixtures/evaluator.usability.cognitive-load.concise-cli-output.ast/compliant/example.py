import argparse
import json


def build_parser():
    parser = argparse.ArgumentParser(description="Report status for one revision.")
    parser.add_argument("--revision", help="Pinned revision to inspect.")
    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()
    print(json.dumps({"revision": args.revision, "ok": True}))
