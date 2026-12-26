def process(record, validator, normalizer, repository):
    if record is None:
        return None
    if record["kind"] == "a":
        value = normalizer(record)
    elif record["kind"] == "b":
        value = validator(record)
    else:
        value = record
    return value
