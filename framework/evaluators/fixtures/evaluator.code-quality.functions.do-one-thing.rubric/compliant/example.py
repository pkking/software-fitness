def validate_order(order):
    if order.total <= 0:
        raise ValueError("order total must be positive")
    return True


def handle_checkout(order, repository, renderer):
    validate_order(order)
    repository.save(order)
    renderer.render(order)
