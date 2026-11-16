import base64
import logging
import os
import re
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from datetime import datetime
from mimetypes import guess_type

# noinspection protected-member
from os import PathLike, fspath
from os.path import basename
from typing import Annotated, Any, BinaryIO, Optional, Self, TypeVar

from aenum import Enum, extend_enum
from dateutil import tz
from pydantic import BaseModel, BeforeValidator, ConfigDict, ValidationError

__all__ = [
    'StrOrDict',
    'webex_id_to_uuid',
    'to_camel',
    'ApiModel',
    'ApiModelType',
    'CodeAndReason',
    'ApiModelWithErrors',
    'plus1',
    'dt_iso_str',
    'SafeEnum',
    'enum_str',
    'RETRY_429_MAX_WAIT',
    'E164Number',
]

StrOrDict = str | dict[str, Any]

log = logging.getLogger(__name__)

# maximum wait time for 429 retries
RETRY_429_MAX_WAIT = 60


@contextmanager
def _multipart_upload(
    file: str | PathLike[str] | BinaryIO,
    *,
    filename: Optional[str] = None,
    content_type: Optional[str] = None,
    field_name: str = 'file',
    fields: Optional[Mapping[str, Any]] = None,
    params: Optional[Mapping[str, Any]] = None,
    encoder_factory: Callable[[dict[str, Any]], Any],
) -> Iterator[dict[str, Any]]:
    """Prepare multipart request arguments and manage the uploaded file's lifetime.

    The context manager builds a multipart encoder for one file part and any additional form
    fields. Its yielded keyword arguments can be passed directly
    to a request method such as ``post`` or ``put``. Keep the request inside the ``with`` block:
    the encoder reads the stream as the request is sent, and a path-backed stream is closed
    as soon as the block exits. A caller-provided stream is never closed by this helper.

    The multipart filename is the explicit ``filename`` when provided. Otherwise, it is the
    basename of a path input or the basename of the stream's ``name`` attribute. MIME type
    inference uses that resolved multipart filename. An explicit ``content_type`` takes
    precedence and avoids inference, which is useful when an endpoint requires a specific
    MIME type for a file extension that may map differently on the local system.

    Additional ``fields`` are copied into the multipart form without converting their values.
    They may not contain ``field_name``, since that would replace the uploaded file part.
    ``params`` are returned unchanged for use as the request's query parameters.
    ``encoder_factory`` constructs the multipart body and must match the HTTP client that will
    consume it. Synchronous methods should pass ``requests_toolbelt.MultipartEncoder``;
    asynchronous methods should pass ``wxc_sdk.as_mpe.MultipartEncoder``.

    Example::

        from requests_toolbelt import MultipartEncoder

        with _multipart_upload(
            file_path,
            content_type='audio/wav',
            fields={'name': 'Greeting'},
            params={'orgId': org_id},
            encoder_factory=MultipartEncoder,
        ) as request_kwargs:
            response = self.post(url, **request_kwargs)

    :param file: Path to the file or caller-owned binary stream to upload.
    :type file: str | os.PathLike[str] | typing.BinaryIO
    :param filename: Optional name to send in the multipart file part. If omitted, infer it
        from the path or the stream's ``name`` attribute.
    :type filename: str | None
    :param content_type: Optional MIME type override. If omitted, infer the type from the
        resolved multipart filename.
    :type content_type: str | None
    :param field_name: Name of the multipart field carrying the file; defaults to ``file``.
    :type field_name: str
    :param fields: Additional multipart fields. Their values are passed to the encoder as-is.
    :type fields: collections.abc.Mapping[str, typing.Any] | None
    :param params: Query parameters to include in the request call.
    :type params: collections.abc.Mapping[str, typing.Any] | None
    :param encoder_factory: Callable that builds a multipart encoder from the field mapping.
    :type encoder_factory: collections.abc.Callable[[dict[str, typing.Any]], typing.Any]
    :yield: Request keyword arguments containing the multipart ``data``, its ``Content-Type``
        ``headers``, and the query ``params``.
    :yields: dict[str, typing.Any]
    :raises ValueError: If no filename can be determined, MIME inference fails, or an
        additional field conflicts with ``field_name``.
    :raises OSError: If opening a path input fails.
    :side effect: Opens path inputs in binary mode and closes them when the context exits;
        caller-provided streams remain open.
    """
    # Only close streams created here; ownership of caller-provided streams stays with them.
    is_path = isinstance(file, (str, PathLike))
    stream = open(fspath(file), 'rb') if is_path else file  # type: ignore[arg-type]
    try:
        resolved_filename = filename
        if resolved_filename is None:
            source_name = fspath(file) if is_path else getattr(stream, 'name', None)  # type: ignore[arg-type]
            if isinstance(source_name, (str, PathLike)):
                resolved_filename = basename(fspath(source_name))
        if not resolved_filename:
            raise ValueError('A filename is required when it cannot be inferred from the input')

        resolved_content_type = content_type
        if resolved_content_type is None:
            # Infer against the filename sent to the server, including an explicit override.
            resolved_content_type, _ = guess_type(resolved_filename)
        if resolved_content_type is None:
            raise ValueError(f'Could not determine content type for {resolved_filename!r}')

        # Copy fields so building the request never mutates a mapping owned by the caller.
        multipart_fields = dict(fields or {})
        if field_name in multipart_fields:
            # A duplicate key would silently replace the file part in the encoder's mapping.
            raise ValueError(f'Additional multipart fields cannot replace the file field {field_name!r}')
        multipart_fields[field_name] = (resolved_filename, stream, resolved_content_type)

        encoder = encoder_factory(multipart_fields)
        # MultipartEncoder reads the stream lazily, so the caller must send the request in this context.
        yield {
            'data': encoder,
            'headers': {'Content-Type': encoder.content_type},
            'params': params,
        }
    finally:
        if is_path:
            # noinspection unresolved-references
            stream.close()


