def read_config(path):
    try:
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        log_error(f"failed to read config: {exc}")
        raise
