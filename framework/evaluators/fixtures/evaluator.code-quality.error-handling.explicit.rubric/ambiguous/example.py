def find_record(records, key):
    for record in records:
        if record.key == key:
            return record
    return None
