from dataclasses import dataclass
from src.adapters import acl

@dataclass
class Order:
    identifier: str

def translate(raw):
    return acl.to_domain(raw)
