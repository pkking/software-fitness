from src.application.service import create_order
from src.domain.model import Order

def save_order(order_id):
    order = create_order(order_id)
    return order
