import importlib

def load_repo():
    return importlib.import_module('src.infrastructure.repo')
