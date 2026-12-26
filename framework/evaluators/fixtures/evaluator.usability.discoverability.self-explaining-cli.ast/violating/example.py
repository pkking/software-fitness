import argparse


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--revision")
    try:
        parser.parse_args()
    except Exception:
        pass
