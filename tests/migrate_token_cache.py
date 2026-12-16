"""Explicitly migrate legacy unit-test token YAML files into macOS Keychain.

Run with ``python -m tests.migrate_token_cache`` from the repository root.
"""

from pathlib import Path

from tests.token_cache import UnitTestTokenCache


def main() -> int:
    """Migrate every known unit-test token cache present under ``tests``.

    :return: Process exit status, where zero indicates success.
    :raises RuntimeError: If Keychain access or migration fails.
    """
    tests_dir = Path(__file__).parent
    outcomes = UnitTestTokenCache.migrate_existing(tests_dir)
    if not outcomes:
        print('No legacy unit-test token caches found.')
        return 0

    for cache_name, outcome in outcomes:
        if outcome == 'migrated':
            print(f'Migrated {cache_name} to macOS Keychain.')
        else:
            print(f'{cache_name} already has a Keychain entry; legacy YAML was preserved.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
