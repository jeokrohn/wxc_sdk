import keyword
import logging
import re
from collections import Counter
from collections.abc import Callable, Generator, Iterable
from dataclasses import dataclass, field
from io import StringIO
from itertools import chain
from os.path import commonprefix
from re import sub, subn
from typing import Any, Optional
from urllib.parse import urljoin

import dateutil.parser
from pydantic import TypeAdapter

from apib.apib import ApibEnum
from apib.apib.classes import ApibApi
from apib.tools import (
    break_line,
    escape_for_docstring,
    lines_for_docstring,
    remove_div,
    remove_html_comments,
    simple_python_type,
    snake_case,
    words_to_camel,
)
from wxc_sdk.base import ApiModel, to_camel

__all__ = ['PythonClass', 'Attribute', 'Endpoint', 'Parameter', 'PythonAPI']

log = logging.getLogger(__name__)

# add description to class sources?
CLASSES_WITH_DESCRIPTION = False

# some Python names are not allowed as parameter names
RESERVED_PARAM_NAMES = {'from', 'to', 'max', 'format', 'global', 'none', 'in'}

CLASS_TEMPLATE = """
class {class_name}{baseclass}:
{desc}{attributes}
"""

DESC_TEMPLATE = '''    """
{docstring}
    """
'''


def _ordered_class_references(referenced_class: Optional[str], referenced_classes: tuple[str, ...]) -> tuple[str, ...]:
    """
    Return class references in stable order without duplicates.

    :param referenced_class: Legacy primary class reference.
    :type referenced_class: Optional[str]
    :param referenced_classes: Complete ordered class-reference collection.
    :type referenced_classes: tuple[str, ...]
    :return: Ordered unique references, including the primary reference when present.
    :rtype: tuple[str, ...]
    """
    references = chain((referenced_class,) if referenced_class else (), referenced_classes)
    return tuple(dict.fromkeys(references))


def _replace_class_reference(
    *,
    python_type: str,
    referenced_class: Optional[str],
    referenced_classes: tuple[str, ...],
    old_reference: str,
    replacement_type: str,
    replacement_references: tuple[str, ...],
) -> tuple[str, Optional[str], tuple[str, ...]]:
    """
    Replace one class reference in a generated Python type.

    :param python_type: Python type expression containing the old reference.
    :type python_type: str
    :param referenced_class: Legacy primary class reference.
    :type referenced_class: Optional[str]
    :param referenced_classes: Complete ordered class-reference collection.
    :type referenced_classes: tuple[str, ...]
    :param old_reference: Reference to replace.
    :type old_reference: str
    :param replacement_type: Python type expression replacing the old reference.
    :type replacement_type: str
    :param replacement_references: Class references required by the replacement type.
    :type replacement_references: tuple[str, ...]
    :return: Updated Python type, primary reference, and ordered references.
    :rtype: tuple[str, Optional[str], tuple[str, ...]]
    """
    updated_references: list[str] = []
    for reference in _ordered_class_references(referenced_class, referenced_classes):
        if reference == old_reference:
            updated_references.extend(replacement_references)
        else:
            updated_references.append(reference)
    ordered_references = tuple(dict.fromkeys(updated_references))
    primary_reference = referenced_class
    if referenced_class == old_reference:
        primary_reference = replacement_references[0] if replacement_references else None
    return (
        python_type.replace(old_reference, replacement_type),
        primary_reference,
        ordered_references,
    )


