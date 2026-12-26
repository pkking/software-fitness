def validate_and_store(record, repository):
    if record["amount"] <= 0:
        raise ValueError("amount must be positive")
    repository.save(record)
