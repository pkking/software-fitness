def evaluate_candidate(value, threshold, weight, offset, scale):
    # handle special case
    if (value * weight + offset > threshold and value / scale < 10) or (value - offset < -threshold and weight + scale > 3):
        return value * weight - offset
    return 0