@dataclass
class Parameter:
    """
    Generated endpoint parameter and its Python type metadata.

    ``referenced_class`` remains the legacy primary reference. ``referenced_classes``
    carries every generated class needed by compound types such as ``Union``.
    """

    name: str
    python_type: str
    referenced_class: Optional[str]
    docstring: str
    sample: Any
    optional: bool
    # true -> parameter is parameter in URL
    url_parameter: bool = field(default=False)
    registry: 'PythonClassRegistry' = field(default=None)
    referenced_classes: tuple[str, ...] = field(default_factory=tuple)
    python_name_override: Optional[str] = field(default=None, repr=False)

    @property
    def class_references(self) -> tuple[str, ...]:
        """
        Return every generated class referenced by this parameter.

        :return: Ordered unique class references.
        :rtype: tuple[str, ...]
        """
        return _ordered_class_references(self.referenced_class, self.referenced_classes)

    def replace_class_reference(
        self, old_reference: str, replacement_type: str, replacement_references: tuple[str, ...]
    ) -> None:
        """
        Replace a class reference in this parameter's type metadata.

        :param old_reference: Reference to replace.
        :type old_reference: str
        :param replacement_type: Python type expression replacing the old reference.
        :type replacement_type: str
        :param replacement_references: Class references required by the replacement type.
        :type replacement_references: tuple[str, ...]
        :return: None.
        """
        self.python_type, self.referenced_class, self.referenced_classes = _replace_class_reference(
            python_type=self.python_type,
            referenced_class=self.referenced_class,
            referenced_classes=self.referenced_classes,
            old_reference=old_reference,
            replacement_type=replacement_type,
            replacement_references=replacement_references,
        )

    @property
    def python_name(self) -> str:
        """Return a Python-compatible endpoint argument name.

        :return: Snake-case name with reserved words and keywords suffixed by an underscore,
            unless a collision-specific override is present.
        :rtype: str
        """
        python_name = self.python_name_override or snake_case(self.name)
        if keyword.iskeyword(python_name) or python_name in RESERVED_PARAM_NAMES:
            return f'{python_name}_'
        return python_name

    @property
    def is_enum(self) -> bool:
        """
        Is the parameter an enum?
        Parameter is an enum if the class type is an enum class
        """
        if not self.referenced_class or self.referenced_class != self.python_type:
            return False
        python_class = self.registry.get(self.python_type)
        return python_class.is_enum

    def source_for_arg_list(self, class_names: set[str]) -> str:
        """
        representation of parameter in argument list in def

        :param class_names: set of names of referenced classes
        """
        python_type = self.python_type
        if python_type == 'datetime':
            python_type = 'Union[str, datetime]'
        arg = f'{self.python_name}:&{python_type}'
        if self.optional:
            arg = f'{arg}&=&None'
        class_names.update(self.class_references)
        return arg

    # noinspection PyUnresolvedReferences
    def source_for_docstring(self) -> Generator[str, None, None]:
        """
        Lines for docstring something like:
            :param person_id: List authorizations for this user id.
            :type person_id: str
        """
        source = StringIO()
        # param lines:
        ' * 1st line has ":param <xyc>: '
        ' * following lines just have docstring lines'
        yield from lines_for_docstring(
            docstring=escape_for_docstring(self.docstring) or '-',
            text_prefix_for_1st_line=f':param {self.python_name}: ',
            indent=4,
            indent_first_line=0,
            width=112,
        )
        # for datetime: str or datetime
        python_type = self.python_type
        if python_type == 'datetime':
            python_type = 'Union[str, datetime]'
        yield f':type {self.python_name}: {python_type}'

    def source_for_param_init(self) -> Iterable[str]:
        """
        Python code for initialization of 'param' variable
        """
        lines = []
        # something like
        #   params['<name>'] = <python_name>
        # for datetime and bool some special treatment is required
        if self.python_type == 'bool':
            # str(<python
            python_val = f'str({self.python_name}).lower()'
        elif self.python_type == 'list[str]':
            python_val = f"','.join({self.python_name})"
        elif self.is_enum:
            # body['{name}'] = enum_str({python_name})
            python_val = f'enum_str({self.python_name})'
        else:
            if self.python_type == 'datetime':
                # datetime parameters in URLs are something like:
                #   2018-01-01T13:12:11.789Z
                lines.append(f"""if isinstance({self.python_name}, str):""")
                lines.append(f"""    {self.python_name} = isoparse({self.python_name})""")
                lines.append(f"""{self.python_name} = dt_iso_str({self.python_name})""")
            python_val = f'{self.python_name}'
        lines.append(f"params['{self.name}'] = {python_val}")
        if self.optional:
            lines = chain([f'if {self.python_name} is not None:'], (f'    {l}' for l in lines))
        return lines

    def source_for_body_init(self) -> Generator[str, None, None]:
        """
        Python code for body init
        """
        if self.optional:
            yield f'if {self.python_name} is not None:'
            indent = ' ' * 4
        else:
            indent = ''
        # most simple form:
        if not self.class_references:
            # most simple form
            # body['{name}'] = {python_name}
            yield f"{indent}body['{self.name}'] = {self.python_name}"
            return
        if self.is_enum:
            # body['{name}'] = enum_str({python_name})
            yield f"{indent}body['{self.name}'] = enum_str({self.python_name})"
            return
        if self.python_type == self.referenced_class:
            # body['{name}'] = {python_name}.model_dump(mode='json', by_alias=True, exclude_none=True)
            yield (
                f"{indent}body['{self.name}'] = {self.python_name}.model_dump(mode='json', "
                f'by_alias=True, exclude_none=True)'
            )
            return
        yield (
            f"{indent}body['{self.name}'] = TypeAdapter({self.python_type}).dump_python({self.python_name}, "
            f"mode='json', by_alias=True, exclude_none=True)"
        )

    def source_for_multipart_field_init(self) -> Generator[str, None, None]:
        """Yield code that adds this value unchanged to a multipart fields mapping.

        :return: Generated assignment, guarded by a non-``None`` check when optional.
        :rtype: Generator[str, None, None]
        """
        if self.optional:
            yield f'if {self.python_name} is not None:'
            yield f"    fields['{self.name}'] = {self.python_name}"
        else:
            yield f"fields['{self.name}'] = {self.python_name}"


class SourceIO(StringIO):
    def __init__(self):
        self.prefix = ' ' * 8
        super().__init__()

    def print(self, l: str = None):
        if l:
            print(f'{self.prefix}{l}', file=self)
        else:
            print(file=self)


