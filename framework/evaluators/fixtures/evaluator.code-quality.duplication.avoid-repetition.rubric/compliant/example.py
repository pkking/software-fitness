def validate_name(name):
    if not name:
        raise ValueError("name required")
    return name.strip()


def validate_email(email):
    if not email:
        raise ValueError("email required")
    return email.strip()
