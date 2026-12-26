class PriceCalculator:
    def __init__(self, tax_rate):
        self.tax_rate = tax_rate

    def gross(self, net):
        return net * (1 + self.tax_rate)

    def tax(self, net):
        return net * self.tax_rate