@dataclass
class Endpoint:
    """
    Generated API endpoint and its request/response type metadata.

    ``result_referenced_class`` remains the legacy primary response reference.
    ``result_referenced_classes`` carries every class needed by compound result types.
    ``request_media_type`` and ``body_is_raw`` preserve request serialization choices
    made while resolving the OpenAPI operation. Multipart endpoints also retain the file
    field name and its declared part content type for source generation.
    """

    # python name for the method
    name: str
    # title for docstring
    title: str
    # text for docstring
    docstring: str = field(repr=False)
    # HTTP method
    method: str = field(default=None)
    # the host. Something like 'https://webexapis.com/v1/'
    host: str = field(default=None)
    # the url. Something like 'people/{personId}/features/bargeIn'
    url: str = field(default=None)
    # list of parameters, each can be a URL parameter or a query parameter
    href_parameter: list[Parameter] = field(default_factory=list, repr=False)
    # class name for body content if present ...
    body_class_name: str = field(default=None, repr=False)
    # ... or list of parameters to be sent in the body
    body_parameter: list[Parameter] = field(default_factory=list, repr=False)
    # when body_class_name is set: the set of field names (OAS/camelCase names) to include in model_dump
    # None means include all fields
    body_class_include: Optional[set[str]] = field(default=None, repr=False)
    # name of the instance method to call on the body model to get the request body dict
    # 'post' for POST endpoints, 'put' for PUT endpoints
    body_method_name: str = field(default='post', repr=False)
    # how the body is presented to callers:
    #   'args'   – individual keyword arguments only (body_class_name is ignored)
    #   'model'  – single model-instance parameter (body_parameter is ignored)
    #   'hybrid' – optional model instance + individual kwargs; model takes priority if supplied
    body_style: str = field(default='args', repr=False)
    # selected request content type for JSON or multipart serialization
    request_media_type: Optional[str] = field(default=None, repr=False)
    # OAS field name and part media type for multipart file uploads
    multipart_file_field: Optional[str] = field(default=None, repr=False)
    multipart_file_content_type: Optional[str] = field(default=None, repr=False)
    # true when body_parameter contains one complete scalar, array, or free-form request value
    body_is_raw: bool = field(default=False, repr=False)
    # python type for result
    result: str = field(default=None, repr=False)
    # references class if python result type is a class or references a class, e.g. list[SomeObject]
    result_referenced_class: str = field(default=None, repr=False)
    # example response body
    response_body: str = field(default=None)
    registry: 'PythonClassRegistry' = field(default=None, repr=False)
    result_referenced_classes: tuple[str, ...] = field(default_factory=tuple, repr=False)

    @property
    def result_class_references(self) -> tuple[str, ...]:
        """
        Return every generated class referenced by the endpoint result.

        :return: Ordered unique result class references.
        :rtype: tuple[str, ...]
        """
        return _ordered_class_references(self.result_referenced_class, self.result_referenced_classes)

    def replace_result_class_reference(
        self, old_reference: str, replacement_type: str, replacement_references: tuple[str, ...]
    ) -> None:
        """
        Replace a class reference in the endpoint result type metadata.

        :param old_reference: Reference to replace.
        :type old_reference: str
        :param replacement_type: Python type expression replacing the old reference.
        :type replacement_type: str
        :param replacement_references: Class references required by the replacement type.
        :type replacement_references: tuple[str, ...]
        :return: None.
        """
        self.result, self.result_referenced_class, self.result_referenced_classes = _replace_class_reference(
            python_type=self.result,
            referenced_class=self.result_referenced_class,
            referenced_classes=self.result_referenced_classes,
            old_reference=old_reference,
            replacement_type=replacement_type,
            replacement_references=replacement_references,
        )

    @property
    def full_url(self) -> str:
        return urljoin(self.host, self.url)

    @property
    def paginated(self) -> Optional['Attribute']:
        """
        determine whether the method requires pagination. Returns body list attribute or None

        requires pagination if:
          * 1st attribute returned is an array of something
          * has "max" query parameters
        """
        pag_parameters = {'max'}
        pagination_parameters = set(p.name for p in self.href_parameter if p.name in pag_parameters)
        if pagination_parameters != pag_parameters:
            return None
        if self.result_referenced_class and self.result == self.result_referenced_class:
            # paginated methods have something like 'EnterpriseListResponse' as result
            result_class = self.registry.get(self.result_referenced_class)
            # 1st attribute should be a list
            result_attribute = result_class.attributes[0]
            if result_attribute.python_type.startswith('list['):
                return result_attribute
            log.warning(f'endpoint "{self.name}" has "max" parameter, but 1st result attribute is not a list')
        return None

    @property
    def returns_list(self) -> Optional[str]:
        """
        if endpoint is a 'list' endpoint return the base datatype of the list
        """
        if self.method != 'GET':
            return None

        def attribute_list_base(a: Attribute) -> Optional[str]:
            if a.referenced_class:
                return a.referenced_class
            m = re.match(r'list\[(\S+)]', a.python_type)
            return m and m.group(1)

        if pa := self.paginated:
            return attribute_list_base(pa)

        if sa := self.single_result_attribute:
            return attribute_list_base(sa)

        if self.result and self.result.startswith('list['):
            if len(self.result_class_references) == 1:
                return self.result_class_references[0]
            if self.result_class_references:
                # A list of union alternatives has no single model suitable for list-endpoint optimizations.
                return None
            m = re.match(r'list\[(\S+)]', self.result)
            return m and m.group(1)
        return None

    def href_parameters_filtered(self) -> Iterable[Parameter]:
        """
        Href parameter, filtered for paginated methods if needed
        """
        if self.paginated:
            # remove max, offset, and start if "max" is there
            if next((p for p in self.href_parameter if p.name == 'max'), None):
                p_filter = {'max', 'offset', 'start'}
            else:
                p_filter = set()
        else:
            p_filter = set()
        return (p for p in self.href_parameter if p.name not in p_filter)

    def parameters_for_args(self) -> Generator[Parameter, None, None]:
        """Yield method arguments in required-first order, including multipart metadata.

        :return: Endpoint arguments ordered with required parameters first and optional
            organization identifiers last.
        :rtype: Generator[Parameter, None, None]
        """
        # order
        #   * mandatory parameters; href before body
        #   * optional parameters; href before body w/o orgId
        #   * orgId if present
        if self.body_class_name and self.body_style in ('model', 'hybrid'):
            # body is represented as a model-instance parameter; yield href params then the model param
            yield from (p for p in self.href_parameters_filtered() if not p.optional)
            short_name = self.body_class_name.split('%')[-1]
            # in hybrid mode the model instance is optional — individual kwargs act as fallback
            model_optional = self.body_style == 'hybrid'
            yield Parameter(
                name='settings',
                python_type=short_name,
                referenced_class=self.body_class_name,
                docstring='Settings to be used for the request body.',
                sample=None,
                optional=model_optional,
                url_parameter=False,
                registry=self.registry,
            )
            org_id = None
            for p in self.href_parameters_filtered():
                if not p.optional:
                    continue
                if p.name == 'orgId':
                    org_id = p
                    continue
                yield p
            if self.body_style == 'hybrid':
                # also emit individual body params (all optional) after the model param
                yield from self.body_parameter
            if org_id:
                yield org_id
            return
        yield from (p for p in chain(self.href_parameters_filtered(), self.body_parameter) if not p.optional)
        org_id = None
        for p in chain(self.href_parameters_filtered(), self.body_parameter):
            if not p.optional:
                # skip mandatory parameters; already covered
                continue
            if p.name == 'orgId':
                # skip orgId parameter ... for now
                org_id = p
                continue
            yield p
        if self.multipart_file_field:
            yield Parameter(
                name='filename',
                python_type='str',
                referenced_class=None,
                docstring='Filename to use for an unnamed file stream.',
                sample=None,
                optional=True,
                url_parameter=False,
                registry=self.registry,
            )
        # out orgId parameter to the end
        if org_id:
            yield org_id

    @property
    def params_required(self) -> bool:
        # do we need to pass 'params'?
        return self.paginated or any(not p.url_parameter for p in self.href_parameters_filtered())

    @property
    def explicit_request_content_type(self) -> Optional[str]:
        """Return a JSON media type that must be passed explicitly to the REST layer.

        :return: Selected ``application/*+json`` media type, or ``None`` for ordinary JSON
            and non-JSON request bodies.
        :rtype: Optional[str]
        """
        media_type = self.request_media_type
        if media_type and media_type.startswith('application/') and media_type.endswith('+json'):
            return media_type
        return None

    def source_result_conversion(self, source: SourceIO) -> None:
        """Write response conversion code for a non-paginated endpoint.

        :param source: Destination for generated endpoint source.
        :type source: SourceIO
        :return: None.
        """
        if not self.result:
            return
        if self.result != self.result_referenced_class:
            # complex return type -> need to use TypeAdapter
            source.print(f'r = TypeAdapter({self.result}).validate_python(data)')
        else:
            # simple return type
            if not (sra := self.single_result_attribute):
                # not a single result attribute -> need to deserialize for result
                source.print(f'r = {self.result}.model_validate(data)')
            else:
                # single result attribute->instead of deserializing the result type we take the value of the
                # attribute and deserialize that .. if needed
                if not sra.referenced_class:
                    # no need to parse anything, just pick the value from the data
                    source.print(f"r = data['{sra.name}']")
                else:
                    # single result attribute is not a simple Python type -> we need deserialization
                    if sra.referenced_class == sra.python_type:
                        result_class = self.registry.get(sra.referenced_class)
                        result_class: PythonClass
                        if result_class.is_enum:
                            source.print(f"r = {sra.python_type}(data['{sra.name}'])")
                        else:
                            source.print(f"r = {sra.python_type}.model_validate(data['{sra.name}'])")
                    else:
                        source.print(f"r = TypeAdapter({sra.python_type}).validate_python(data['{sra.name}'])")
        source.print('return r')

    @property
    def single_result_attribute(self) -> Optional['Attribute']:
        """
        Check if the result is an object with only one attribute. Then we take that attribute as the result
        """
        if self.result_referenced_class and self.result_referenced_class == self.result:
            result_class = self.registry.get(self.result)
            if len(result_class.attributes) == 1:
                return result_class.attributes[0]
        return None

    def source_def_line(self, source: SourceIO, class_names: set[str]):
        """
        Write Python source for def line to source

        :param source: generated source code
        :param class_names: set of names of referenced classes
        """
        # generate def line
        # in the prepared def line use "&" instead of " " for spaces where we don't want to break the line
        def_line = f'def {self.name}('

        # this is by how much we need to indent parameters starting with the 2nd line
        def_lines_prefix = ' ' * (4 + len(def_line))

        # comma separated list of all parameters
        param_line = ', '.join(
            chain(
                ['self'],
                (parameter.source_for_arg_list(class_names=class_names) for parameter in self.parameters_for_args()),
            )
        )

        # for methods with pagination we want to add a **params parameter
        if paginated := self.paginated:
            # this is something like 'list[AuditEvent]'
            result_type = paginated.python_type
            m = re.match(r'^list\[(\w+)]$', result_type)
            if m is None:
                raise ValueError(f'Can\'t extract paginated result from "{result_type}"')
            result_type = m.group(1)
            if paginated.referenced_class:
                class_names.add(paginated.referenced_class)
            param_line = f'{param_line}, **params:&Any)&->&Generator[{result_type},&None,&None]'
        else:
            param_line = f'{param_line})'
            if self.result:
                if sra := self.single_result_attribute:
                    r_type = sra.python_type
                    class_names.update(sra.class_references)
                else:
                    r_type = self.result
                    class_names.update(self.result_class_references)
                # use List instead of list
                if r_type.startswith('list['):
                    r_type = 'builtins.' + r_type
                param_line = f'{param_line}&->&{r_type}'
            else:
                param_line = f'{param_line}&->&None'

        # now write def with parameters to string
        def_line = f'{def_line}{param_line}:'

        # add lines to source and remove the "&" placeholders
        for line in break_line(def_line, prefix=def_lines_prefix, prefix_first_line=' ' * 4):
            print(line.replace('&', ' '), file=source)

    def source_docstring(self, source: SourceIO):
        """
        Write Python source for the docstring after the def line
        """
        # now to the docstring
        source.print('"""')
        if self.title:
            # suppress title if title is repeated in 1st line of docstring.
            skip_title = False
            first_docstring_line = self.docstring and next(l for l in self.docstring.splitlines())
            if first_docstring_line:
                first_docstring_line = first_docstring_line.strip('.')
                if self.title.lower() == first_docstring_line.lower():
                    skip_title = True
            if not skip_title:
                source.print(f'{self.title}')
                print(file=source)
        if self.docstring:
            for line in lines_for_docstring(docstring=escape_for_docstring(self.docstring), width=112):
                source.print(line)
            source.print()
        # parameter docstrings
        for parameter in self.parameters_for_args():
            # print all docstring lines for parameter
            list(map(source.print, parameter.source_for_docstring()))
        # also add a return: line
        if paginated := self.paginated:
            if not paginated.referenced_class:
                list(
                    map(
                        source.print,
                        lines_for_docstring(
                            docstring=escape_for_docstring(paginated.docstring),
                            text_prefix_for_1st_line=':return: ',
                            indent=4,
                            indent_first_line=0,
                            width=112,
                        ),
                    )
                )
            else:
                source.print(f':return: Generator yielding :class:`{paginated.referenced_class}` instances')
        else:
            if sra := self.single_result_attribute:
                source.print(f':rtype: {sra.python_type}')
            elif self.result_referenced_class and self.result_referenced_class == self.result:
                source.print(f':rtype: :class:`{self.result_referenced_class}`')
            else:
                source.print(f':rtype: {self.result}')
        source.print('"""')

    def body_validator(self, module) -> Callable[[dict], Any]:
        """
        Get a callable that can validate the body of the response
        """

        def get_module_class(class_name: str) -> type[ApiModel]:
            model = getattr(module, class_name, None)
            if model is None:
                raise ValueError(f'Failed to find class "{class_name}" in module')
            return model

        def validate(data: dict) -> Any:
            return validator(getter(data))

        getter = lambda x: x
        if pa := self.paginated:
            model = get_module_class(pa.referenced_class)
            model = TypeAdapter(list[model])
            getter = lambda x: x[pa.name]
            validator = model.validate_python
            return validate
        if self.result != self.result_referenced_class:
            # complex return type -> need to use TypeAdapter
            try:
                result_type = eval(self.result, vars(module))
            except NameError as e:
                missing_class = next(
                    (class_name for class_name in self.result_class_references if not hasattr(module, class_name)),
                    self.result_referenced_class,
                )
                raise ValueError(f'Failed to find class "{missing_class}" in module') from e
            ta = TypeAdapter(result_type)
            validator = ta.validate_python
        else:
            # simple return type
            if not (sra := self.single_result_attribute):
                # not a single result attribute -> need to deserialize for result
                model = get_module_class(self.result)
                validator = model.model_validate
            else:
                # single result attribute->instead of deserializing the result type we take the value of the
                # attribute and deserialize that .. if needed
                getter = lambda x: x[sra.name]
                if not sra.referenced_class:
                    # no need to parse anything, just pick the return value from the data
                    validator = lambda x: x
                else:
                    # single result attribute is not a simple Python type -> we need deserialization
                    if sra.referenced_class == sra.python_type:
                        model = get_module_class(sra.python_type)
                        if not issubclass(model, ApiModel):
                            validator = model
                        else:
                            validator = model.model_validate
                    else:
                        python_type = sra.python_type
                        try:
                            ta = TypeAdapter(eval(python_type, vars(module)))
                        except NameError as e:
                            raise ValueError(f'Failed to find class "{sra.referenced_class}" in module') from e
                        validator = ta.validate_python
                    # if .. else ..
                # if .. else ..
            # if .. else ..
        # if .. else ..

        return validate

    def source_call_and_return(self, source: SourceIO) -> None:
        """Write the generated REST call and response conversion.

        :param source: Destination for generated endpoint source.
        :type source: SourceIO
        :return: None.

        JSON-compatible request bodies use ``json=``. A selected ``application/*+json``
        variant is forwarded explicitly so the REST layer emits the required content type.
        Multipart bodies are sent inside the `_multipart_upload` context so file streams
        remain open until the request has consumed them.
        """
        if self.multipart_file_field:
            file_parameter = next(p for p in self.body_parameter if p.name == self.multipart_file_field)
            call_line = f'super().{self.method.lower()}(url, **request_kwargs)'
            if self.result:
                call_line = f'data = {call_line}'
            source.print('with _multipart_upload(')
            source.print(f'    {file_parameter.python_name},')
            source.print('    filename=filename,')
            if self.multipart_file_content_type:
                source.print(f'    content_type={self.multipart_file_content_type!r},')
            source.print(f'    field_name={self.multipart_file_field!r},')
            source.print('    fields=fields,')
            source.print('    params=params,')
            source.print('    encoder_factory=MultipartEncoder,')
            source.print(') as request_kwargs:')
            source.print(f'    {call_line}')
        elif pa := self.paginated:
            # return self.session.follow_pagination(url=ep, model=Person, params=params)
            call_line = (
                f"return self.session.follow_pagination(url=url, model={pa.referenced_class}, item_key='{pa.name}'"
            )
            if self.params_required:
                call_line = f'{call_line}, params=params'
            if self.body_parameter or self.body_class_name:
                call_line = f'{call_line}, json=body'
            if content_type := self.explicit_request_content_type:
                call_line = f'{call_line}, content_type={content_type!r}'
            call_line = f'{call_line})'
            source.print(call_line)
        else:
            if self.result:
                call_line = 'data = '
            else:
                call_line = ''
            # need to call a method and parse a result
            call_line = f'{call_line}super().{self.method.lower()}(url'
            if self.params_required:
                call_line = f'{call_line}, params=params'
            if self.body_parameter or self.body_class_name:
                call_line = f'{call_line}, json=body'
            if content_type := self.explicit_request_content_type:
                call_line = f'{call_line}, content_type={content_type!r}'
            call_line = f'{call_line})'
            source.print(call_line)

        if not self.paginated:
            self.source_result_conversion(source)

    def source(self, base: str, class_names: set[str]) -> str:
        """
        Create Python source for endpoint under some class

        :param base: base URL, common URL for all endpoints
        :param class_names: set of names of referenced classes
        :return: Complete generated Python source for the endpoint method.
        :rtype: str

        ``class_names`` is updated with generated model references used by the method signature.
        """
        source = SourceIO()
        self.source_def_line(source, class_names=class_names)

        self.source_docstring(source)

        # code to prepare params (only href params which are not URL params
        if self.params_required or self.multipart_file_field:
            if not self.paginated:
                # methods with pagination have a **params argument
                source.print('params: dict[str, Any] = dict()')
            for p in self.href_parameters_filtered():
                if p.url_parameter:
                    continue
                # add all lines for param initialization to source
                list(map(source.print, p.source_for_param_init()))

        # prepare body
        if self.multipart_file_field:
            source.print('fields: dict[str, Any] = dict()')
            for parameter in self.body_parameter:
                if parameter.name == self.multipart_file_field:
                    continue
                list(map(source.print, parameter.source_for_multipart_field_init()))
        elif self.body_class_name and self.body_style == 'model':
            # body comes from a model-instance parameter via its named method (post() or put())
            source.print(f'body = settings.{self.body_method_name}()')
        elif self.body_class_name and self.body_style == 'hybrid':
            # model instance takes priority; fall back to individual kwargs
            source.print('if settings is not None:')
            source.print(f'    body = settings.{self.body_method_name}()')
            source.print('else:')
            source.print('    body: dict[str, Any] = dict()')
            for p in self.body_parameter:
                list(map(lambda line: source.print(f'    {line}'), p.source_for_body_init()))
        elif self.body_is_raw and self.body_parameter:
            parameter = self.body_parameter[0]
            source.print(
                f'body = TypeAdapter({parameter.python_type}).dump_python({parameter.python_name}, '
                f"mode='json', by_alias=True, exclude_none=True)"
            )
        elif self.body_parameter:
            source.print('body: dict[str, Any] = dict()')
            for p in self.body_parameter:
                list(map(source.print, p.source_for_body_init()))

        # code to determine URL (make sure to set URL parameters)
        # we only need the part of the endpoint URL after the common base URL
        url = self.url[len(base) :].strip('/')
        if any(p.url_parameter for p in self.href_parameter):
            # generate Python code that uses an f-string to determine the URL
            # for that we have to replace href parameter names in URL with python names
            # 'locations/{locationId}/dectNetworks'  --> url = self.ep(f'locations/{location_id}/dectNetworks')
            for p in self.href_parameter:
                if not p.url_parameter:
                    continue
                url = url.replace(f'{{{p.name}}}', f'{{{p.python_name}}}')
                # also, if the parameter is an enum, we need enum_str(...)
                if p.is_enum:
                    url = url.replace(f'{{{p.python_name}}}', f'{{enum_str({p.python_name})}}')
            url = f"f'{url}'"
        else:
            if url:
                url = f"'{url}'"
        url_line = f'url = self.ep({url})'
        source.print(url_line)

        # call the method
        self.source_call_and_return(source)

        # return the final code
        full_code = source.getvalue()
        return full_code


