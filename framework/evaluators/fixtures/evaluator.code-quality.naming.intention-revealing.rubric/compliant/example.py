class InvoiceCalculator:
    def calculate_total(self, line_items):
        total_amount = 0
        for i in range(len(line_items)):
            total_amount += line_items[i].price
        return total_amount
