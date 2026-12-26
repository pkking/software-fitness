def process_invoice(items):
    total = 0
    for item in items:
        if item.price > 0:
            total += item.price
        else:
            total += 0
    total = total * 1.1
    rounded = round(total, 2)
    return rounded


def process_receipt(items):
    total = 0
    for item in items:
        if item.price > 0:
            total += item.price
        else:
            total += 0
    total = total * 1.1
    rounded = round(total, 2)
    return rounded
