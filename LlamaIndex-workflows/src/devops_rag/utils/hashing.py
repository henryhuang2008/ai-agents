from hashlib import sha256


def sha256_text(text: str) -> str:
    return sha256(text.encode()).hexdigest()
