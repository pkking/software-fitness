from src.infrastructure.repo import save_order

class Order:
    def persist(self):
        return save_order(1)