@dataclass
class Attribute:
    """
    Attribute of a generated Python class.

    ``referenced_class`` remains the legacy primary reference. ``referenced_classes``
    carries every generated class needed by compound types such as ``Union``.
    """

    name: str
    python_type: str
    docstring: Optional[str] = None
    sample: Optional[Any] = None
    referenced_class: Optional[str] = None
    optional: bool = field(default=False)
    referenced_classes: tuple[str, ...] = field(default_factory=tuple)

    @property
    def class_references(self) -> tuple[str, ...]:
        """
        Return every generated class referenced by this attribute.

        :return: Ordered unique class references.
        :rtype: tuple[str, ...]
        """
        return _ordered_class_references(self.referenced_class, self.referenced_classes)

    def replace_class_reference(
        self, old_reference: str, replacement_type: str, replacement_references: tuple[str, ...]
    ) -> None:
        """
        Replace a class reference in this attribute's type metadata.

        :param old_reference: Reference to replace.
        :type old_reference: str
        :param replacement_type: Python type expression replacing the old reference.
        :type replacement_type: str
        :param replacement_references: Class references required by the replacement type.
        :type replacement_references: tuple[str, ...]
        :return: None.
        """
        self.python_type, self.referenced_class, self.referenced_classes = _replace_class_reference(
            python_type=self.python_type,
            referenced_class=self.referenced_class,
            referenced_classes=self.referenced_classes,
            old_reference=old_reference,
            replacement_type=replacement_type,
            replacement_references=replacement_references,
        )

    def __post_init__(self) -> None:
        """
        Normalize boolean samples that disagree with their declared type.

        :return: None.
        """
        if (
            self.sample
            and isinstance(self.sample, str)
            and self.sample.lower() in {'true', 'false'}
            and self.python_type != 'bool'
        ):
            log.warning(
                f'attribute "{self.name}" has sample value `{self.sample}` but is a {self.python_type} '
                f'instead of a bool'
            )
            self.sample = self.sample == 'true'
            self.python_type = 'bool'
            self.referenced_class = None
            self.referenced_classes = ()
            log.warning(f'attribute "{self.name}" has been converted to a bool')

    @classmethod
    def from_enum(cls, enum_element: ApibEnum) -> Generator['Attribute', None, None]:
        """
        Generator for attributes from an ApibEnum
        """
        for e in enum_element.enumerations:
            yield Attribute(
                name=e.content,
                python_type=simple_python_type(e.element),
                docstring=e.description,
                sample=None,
                referenced_class=None,
            )

    @property
    def name_for_source(self) -> str:
        """Return a Python-compatible generated model attribute name.

        :return: Sanitized snake-case name with reserved words and keywords suffixed.
        :rtype: str
        """
        name_map = {'*': 'star', '#': 'hash'}

        attr_name = self.name.strip('"')
        attr_name = attr_name.strip("'")

        if mapped_name := name_map.get(attr_name):
            # replace special characters with a Python compatible name
            attr_name = mapped_name
        attr_name = snake_case(attr_name)

        # reserved Python names are not allowed as attribute names
        if keyword.iskeyword(attr_name) or attr_name in RESERVED_PARAM_NAMES:
            attr_name = f'{attr_name}_'
        return attr_name

    def source(self, for_enum: bool, with_example: bool = True) -> str:
        """
        Python source for one class attribute
        """
        # docstring before attribute looks something like this and is indented by 4 spaces
        #   #: The display name of the organization.
        if self.docstring:
            # break docstring lines to 80 characters
            lines = [f'#: {line}' for line in lines_for_docstring(self.docstring, width=113)]
        else:
            lines = []
        if for_enum:
            # something like:
            #   wav = 'WAV'
            if self.name is not None:
                name = self.name_for_source

                if name != 'none' or True:
                    # skip creation of 'none' attribute for enums; this is most probably meant to refer to the actual
                    # Null
                    # value
                    # replace all non-alphanumeric characters with '_'
                    name, _ = subn(r'[^a-z0-9]', '_', name)
                    # if the name starts with a digit then prefix it with 'd'
                    name = sub('^([0-9])', 'd\\1', name)
                    value = self.name
                    value = value.replace("'", '')
                    lines.append(f"{name} = '{value}'")
                # if
        else:
            # something like:
            #   actor_org_name: Optional[str] = None
            attr_name = self.name_for_source

            if with_example and self.sample:
                lines.append(f'#: example: {self.sample}')

            # something like
            #   target_name: Optional[str]
            line = f'{attr_name}: Optional[{self.python_type}]'

            if to_camel(attr_name) == self.name:
                # something like:
                #   target_name: Optional[str] = None
                line = f'{line} = None'
            else:
                # something like:
                #   users_in_ci: Optional[int] = Field(alias='usersInCI', default=None)
                line = f"{line} = Field(alias='{self.name}', default=None)"
            lines.append(line)
        return '\n'.join(lines)


