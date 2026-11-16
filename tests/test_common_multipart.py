"""Tests for the shared multipart upload helper."""

import builtins
from io import BytesIO
from pathlib import Path
from typing import BinaryIO

import pytest
from requests_toolbelt import MultipartEncoder

from wxc_sdk.base import _multipart_upload


def _track_opened_files(monkeypatch: pytest.MonkeyPatch) -> list[BinaryIO]:
    """Track binary streams opened through ``builtins.open``.

    :param monkeypatch: Pytest fixture for temporarily replacing ``open``.
    :return: Streams opened while the replacement is active.
    """
    opened_files: list[BinaryIO] = []
    original_open = builtins.open

    def tracking_open(*args, **kwargs) -> BinaryIO:
        """Open a file and retain its handle for ownership assertions.

        :param args: Positional arguments forwarded to the original ``open``.
        :param kwargs: Keyword arguments forwarded to the original ``open``.
        :return: The opened binary stream.
        """
        stream = original_open(*args, **kwargs)
        if 'b' in kwargs.get('mode', args[1] if len(args) > 1 else 'r'):
            opened_files.append(stream)
        return stream  # type: ignore[no-any-return]

    monkeypatch.setattr(builtins, 'open', tracking_open)
    return opened_files


def test_multipart_upload_infers_path_metadata_and_closes_owned_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Build request kwargs from a path and close the stream after the context.

    :param tmp_path: Pytest-provided temporary directory.
    :param monkeypatch: Pytest fixture used to track the opened file.
    :return: None.
    """
    file_path = tmp_path / 'greeting.wav'
    file_path.write_bytes(b'wav-content')
    opened_files = _track_opened_files(monkeypatch)
    params = {'orgId': 'example-org'}
    extra_fields = {'name': 'Greeting'}

    with _multipart_upload(
        file_path,
        fields=extra_fields,
        params=params,
        encoder_factory=MultipartEncoder,
    ) as request_kwargs:
        assert set(request_kwargs) == {'data', 'headers', 'params'}
        assert request_kwargs['params'] is params
        assert request_kwargs['headers']['Content-Type'] == request_kwargs['data'].content_type
        assert request_kwargs['data'].content_type.startswith('multipart/form-data; boundary=')
        body = request_kwargs['data'].to_string()
        assert b'name="file"; filename="greeting.wav"' in body
        assert b'Content-Type: audio/x-wav' in body
        assert b'name="name"' in body
        assert b'Greeting' in body

    assert extra_fields == {'name': 'Greeting'}
    assert len(opened_files) == 1
    assert opened_files[0].closed


def test_multipart_upload_infers_named_stream_and_leaves_it_open(tmp_path: Path) -> None:
    """Infer multipart metadata from a caller-owned named stream without closing it.

    :param tmp_path: Pytest-provided temporary directory.
    :return: None.
    """
    file_path = tmp_path / 'document.txt'
    file_path.write_bytes(b'document-content')
    stream = file_path.open('rb')
    try:
        with _multipart_upload(stream, encoder_factory=MultipartEncoder) as request_kwargs:
            body = request_kwargs['data'].to_string()
            assert b'name="file"; filename="document.txt"' in body
            assert b'Content-Type: text/plain' in body
        assert not stream.closed
    finally:
        stream.close()


def test_multipart_upload_uses_explicit_metadata_and_passes_fields_through() -> None:
    """Use explicit filename and MIME type for an unnamed caller-owned stream.

    :return: None.
    """
    stream = BytesIO(b'custom-content')
    params = {'orgId': 'example-org'}
    additional_fields = {'enabled': 'true'}
    try:
        with _multipart_upload(
            stream,
            filename='custom.upload',
            content_type='application/x-example',
            field_name='upload',
            fields=additional_fields,
            params=params,
            encoder_factory=MultipartEncoder,
        ) as request_kwargs:
            body = request_kwargs['data'].to_string()
            assert b'name="upload"; filename="custom.upload"' in body
            assert b'Content-Type: application/x-example' in body
            assert b'name="enabled"' in body
            assert b'true' in body
            assert request_kwargs['params'] is params
        assert not stream.closed
    finally:
        stream.close()


def test_multipart_upload_raises_for_unnamed_stream() -> None:
    """Reject an unnamed stream when no explicit multipart filename is given.

    :return: None.
    :raises ValueError: The stream has no inferable or explicit filename.
    """
    with pytest.raises(ValueError, match='filename is required'):
        with _multipart_upload(
            BytesIO(b'content'),
            content_type='text/plain',
            encoder_factory=MultipartEncoder,
        ):
            pass


def test_multipart_upload_closes_path_when_mime_inference_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Close an owned file if MIME type inference fails before yielding.

    :param tmp_path: Pytest-provided temporary directory.
    :param monkeypatch: Pytest fixture used to track the opened file.
    :return: None.
    :raises ValueError: The file extension has no known MIME type.
    """
    file_path = tmp_path / 'unknown.not-a-known-mime-extension-codex'
    file_path.write_bytes(b'content')
    opened_files = _track_opened_files(monkeypatch)

    with pytest.raises(ValueError, match='Could not determine content type'):
        with _multipart_upload(file_path, encoder_factory=MultipartEncoder):
            pass

    assert len(opened_files) == 1
    assert opened_files[0].closed


def test_multipart_upload_rejects_file_field_collision_and_closes_path(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reject a duplicate file field and close the path stream on setup failure.

    :param tmp_path: Pytest-provided temporary directory.
    :param monkeypatch: Pytest fixture used to track the opened file.
    :return: None.
    :raises ValueError: Additional fields attempt to replace the file field.
    """
    file_path = tmp_path / 'upload.txt'
    file_path.write_bytes(b'content')
    opened_files = _track_opened_files(monkeypatch)

    with pytest.raises(ValueError, match='cannot replace the file field'):
        with _multipart_upload(
            file_path,
            content_type='text/plain',
            fields={'file': 'replacement'},
            encoder_factory=MultipartEncoder,
        ):
            pass

    assert len(opened_files) == 1
    assert opened_files[0].closed


def test_multipart_upload_closes_path_when_context_body_raises(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Close an owned file when the request call inside the context fails.

    :param tmp_path: Pytest-provided temporary directory.
    :param monkeypatch: Pytest fixture used to track the opened file.
    :return: None.
    :raises RuntimeError: Simulated failure from the request call.
    """
    file_path = tmp_path / 'upload.txt'
    file_path.write_bytes(b'content')
    opened_files = _track_opened_files(monkeypatch)

    with pytest.raises(RuntimeError, match='request failed'):
        with _multipart_upload(file_path, encoder_factory=MultipartEncoder):
            raise RuntimeError('request failed')

    assert len(opened_files) == 1
    assert opened_files[0].closed
