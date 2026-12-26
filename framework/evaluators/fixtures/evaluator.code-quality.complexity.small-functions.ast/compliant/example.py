def clamp_percentage(value):
    if value < 0:
        return 0
    if value > 100:
        return 100
    return value


def summarize_scores(scores):
    total = 0
    for score in scores:
        total += score
    count = len(scores)
    return total / count if count else 0
