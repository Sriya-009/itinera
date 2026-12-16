"""Generate a new Fernet key; store it in a secret manager, not in source control."""
from cryptography.fernet import Fernet
print(Fernet.generate_key().decode())
