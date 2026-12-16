"""Provision or rotate the separately authenticated Itinera administrator."""
import argparse
import getpass
import secrets
import tempfile
from pathlib import Path

from argon2 import PasswordHasher

from .config import ADMIN_EMAIL

ROOT = Path(__file__).resolve().parents[1]
ADMIN_KEYS = {
    'ADMIN_EMAIL',
    'ADMIN_PASSWORD_HASH',
    'ADMIN_JWT_SECRET',
    'ADMIN_BOOTSTRAP_ENABLED',
}


def main() -> None:
    parser = argparse.ArgumentParser(description='Configure the separate Itinera admin login.')
    parser.add_argument('--rotate', action='store_true', help='Replace an existing admin password and signing secret.')
    parser.add_argument('--email', help='Administrator email address (required on first setup).')
    args = parser.parse_args()
    admin_email = (args.email or ADMIN_EMAIL).strip().lower()
    if '@' not in admin_email or len(admin_email) > 254:
        raise SystemExit('Enter a valid administrator email address.')

    password = getpass.getpass('New admin password (minimum 12 characters): ')
    confirmation = getpass.getpass('Confirm admin password: ')
    if len(password) < 12:
        raise SystemExit('Admin password must contain at least 12 characters.')
    if not secrets.compare_digest(password, confirmation):
        raise SystemExit('Passwords do not match.')

    env_path = ROOT / '.env'
    existing_text = env_path.read_text(encoding='utf-8') if env_path.exists() else ''
    existing_admin_values = {}
    kept_lines = []
    for line in existing_text.splitlines():
        key, separator, value = line.partition('=')
        if separator and key.strip() in ADMIN_KEYS:
            existing_admin_values[key.strip()] = value.strip()
        else:
            kept_lines.append(line)
    if (
        existing_admin_values.get('ADMIN_BOOTSTRAP_ENABLED', '').lower() == 'true'
        and existing_admin_values.get('ADMIN_PASSWORD_HASH')
        and not args.rotate
    ):
        raise SystemExit('Admin is already configured. Use --rotate to replace its credentials.')

    values = {
        'ADMIN_EMAIL': admin_email,
        'ADMIN_PASSWORD_HASH': PasswordHasher().hash(password),
        'ADMIN_JWT_SECRET': secrets.token_urlsafe(48),
        'ADMIN_BOOTSTRAP_ENABLED': 'true',
    }
    newline = '\r\n' if '\r\n' in existing_text else '\n'
    content = newline.join(kept_lines).rstrip('\r\n')
    if content:
        content += newline + newline
    content += '# Dedicated Itinera administrator credentials' + newline
    content += newline.join(f'{key}={value}' for key, value in values.items()) + newline

    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode='w',
            encoding='utf-8',
            newline='',
            dir=ROOT,
            prefix='.env.admin-',
            suffix='.tmp',
            delete=False,
        ) as temporary:
            temporary.write(content)
            temporary.flush()
            temporary_path = Path(temporary.name)
        temporary_path.replace(env_path)
    finally:
        if temporary_path and temporary_path.exists():
            temporary_path.unlink()

    print(f'Admin credentials configured for {admin_email} in .env.')
    print('The password was not stored in plaintext. Keep .env private.')


if __name__ == '__main__':
    main()
