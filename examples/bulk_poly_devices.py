#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = [
#     "python-dotenv",
#     "PyYAML",
#     "wxc-sdk",
# ]
# ///
"""Provision third-party Poly devices from a CSV file.

The input CSV must have ``model``, ``mac_address``, and ``display_name`` columns.
Colon-separated MAC addresses are accepted; colons are removed for validation and
device creation while the trimmed CSV value is preserved in the report.
The model is matched against supported third-party device display names. The
display name must identify exactly one user or workspace. Results are written to
``<input-name>_results.csv`` by default. The report file is created with
owner-only permissions.

An access token can be supplied with ``--token`` or ``WEBEX_ACCESS_TOKEN``. A
service app can instead use ``SERVICE_APP_REFRESH_TOKEN``,
``SERVICE_APP_CLIENT_ID``, and ``SERVICE_APP_CLIENT_SECRET`` in the environment
or in ``bulk_poly_devices.env`` beside this script. Service app tokens are
cached in a local YAML file with owner-only permissions.

The token needs permissions to read supported devices, users, workspaces, and
devices, to validate MAC addresses, and to create devices. MAC validation
requires ``spark-admin:telephony_config_write``.

Examples::

    python bulk_poly_devices.py devices.csv
    python bulk_poly_devices.py devices.csv --dry-run
    python bulk_poly_devices.py devices.csv --output provisioned.csv --token TOKEN
    python bulk_poly_devices.py devices.csv --log-file requests.har
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import logging
import os
import sys
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from io import TextIOWrapper
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

from wxc_sdk import WebexSimpleApi
from wxc_sdk.common import ValidationStatus
from wxc_sdk.devices import Device
from wxc_sdk.har_writer import HarWriter
from wxc_sdk.integration import Integration
from wxc_sdk.telephony.devices import DeviceManufacturer, MACState, SupportedDevice
from wxc_sdk.tokens import Tokens

SERVICE_APP_ENVS = (
    'SERVICE_APP_REFRESH_TOKEN',
    'SERVICE_APP_CLIENT_ID',
    'SERVICE_APP_CLIENT_SECRET',
)
# The service app refresh flow does not use this URL, but Integration requires a string value.
SERVICE_APP_REDIRECT_URL = 'http://localhost:6001/redirect'
REQUIRED_COLUMNS = ('model', 'mac_address', 'display_name')
RESULT_COLUMNS = ('result',)
MAC_VALIDATION_BATCH_SIZE = 50


@dataclass(frozen=True)
class OwnerReference:
    """Reference to the unique user or workspace selected for a device.

    :param owner_type: ``person`` or ``workspace``.
    :param owner_id: API identifier of the selected owner.
    """

    owner_type: str
    owner_id: str


def _open_log_stream(path: Path) -> TextIOWrapper:
    """Open a new log file with owner-only permissions and without following symlinks.

    :param path: Log file path.
    :return: Writable UTF-8 text stream.
    :raises OSError: If the file cannot be opened securely.
    """
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, 'O_NOFOLLOW', 0)
    file_descriptor = os.open(path, flags, 0o600)
    try:
        os.fchmod(file_descriptor, 0o600)
        return os.fdopen(file_descriptor, 'w', encoding='utf-8')
    except Exception:
        os.close(file_descriptor)
        raise


@contextmanager
def setup_request_logging(api: WebexSimpleApi, log_file: Path | None) -> Iterator[None]:
    """Record SDK request and response details in a protected log file.

    A ``.har`` suffix selects HAR output; other suffixes receive SDK debug logs.

    :param api: Authenticated SDK client to observe.
    :param log_file: Optional destination for request logging.
    :yield: Control while the API workflow is being logged.
    :raises OSError: If the selected log file cannot be created.
    """
    if log_file is None:
        yield
        return

    with _open_log_stream(log_file) as log_stream:
        if log_file.suffix.casefold() == '.har':
            with HarWriter(api=api, path=log_stream):
                yield
            return

        root_logger = logging.getLogger()
        previous_level = root_logger.level
        file_handler = logging.StreamHandler(log_stream)
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
        root_logger.setLevel(logging.DEBUG)
        root_logger.addHandler(file_handler)
        try:
            yield
        finally:
            root_logger.removeHandler(file_handler)
            file_handler.flush()
            file_handler.close()
            root_logger.setLevel(previous_level)


def _token_cache_path(client_id: str) -> Path:
    """Return a stable cache path without embedding the client ID in a filename.

    :param client_id: Service app client identifier.
    :return: Path to the token cache in the current directory.
    """
    client_key = hashlib.sha256(client_id.encode('utf-8')).hexdigest()[:16]
    return Path.cwd() / f'.bulk_poly_devices_tokens_{client_key}.yml'


def _read_cached_tokens(path: Path) -> Tokens | None:
    """Read and validate a cached token file, returning ``None`` if it is unusable.

    :param path: Token cache path.
    :return: Parsed tokens, or ``None`` when the file is absent or invalid.
    :raises OSError: If checking the cache path fails.
    """
    if not path.is_file():
        return None
    try:
        with path.open(encoding='utf-8') as cache_file:
            data = yaml.safe_load(cache_file)
        return Tokens.model_validate(data)
    except (OSError, ValueError, TypeError, yaml.YAMLError):
        return None


def _write_cached_tokens(path: Path, tokens: Tokens) -> None:
    """Persist service app tokens with owner-only file permissions.

    :param path: Token cache path.
    :param tokens: Refreshed service app tokens.
    :raises OSError: If the cache cannot be created or written.
    :raises yaml.YAMLError: If the token data cannot be serialized.
    """
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, 'O_NOFOLLOW', 0)
    file_descriptor = os.open(path, flags, 0o600)
    try:
        os.fchmod(file_descriptor, 0o600)
        with os.fdopen(file_descriptor, 'w', encoding='utf-8') as cache_file:
            file_descriptor = -1
            yaml.safe_dump(tokens.model_dump(exclude_none=True), cache_file)
    finally:
        if file_descriptor >= 0:
            os.close(file_descriptor)


def get_tokens(token: str | None) -> Tokens | None:
    """Get credentials from the CLI, service app configuration, or access token env.

    :param token: Optional explicit access token from ``--token``.
    :return: Tokens for the API, or ``None`` when no credentials are configured.
    :raises ValueError: If service app credentials are only partially configured.
    :raises Exception: If service app token refresh fails.
    """
    if token:
        return Tokens(access_token=token)

    refresh_token = os.getenv(SERVICE_APP_ENVS[0])
    client_id = os.getenv(SERVICE_APP_ENVS[1])
    client_secret = os.getenv(SERVICE_APP_ENVS[2])
    if refresh_token and client_id and client_secret:
        cache_path = _token_cache_path(client_id)
        tokens = _read_cached_tokens(cache_path)
        if tokens is None:
            tokens = Tokens(refresh_token=refresh_token)
        if tokens.expires_in is None or tokens.remaining < 24 * 60 * 60:
            integration = Integration(
                client_id=client_id,
                client_secret=client_secret,
                scopes=[],
                redirect_url=SERVICE_APP_REDIRECT_URL,
            )
            integration.refresh(tokens=tokens)
            _write_cached_tokens(cache_path, tokens)
        return tokens

    access_token = os.getenv('WEBEX_ACCESS_TOKEN')
    if access_token:
        return Tokens(access_token=access_token)
    service_app_values = (refresh_token, client_id, client_secret)
    if any(service_app_values):
        missing = [name for name, value in zip(SERVICE_APP_ENVS, service_app_values, strict=True) if not value]
        raise ValueError(f'incomplete service app configuration; missing {", ".join(missing)}')
    return None


def read_input(path: Path) -> tuple[list[str], list[dict[str, Any]]]:
    """Read the input CSV and check its headers.

    :param path: CSV input path.
    :return: Input headers and rows, including a private error marker for malformed rows.
    :raises OSError: If the CSV cannot be opened.
    :raises ValueError: If headers are missing, repeated, or conflict with result fields.
    """
    with path.open(newline='', encoding='utf-8-sig') as csv_file:
        reader = csv.DictReader(csv_file)
        fieldnames = reader.fieldnames
        if fieldnames is None:
            raise ValueError('input CSV is empty or has no header row')
        columns = list(fieldnames)
        if len(columns) != len(set(columns)):
            raise ValueError('input CSV contains duplicate column names')
        missing = [column for column in REQUIRED_COLUMNS if column not in columns]
        if missing:
            raise ValueError(f'input CSV is missing required columns: {", ".join(missing)}')
        reserved = [column for column in RESULT_COLUMNS if column in columns]
        if reserved:
            raise ValueError(f'input CSV uses reserved output columns: {", ".join(reserved)}')

        rows: list[dict[str, Any]] = []
        for row in reader:
            values = dict(row)
            if None in values:
                values['_input_error'] = 'row has more values than the header columns'
                values.pop(None, None)
            rows.append(values)
        return columns, rows


def _mac_key(mac: str) -> str:
    """Return a comparison key for a MAC without changing the value sent to the API.

    :param mac: Trimmed input MAC address.
    :return: Case-insensitive key with common MAC separators removed.
    """
    return mac.casefold().replace(':', '').replace('-', '').replace('.', '')


def _row_result(columns: list[str], row: dict[str, Any]) -> dict[str, str]:
    """Create a report row that preserves the input columns and adds blank outputs.

    :param columns: Original CSV headers.
    :param row: Parsed input row.
    :return: Report row with empty result fields.
    """
    result = {column: '' if row.get(column) is None else str(row.get(column, '')) for column in columns}
    result.update({column: '' for column in RESULT_COLUMNS})
    return result


def _resolve_owner(api: WebexSimpleApi, display_name: str) -> OwnerReference:
    """Find exactly one person or workspace with the requested display name.

    :param api: Authenticated Webex API client.
    :param display_name: Name to find, with case-insensitive exact comparison.
    :return: Unique owner reference.
    :raises ValueError: If the name is absent, ambiguous, or lacks an API identifier.
    :raises Exception: If a user or workspace lookup fails.
    """
    name_key = display_name.strip().casefold()
    matches: list[OwnerReference] = []
    for workspace in api.workspaces.list(display_name=display_name.strip()):
        if workspace.display_name and workspace.display_name.strip().casefold() == name_key:
            if workspace.workspace_id:
                matches.append(OwnerReference('workspace', workspace.workspace_id))
            else:
                raise ValueError(f'workspace "{display_name}" has no workspace ID')
    for person in api.people.list(display_name=display_name.strip(), calling_data=True):
        if person.display_name and person.display_name.strip().casefold() == name_key:
            if person.person_id:
                matches.append(OwnerReference('person', person.person_id))
            else:
                raise ValueError(f'user "{display_name}" has no person ID')

    if not matches:
        raise ValueError(f'no user or workspace exactly matches display name "{display_name}"')
    if len(matches) > 1:
        raise ValueError(f'display name "{display_name}" matches multiple users or workspaces')
    return matches[0]


def _supported_models(api: WebexSimpleApi) -> dict[str, SupportedDevice]:
    """Return supported third-party models keyed by their exact display names.

    :param api: Authenticated Webex API client.
    :return: Supported third-party devices keyed by ``display_name``.
    :raises Exception: If the supported-device catalog request fails.
    """
    response = api.telephony.supported_devices()
    return {
        device.display_name: device
        for device in (response.devices or [])
        if device.manufacturer == DeviceManufacturer.third_party
    }


def process_rows(
    api: WebexSimpleApi,
    columns: list[str],
    rows: list[dict[str, Any]],
    *,
    dry_run: bool,
) -> list[dict[str, str]]:
    """Validate and provision CSV rows sequentially, returning a complete report.

    :param api: Authenticated Webex API client.
    :param columns: Original CSV headers.
    :param rows: Parsed input rows.
    :param dry_run: If true, validate rows without creating devices.
    :return: Output rows in the same order as the input.
    :raises Exception: If the supported-device catalog cannot be loaded.
    """
    report = [_row_result(columns, row) for row in rows]
    row_errors: dict[int, str] = {}
    owners: dict[int, OwnerReference] = {}
    models: dict[int, str] = {}

    counts = Counter(
        _mac_key(str(row.get('mac_address', '')).strip()) for row in rows if str(row.get('mac_address', '')).strip()
    )
    duplicate_keys = {mac for mac, count in counts.items() if count > 1}
    model_catalog = _supported_models(api)
    owner_cache: dict[str, OwnerReference | Exception] = {}

    for index, row in enumerate(rows):
        if row.get('_input_error'):
            row_errors[index] = str(row['_input_error'])
            continue

        model_name = str(row.get('model') or '').strip()
        mac = str(row.get('mac_address') or '').strip()
        display_name = str(row.get('display_name') or '').strip()
        if not model_name:
            row_errors[index] = 'model is empty'
        elif model_name not in model_catalog:
            row_errors[index] = f'unsupported third-party device display name "{model_name}"'
        else:
            models[index] = model_catalog[model_name].model

        if not row_errors.get(index) and not mac:
            row_errors[index] = 'mac_address is empty'
        if not row_errors.get(index) and _mac_key(mac) in duplicate_keys:
            row_errors[index] = 'MAC address appears more than once in the input CSV'

        if not row_errors.get(index) and not display_name:
            row_errors[index] = 'display_name is empty'
        if not row_errors.get(index):
            cache_key = display_name.casefold()
            if cache_key not in owner_cache:
                try:
                    owner_cache[cache_key] = _resolve_owner(api, display_name)
                except Exception as error:
                    owner_cache[cache_key] = error
            owner_result = owner_cache[cache_key]
            if isinstance(owner_result, Exception):
                row_errors[index] = str(owner_result)
            else:
                owners[index] = owner_result

    # Validate MACs in bounded batches; retain each original value for device creation.
    eligible = [
        index
        for index, row in enumerate(rows)
        if index not in row_errors and _mac_key(str(row['mac_address']).strip()) not in duplicate_keys
    ]
    mac_errors: dict[int, str] = {}
    for offset in range(0, len(eligible), MAC_VALIDATION_BATCH_SIZE):
        batch_indices = eligible[offset : offset + MAC_VALIDATION_BATCH_SIZE]
        macs = [str(rows[index]['mac_address']).strip() for index in batch_indices]
        try:
            # The validation endpoint requires 12 hexadecimal characters without separators.
            api_macs = [mac.replace(':', '') for mac in macs]
            validation = api.telephony.devices.validate_macs(api_macs)
        except Exception as error:
            for index in batch_indices:
                mac_errors[index] = f'MAC validation failed: {error}'
            continue

        if validation.status != ValidationStatus.ok:
            status_by_mac = {_mac_key(item.mac): item for item in (validation.mac_status or [])}
            for index, mac in zip(batch_indices, macs, strict=True):
                status = status_by_mac.get(_mac_key(mac))
                if status is None:
                    mac_errors[index] = 'MAC validation response omitted this address'
                elif status.state != MACState.available:
                    description = status.message or status.state.value
                    mac_errors[index] = f'MAC address is not available: {description}'

    for index, row in enumerate(rows):
        if index in row_errors:
            report[index]['result'] = row_errors[index]
            continue
        if index in mac_errors:
            report[index]['result'] = mac_errors[index]
            continue

        if dry_run:
            report[index]['result'] = 'dry run: validation passed'
            continue

        owner = owners[index]
        mac = str(row['mac_address']).strip()
        try:
            created = api.devices.create_by_mac_address(
                mac=mac.replace(':', ''),
                workspace_id=owner.owner_id if owner.owner_type == 'workspace' else None,
                person_id=owner.owner_id if owner.owner_type == 'person' else None,
                model=models[index],
            )
        except Exception as error:
            report[index]['result'] = f'device creation failed: {error}'
            continue

        device_id = created.device_id if isinstance(created, Device) else None
        if not device_id:
            report[index]['result'] = 'device creation did not return a device ID; unable to verify device details'
            continue

        try:
            api.devices.details(device_id)
        except Exception as error:
            report[index]['result'] = f'device created, but details lookup failed: {error}'
            continue

        report[index]['result'] = 'ok'

    return report


def write_report(path: Path, columns: list[str], report: list[dict[str, str]]) -> None:
    """Write the CSV report with owner-only permissions.

    :param path: Output CSV path.
    :param columns: Original input columns.
    :param report: Processed report rows.
    :raises OSError: If the report cannot be created or written.
    """
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, 'O_NOFOLLOW', 0)
    file_descriptor = os.open(path, flags, 0o600)
    try:
        os.fchmod(file_descriptor, 0o600)
        with os.fdopen(file_descriptor, 'w', encoding='utf-8', newline='') as csv_file:
            file_descriptor = -1
            writer = csv.DictWriter(csv_file, fieldnames=[*columns, *RESULT_COLUMNS], extrasaction='ignore')
            writer.writeheader()
            writer.writerows(report)
    finally:
        if file_descriptor >= 0:
            os.close(file_descriptor)


def main() -> int:
    """Parse command-line options and run the provisioning workflow.

    :return: Process exit status, zero when processing and report writing complete.
    """
    parser = argparse.ArgumentParser(description='Provision third-party Poly devices from a CSV file.')
    parser.add_argument('input', type=Path, help='CSV with model, mac_address, and display_name columns')
    parser.add_argument('--output', type=Path, help='result CSV path (default: <input-name>_results.csv)')
    parser.add_argument('--token', help='Webex access token; can also use WEBEX_ACCESS_TOKEN')
    parser.add_argument('--dry-run', action='store_true', help='validate rows without creating devices')
    parser.add_argument('--log-file', type=Path, help='log API requests; use a .har extension for HAR format')
    args = parser.parse_args()

    input_path = args.input
    output_path = args.output or input_path.with_name(f'{input_path.stem}_results.csv')
    try:
        if input_path.resolve() == output_path.resolve():
            raise ValueError('output path must differ from input path')
        columns, rows = read_input(input_path)
    except (OSError, ValueError) as error:
        print(f'input error: {error}', file=sys.stderr)
        return 2

    load_dotenv(Path(__file__).with_suffix('.env'), override=True)
    try:
        tokens = get_tokens(args.token)
        if tokens is None:
            raise ValueError(
                f'provide --token, WEBEX_ACCESS_TOKEN, or service app credentials ({", ".join(SERVICE_APP_ENVS)})'
            )
        with WebexSimpleApi(tokens=tokens) as api:
            with setup_request_logging(api, args.log_file):
                report = process_rows(api, columns, rows, dry_run=args.dry_run)
    except Exception as error:
        report = [_row_result(columns, row) for row in rows]
        for row in report:
            row['result'] = f'could not start provisioning: {error}'

    try:
        write_report(output_path, columns, report)
    except OSError as error:
        print(f'failed to write report "{output_path}": {error}', file=sys.stderr)
        return 1

    failures = sum(row['result'] != 'ok' and not row['result'].startswith('dry run:') for row in report)
    print(f'wrote {len(report)} row(s) to {output_path}; {failures} row(s) failed')
    return 1 if failures else 0


if __name__ == '__main__':
    raise SystemExit(main())
