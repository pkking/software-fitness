import argparse


def run_task_scenario():
    return {"task": "discover", "success": True}


def main():
    parser = argparse.ArgumentParser(description="Run a representative task.")
    parser.parse_args()
    return run_task_scenario()