class SafeEnum(Enum):  # type: ignore[misc]
    """
    A replacement for the standard Enum class which allows dynamic enhancements of enums
    """

    if os.getenv('API_MODEL_ALLOW_EXTRA', 'allow') != 'allow':
        # don't allow dynamic extension of enum
        # noinspection PyUnusedLocal
        @classmethod
        def _missing_(cls, value: Any) -> None:
            return None
    else:
        # ... while during normal execution simply dynamically enhance the enum
        @classmethod
        def _missing_(cls, value: Any) -> Any:
            log.warning(f'auto enhancing Enum {cls.__name__}, new value: {value}')
            return extend_enum(cls, value, value)


def enum_str(enum_or_str: Enum | str) -> str:
    """
    return str value of enum or string

    :param enum_or_str: value to be converted to string
    :type enum_or_str: Union[Enum, str]
    :return: str representation
    """
    # try to treat as enum
    try:
        return enum_or_str.value  # type: ignore[no-any-return]
    except AttributeError:
        pass
    # .. and if that fails we assume that we got a string and return just that
    return enum_or_str


def webex_id_to_uuid(webex_id: Optional[str]) -> Optional[str]:
    """
    Convert a webex id as used by the public APIs to a UUID

    :param webex_id: base 64 encoded id as used by public APIs
    :type webex_id: str
    :return: ID in uuid format
    """
    return webex_id and base64.b64decode(f'{webex_id}==').decode().split('/')[-1]


def to_camel(s: str) -> str:
    """
    Convert snake case variable name to camel case
    log_id -> logId

    :param s: snake case variable name
    :return: Camel case name
    """
    return ''.join(w.title() if i else w for i, w in enumerate(s.split('_')))


API_MODEL_ALLOW_EXTRA = os.getenv('API_MODEL_ALLOW_EXTRA', 'allow')


class ApiModel(BaseModel):
    """
    Base for all models used by the APIs
    """

    model_config = ConfigDict(
        alias_generator=to_camel,  # alias is camelcase version of attribute name
        populate_by_name=True,
        # set to 'allow' by default. Can be overridden by setting environment variable API_MODEL_ALLOW_EXTRA
        extra=API_MODEL_ALLOW_EXTRA,  # type: ignore[typeddict-item]
        # store values instead of enum types
        use_enum_values=True,
    )

    def model_dump_json(self, exclude_none: bool = True, by_alias: bool = True, **kwargs: Any) -> str:  # type: ignore[override]
        return super().model_dump_json(exclude_none=exclude_none, by_alias=by_alias, **kwargs)

    @classmethod
    def model_validate(cls, obj: Any, **kwargs: Any) -> Self:
        try:
            r = super().model_validate(obj, **kwargs)
        except ValidationError as e:
            raise e
        return r


ApiModelType = TypeVar('ApiModelType', bound='ApiModel')


class CodeAndReason(ApiModel):
    code: str
    reason: str


class ApiModelWithErrors(ApiModel):
    errors: Optional[dict[str, CodeAndReason]] = None


def plus1(v: Optional[str]) -> Optional[str]:
    """
    Convert 10D number to +E.164. Can be used as validator
    :param v:
    :return:
    """
    return v and len(v) == 10 and v[0] != '+' and f'+1{v}' or v


def e164(v: str) -> str:
    if not isinstance(v, str):
        return v
    # remove everything other than "+" or digits
    v, _ = re.subn(r'[^+\d]+', '', v)
    if len(v) == 10 and v[0] != '+':
        # convert 10D to +1<10D>
        v = f'+1{v}' or v
    return v


# +E.164 string: all unwanted characters are removed and 10D converted to +1-10D
E164Number = Annotated[str, BeforeValidator(e164)]


def dt_iso_str(dt: datetime, with_msec: bool = True) -> str:
    """
    ISO format datetime as used by Webex API (no time zone, milliseconds)

    :param dt:
    :param with_msec:
    :return:
    """
    dt = dt.astimezone(tz.tzutc())
    dt = dt.replace(tzinfo=None)
    r = f'{dt.isoformat(timespec="milliseconds")}Z'
    if not with_msec:
        r = r[:-5] + 'Z'
    return r
