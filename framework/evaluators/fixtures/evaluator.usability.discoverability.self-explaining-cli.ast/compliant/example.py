import argparse


def build_parser():
    parser = argparse.ArgumentParser(description="Evaluate a pinned revision.")
    parser.add_argument("--revision", help="Commit or tree hash to evaluate.")
    return parser


def main():
    parser = build_parser()
    parser.parse_args()