@dataclass
class PythonClass:
    """
    Information about a Python class
    """

    name: str
    attributes: Optional[list[Attribute]] = field(default_factory=list)
    description: Optional[str] = None
    is_enum: bool = field(default=None)
    baseclass: Optional[str] = None
    # used for the case where a class is basically something like list[SomeOtherClass]
    alias: Optional[Attribute] = None
    # when set: a create() method will be emitted that dumps only these OAS field names
    # multiple include-sets can be registered (one per create endpoint that uses this model)
    post_include_sets: list[frozenset[str]] = field(default_factory=list, repr=False)
    # when set: an update() method will be emitted that dumps only these OAS field names
    # multiple include-sets can be registered (one per update endpoint that uses this model)
    put_include_sets: list[frozenset[str]] = field(default_factory=list, repr=False)
    # nested include overrides for create/update: maps OAS field name → frozenset of nested OAS field names
    # only set when the body schema defines a nested type with fewer fields than the registered model
    post_nested_include: dict[str, frozenset[str]] = field(default_factory=dict, repr=False)
    put_nested_include: dict[str, frozenset[str]] = field(default_factory=dict, repr=False)

    def __post_init__(self):
        if self.post_include_sets is None:
            self.post_include_sets = []
        if self.put_include_sets is None:
            self.put_include_sets = []
        if self.post_nested_include is None:
            self.post_nested_include = {}
        if self.put_nested_include is None:
            self.put_nested_include = {}
        if not self.attributes and not self.alias:
            raise ValueError(f'class {self.name} has no attributes nor alias')
        if not self.attributes:
            return
        # attribute names need to be unique
        names = Counter(attr.name for attr in self.attributes)

        not_unique = [name for name, c in names.items() if c > 1]
        if not_unique:
            raise KeyError(f'class {self.name} has duplicate attributes: {", ".join(not_unique)}')

    def source(self, with_example: bool = True) -> Optional[str]:
        """
        Source code for this class or None
        """
        if self.baseclass and not self.attributes:
            return None
        if self.alias:
            return None
        if self.is_enum:
            baseclass = 'str, Enum'
        else:
            baseclass = self.baseclass or 'ApiModel'
        baseclass = baseclass and f'({baseclass})'
        if not self.attributes:
            attribute_sources = ('...',)
        else:
            attribute_sources = chain.from_iterable(
                map(str.splitlines, (f'{a.source(self.is_enum, with_example)}' for a in self.attributes))
            )
        if not (self.description and CLASSES_WITH_DESCRIPTION):
            desc_source = ''
        else:
            # break description into lines
            desc_source = '\n'.join(
                chain.from_iterable(
                    break_line(escape_for_docstring(line), prefix=' ' * 4) for line in self.description.splitlines()
                )
            )
            desc_source = DESC_TEMPLATE.format(docstring=desc_source)
        result = CLASS_TEMPLATE.format(
            class_name=self.name,
            baseclass=baseclass,
            desc=desc_source,
            attributes='\n'.join(f'    {line}' for line in attribute_sources),
        ).strip()

        # Emit post() method (merged union of all POST include-sets for this model)
        if self.post_include_sets and not self.is_enum:
            merged_include = frozenset().union(*self.post_include_sets)
            result = result + '\n' + self._source_body_method('post', merged_include, self.post_nested_include)

        # Emit put() method (merged union of all PUT include-sets for this model)
        if self.put_include_sets and not self.is_enum:
            merged_include = frozenset().union(*self.put_include_sets)
            result = result + '\n' + self._source_body_method('put', merged_include, self.put_nested_include)

        return result

    def _source_body_method(
        self, method_name: str, include_set: frozenset[str], nested_include: dict[str, frozenset[str]]
    ) -> str:
        """
        Generate a body-serialisation instance method (post() or put()) that returns a dict
        suitable for use as a JSON request body, including only the fields relevant for that operation.

        :param method_name: Python method name to emit, e.g. 'post' or 'put'.
        :param include_set: OAS/camelCase field names to include (converted to Python names internally).
        :param nested_include: OAS field name → frozenset of nested OAS field names for list/object
            attributes whose body schema defines fewer fields than the registered model.
        """
        verb = 'POST' if method_name == 'post' else 'PUT'
        lines = [
            '',
            f'    def {method_name}(self) -> dict[str, Any]:',
            '        """',
            f'        Return a dict for use as the JSON body of a {verb} request.',
            f'        Only the fields relevant for {verb} are included.',
            '',
            '        :meta private:',
            '        """',
        ]
        if not include_set:
            lines.append("        return self.model_dump(mode='json', by_alias=True, exclude_none=True)")
            return '\n'.join(lines)

        # Build OAS-name → Python-name mapping from the class attributes
        oas_to_python: dict[str, str] = {a.name: a.name_for_source for a in (self.attributes or [])}

        if not nested_include:
            # Simple set-based include using Python field names
            python_names = sorted(oas_to_python.get(n, snake_case(n)) for n in include_set)
            names_literal = '{' + ', '.join(f"'{n}'" for n in python_names) + '}'
            lines.append("        return self.model_dump(mode='json', by_alias=True, exclude_none=True,")
            lines.append(f'                               include={names_literal})')
        else:
            # Dict-based include; nested fields use {'__all__': {python_names}}
            include_parts = []
            for oas_name in sorted(include_set):
                py_name = oas_to_python.get(oas_name, snake_case(oas_name))
                if oas_name in nested_include:
                    nested_py = sorted(snake_case(f) for f in nested_include[oas_name])
                    nested_lit = '{' + ', '.join(f"'{f}'" for f in nested_py) + '}'
                    include_parts.append(f"            '{py_name}': {{'__all__': {nested_lit}}},")
                else:
                    include_parts.append(f"            '{py_name}': True,")
            lines.append("        return self.model_dump(mode='json', by_alias=True, exclude_none=True,")
            lines.append('                               include={')
            lines.extend(include_parts)
            lines.append('                               })')
        return '\n'.join(lines)


