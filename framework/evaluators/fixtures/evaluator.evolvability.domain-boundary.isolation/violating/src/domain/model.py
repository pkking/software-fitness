import sqlite3
from src.infra import repo

def load_order(identifier):
    return repo.fetch(identifier)
