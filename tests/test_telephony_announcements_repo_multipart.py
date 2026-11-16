"""Offline tests for announcement upload request construction."""

from io import BytesIO
from unittest.mock import Mock

from requests_toolbelt import MultipartEncoder

from wxc_sdk.telephony.announcements_repo import AnnouncementsRepositoryApi


def _api() -> tuple[AnnouncementsRepositoryApi, Mock]:
    """Create an announcement API backed by a mocked REST session."""
    session = Mock()
    session.ep.side_effect = lambda path: f'/v1/{path}'
    return AnnouncementsRepositoryApi(session=session), session


def test_upload_announcement_posts_multipart_path_with_fields_and_params(tmp_path):
    """Upload a path as multipart data and preserve form fields and query parameters."""
    file_path = tmp_path / 'greeting.wav'
    file_path.write_bytes(b'wave data')
    api, session = _api()
    session.rest_post.return_value = {'id': 'announcement-id'}

    result = api.upload_announcement(
        name='Greeting',
        file=str(file_path),
        is_text_to_speech=True,
        location_id='location-id',
        org_id='org-id',
    )

    assert result == 'announcement-id'
    args, kwargs = session.rest_post.call_args
    assert args == ('/v1/telephony/config/locations/location-id/announcements',)
    assert kwargs['params'] == {'orgId': 'org-id'}
    assert isinstance(kwargs['data'], MultipartEncoder)
    assert kwargs['headers']['Content-Type'] == kwargs['data'].content_type
    fields = dict(kwargs['data'].fields)
    assert fields['name'] == 'Greeting'
    assert fields['isTextToSpeech'] == 'true'
    assert fields['file'][0] == 'greeting.wav'
    assert fields['file'][2] == 'audio/wav'
    assert fields['file'][1].closed


def test_modify_puts_multipart_stream_and_leaves_stream_open():
    """Modify an announcement from a caller-owned stream without closing it."""
    stream = BytesIO(b'wave data')
    api, session = _api()

    api.modify(
        announcement_id='announcement-id',
        name='Renamed',
        file=stream,
        upload_as='custom.wav',
        org_id='org-id',
    )

    args, kwargs = session.rest_put.call_args
    assert args == ('/v1/telephony/config/announcements/announcement-id',)
    assert kwargs['params'] == {'orgId': 'org-id'}
    assert isinstance(kwargs['data'], MultipartEncoder)
    fields = dict(kwargs['data'].fields)
    assert fields['name'] == 'Renamed'
    assert fields['file'][0] == 'custom.wav'
    assert fields['file'][2] == 'audio/wav'
    assert not stream.closed


def test_upload_announcement_posts_json_for_file_uri(tmp_path):
    """Create an announcement from a file URI using a JSON request."""
    file_path = tmp_path / 'remote.wav'
    api, session = _api()
    session.rest_post.return_value = {'id': 'announcement-id'}

    result = api.upload_announcement(
        name='Remote',
        file_uri='kms://file-uri',
        file=str(file_path),
        is_text_to_speech=False,
        org_id='org-id',
    )

    assert result == 'announcement-id'
    args, kwargs = session.rest_post.call_args
    assert args == ('/v1/telephony/config/announcements',)
    assert kwargs['json'] == {
        'name': 'Remote',
        'fileUri': 'kms://file-uri',
        'fileName': 'remote.wav',
        'isTextToSpeech': 'false',
    }
    assert kwargs['headers'] == {'Content-Type': 'application/json'}
    assert kwargs['params'] == {'orgId': 'org-id'}
    assert 'data' not in kwargs


def test_modify_puts_json_for_file_uri_with_explicit_stream_filename():
    """Update an announcement from a file URI without consuming the provided stream."""
    stream = BytesIO(b'ignored for file URI')
    api, session = _api()

    api.modify(
        announcement_id='announcement-id',
        name='Remote',
        file_uri='kms://file-uri',
        file=stream,
        upload_as='remote.wav',
        is_text_to_speech=True,
        location_id='location-id',
    )

    args, kwargs = session.rest_put.call_args
    assert args == ('/v1/telephony/config/locations/location-id/announcements/announcement-id',)
    assert kwargs['json'] == {
        'name': 'Remote',
        'fileUri': 'kms://file-uri',
        'fileName': 'remote.wav',
        'isTextToSpeech': 'true',
    }
    assert kwargs['headers'] == {'Content-Type': 'application/json'}
    assert kwargs['params'] is None
    assert 'data' not in kwargs
    assert not stream.closed


def test_file_uri_requires_filename_for_stream():
    """Reject a file URI request when no file name can be sent."""
    api, session = _api()

    try:
        api.upload_announcement(name='Remote', file_uri='kms://file-uri', file=BytesIO(b'ignored'))
    except ValueError as error:
        assert str(error) == 'upload_as is required'
    else:
        raise AssertionError('Expected missing upload_as to be rejected')

    session.rest_post.assert_not_called()
