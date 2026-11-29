"""Verify a read-only Windows lab evidence export before consuming its files."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import uuid


NAME = re.compile(r'[a-z0-9][a-z0-9_-]{0,47}\.(?:json|log|txt|zjs)')
MAX_BYTES = 96 * 1024 * 1024


def verify(directory, token):
    receipt = directory / 'manifest.json'
    if directory.is_symlink() or receipt.is_symlink() or not receipt.is_file() or receipt.stat().st_size > 65536:
        raise ValueError('Expected a small regular export manifest')
    data = json.loads(receipt.read_bytes())
    if (data['schema'] != 'm1136-windows-evidence-v1' or data['run_id'] != directory.name
            or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,47}', directory.name)
            or data['token'] != str(token) or not 1 <= len(data['files']) <= 64):
        raise ValueError('Unexpected export identity')
    files = data['files']
    names = [entry['name'] for entry in files] + data['missing']
    if (len(names) > 64 or len(set(names)) != len(names) or 'manifest.json' in names
            or not all(NAME.fullmatch(name) for name in names)
            or {item.name for item in directory.iterdir()} != {'manifest.json', *(entry['name'] for entry in files)}):
        raise ValueError('Unexpected export file inventory')
    total = 0
    for entry in files:
        path = directory / entry['name']
        expected = entry['bytes']
        if (type(expected) is not int or expected < 0 or total + expected > MAX_BYTES
                or path.is_symlink() or not path.is_file() or path.stat().st_size != expected):
            raise ValueError(f'Unexpected file type or size: {path.name}')
        total += expected
        with path.open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != entry['sha256']:
                raise ValueError(f'Export hash mismatch: {path.name}')
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--token', type=uuid.UUID, required=True)
    args = parser.parse_args()
    try:
        result = verify(args.directory, args.token)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(2, f'{error}\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
