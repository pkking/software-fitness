from src.auth import allow

def test_denies_unknown_user():
    assert allow("guest") is False
