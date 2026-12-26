import argparse


def main():
    parser = argparse.ArgumentParser(description="Print a verbose status report.")
    parser.parse_args()
    print("starting report")
    print("loading revision")
    print("evaluating criteria")
    print("report complete")