@dataclass
class PythonAPI:
    """
    One API with multiple Endpoints
    """

    title: str
    docstring: str
    host: str

    class_template = '''class {class_name}(ApiChild, base='{base}'):
    """
{docstring}
    """
'''

    endpoints: list[Endpoint] = field(repr=False, default_factory=list)

    def add_endpoint(self, ep: Endpoint):
        self.endpoints.append(ep)

    def __post_init__(self):
        # clean up docstring
        # docstring = remove_links(self.docstring)
        # docstring = html2text(docstring)
        self.docstring = self.docstring and self.docstring.strip()

    @classmethod
    def from_apib_api(cls, apib_api: ApibApi) -> 'PythonAPI':
        docstring = apib_api.doc_string
        title = apib_api.meta.title
        host = apib_api.host
        return PythonAPI(docstring=docstring, title=title, host=host)

    @property
    def cleaned_doc_string(self) -> str:
        """
        docstring w/o stuff like:
            <!-- feature-toggle-name:wxc-cpapi-receptionist-72075 -->

            <div><Callout type="warning">Not supported for Webex for Government (FedRAMP)</Callout></div>
        """
        return self.docstring and remove_div(remove_html_comments(self.docstring)) or ''

    def source(self, *, class_name: str = None, class_names: set[str]) -> str:
        """
        Generate API source for given class name. If class name is not given, then class name is derived from API
        title.
        While generating sources collect names of classes actually referenced by endpoints
        """
        class_name = class_name or f'{words_to_camel(self.title)}Api'
        # add API class name to referenced classes
        class_names.add(class_name)

        base = commonprefix([f'{ep.url}/' for ep in self.endpoints])
        # base cannot have url parameters
        # --> cut base if there is a url parameter in there
        match_before_parameter = re.match(r'(.+?/)\{', base)
        if match_before_parameter:
            base = match_before_parameter.group(1)
        # remove everything after the last '/'
        base = re.sub(r'/\w*$', '', base)
        doc_lines = chain([self.title, ''], self.cleaned_doc_string.splitlines())
        docstring = '\n'.join(chain.from_iterable(break_line(line, prefix=' ' * 4) for line in doc_lines))
        class_head = self.class_template.format(class_name=class_name, base=base.lstrip('/'), docstring=docstring)

        # full API source is head followed by source for each endpoint
        full_api_source = '\n'.join(
            s
            for s in chain([class_head], (ep.source(base=base, class_names=class_names) for ep in self.endpoints))
            if s
        )
        return full_api_source


def guess_datetime_or_int(sample: Optional[str], type_hint: Optional[str]) -> tuple[Optional[str | int], str]:
    """
    Guess type of sample and return tuple:
        * sample value
        * Python type: datetime, str, or int

    Only assume datetime if the sample doesn't parse as int
    """
    if sample is None:
        return sample, 'str'

    # is it a datetime?
    try:
        dateutil.parser.parse(sample)
        python_type = 'datetime'
    except (OverflowError, dateutil.parser.ParserError, TypeError):
        # probably a string
        return sample, 'str'
    except Exception as e:
        raise NotImplementedError(f'Unexpected error when trying to parse a string: {e}') from e

    # only assume datetime if sample doesn't parse as int
    try:
        sample = int(sample)
    except ValueError:
        pass
    else:
        if type_hint == 'string':
            return str(sample), 'str'
        return sample, 'int'
    return sample, python_type
