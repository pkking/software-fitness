def persist(record, path):
    try:
        path.write_text(record, encoding="utf-8")
    except Exception:
        pass
