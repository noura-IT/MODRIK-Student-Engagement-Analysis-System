from modrik.security import passwords

passwords.BCRYPT_ROUNDS = 4   # speed only; production uses 12 (see modrik/security/passwords.py)
