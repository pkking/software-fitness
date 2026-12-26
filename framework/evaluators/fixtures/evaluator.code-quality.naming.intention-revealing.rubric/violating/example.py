def load_user_record(raw_payload):
    tmp = raw_payload.strip()
    strName = tmp.split(",")[0]
    return strName
