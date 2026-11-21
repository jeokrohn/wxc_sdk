"""
Pydantic models to deserialize OpenAPI specs
"""

import logging
import re
from collections.abc import Generator
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic_core.core_schema import ValidationInfo

from wxc_sdk.base import to_camel

log = logging.getLogger(__name__)


class OABaseModel(BaseModel):
    """Base class for strict OpenAPI models with vendor-extension support."""

    model_config = ConfigDict(alias_generator=to_camel, extra='forbid')

    @model_validator(mode='before')
    @classmethod
    def discard_unknown_vendor_extensions(cls, value: Any) -> Any:
        """Discard undeclared ``x-*`` keys while retaining declared extensions.

        :param value: Raw value passed to Pydantic for model validation.
        :return: A shallow copy without unknown vendor extensions, or the original non-mapping value.

        OpenAPI permits vendor extensions on every object. Ordinary unknown fields remain
        forbidden so misspelled standard fields continue to fail validation.
        """
        if not isinstance(value, dict):
            return value
        declared_aliases = {field.alias for field in cls.model_fields.values() if field.alias}
        return {
            key: item
            for key, item in value.items()
            if not (isinstance(key, str) and key.startswith('x-') and key not in declared_aliases)
        }


class OANameAndUrl(OABaseModel):
    name: Optional[str] = None
    url: Optional[str] = None


class OACContact(OANameAndUrl):
    email: Optional[str] = None


class OAInfo(OABaseModel):
    title: str
    version: str
    description: str
    terms_of_service: Optional[str] = None
    license: Optional[OANameAndUrl] = None
    contact: Optional[OACContact] = None


class OAServer(OABaseModel):
    description: Optional[str] = None
    url: str


class OAParameter(OABaseModel):
    ref: Optional[str] = Field(None, alias='$ref')
    name: Optional[str] = None
    in_: Optional[str] = Field(None, alias='in')
    description: Optional[str] = None
    required: bool = False
    example: Optional[Any] = None
    examples: Optional[Any] = None
    schema_: Optional['OASchemaProperty'] = Field(None, alias='schema')
    style: Optional[str] = None
    explode: Optional[bool] = None
    allow_reserved: Optional[bool] = None
    content: Optional[dict[str, 'OAContent']] = None

    @property
    def is_auth(self) -> bool:
        """
        Check if this is an auth parameter
        """
        return self.name == 'Authorization' and self.in_ == 'header'


class OARequestBody(OABaseModel):
    description: Optional[str] = None
    ref: Optional[str] = Field(alias='$ref', default=None)
    content: Optional[dict[str, 'OAContent']] = None
    required: Optional[bool] = None


class OASchemaPropertyItemsRef(OABaseModel):
    ref: str = Field(alias='$ref')


class OADiscriminator(OABaseModel):
    """
    OpenAPI discriminator metadata for a polymorphic schema.

    :param property_name: Property whose value selects the concrete schema.
    :type property_name: str
    :param mapping: Optional discriminator-value to schema-reference mapping.
    :type mapping: Optional[dict[str, str]]
    """

    property_name: str
    mapping: Optional[dict[str, str]] = None


class OASchemaRef(OABaseModel):
    ref: str = Field(alias='$ref')


class OASchemaProperty(OABaseModel):
    """
    OpenAPI Schema Object used for components, properties, and nested alternatives.

    Nested ``anyOf``, ``allOf``, and ``oneOf`` alternatives recursively retain complete
    Schema Objects, including inline types, items, properties, and references.
    """

    title: Optional[str] = None
    type: Optional[str | OASchemaPropertyItemsRef] = None
    deprecated: bool = Field(default=False)
    # if no type, then this is a reference to another schema
    ref: Optional[str] = Field(alias='$ref', default=None)
    description: Optional[str] = None
    example: Optional[Any] = None
    examples: Optional[Any] = None
    # ref for array items if type == 'array'
    items: Optional['OASchemaProperty'] = None
    # enum values for supported scalar types
    enum: Optional[list[Optional[str | int | bool]]] = None
    # properties if type == 'object'
    properties: Optional[dict[str, 'OASchemaProperty']] = None
    required: Optional[list[str]] = Field(default_factory=list)
    nullable: Optional[bool] = None
    # list of possible types
    any_of: Optional[list['OASchemaProperty']] = None
    all_of: Optional[list['OASchemaProperty']] = None
    one_of: Optional[list['OASchemaProperty']] = None
    not_: Optional['OASchemaProperty'] = Field(alias='not', default=None)
    format: Optional[str] = None
    max_length: Optional[int] = None
    min_length: Optional[int] = None
    pattern: Optional[str] = None
    unique_items: Optional[bool] = None
    read_only: Optional[bool] = None
    additional_properties: Optional[Any] = None
    min_properties: Optional[int] = None
    max_properties: Optional[int] = None
    minimum: Optional[int] = None
    maximum: Optional[int] = None
    # OpenAPI allows integer and fractional divisors for numeric schemas.
    multiple_of: Optional[int | float] = None
    min_items: Optional[int] = None
    max_items: Optional[int] = None
    discriminator: Optional[OADiscriminator] = None
    default: Optional[Any] = None
    definitions: Optional[Any] = None

    # noinspection PyMethodParameters
    @field_validator('enum', mode='before')
    @classmethod
    def validate_enum(cls, v: Any, validation: ValidationInfo) -> Any:
        """
        Validate enum values for string, integer, and boolean schemas.

        Boolean enums may omit ``type`` when every value is a JSON boolean. Boolean values
        are checked by exact Python type because ``bool`` is a subclass of ``int``.

        :param v: Raw enum values supplied by the OpenAPI document.
        :type v: Any
        :param validation: Validation context containing fields validated before ``enum``.
        :type validation: ValidationInfo
        :return: The original enum values for Pydantic field validation.
        :rtype: Any
        :raises ValueError: If the schema type or enum values are incompatible.
        """
        schema_type = validation.data.get('type')
        values = v if isinstance(v, list) else []
        non_null_values = [value for value in values if value is not None]

        if schema_type == 'boolean':
            if any(type(value) is not bool for value in non_null_values):
                raise ValueError("boolean enum values must contain only 'true' or 'false'")
        elif schema_type in {'string', 'integer'}:
            if any(type(value) is bool for value in non_null_values):
                raise ValueError("boolean enum values require type 'boolean' or an omitted type")
        elif schema_type is None and values and all(type(value) is bool for value in values):
            pass
        else:
            raise ValueError("enum is only valid for type 'string', 'integer', or 'boolean'")
        return v

    @model_validator(mode='after')
    def cleanup_after(self: 'OASchemaProperty') -> 'OASchemaProperty':
        """
        remove None from enum values. None represents the null value and is not a valid enum value.
        """
        if self.enum and any(enum_value is None for enum_value in self.enum):
            log.warning(f'Remove None from Enum values: {", ".join(map(str, self.enum))}')
            self.enum = [enum_value for enum_value in self.enum if enum_value is not None]
        return self

    @property
    def enum_details(self) -> Optional[list[tuple[str, str]]]:
        """
        Documentation of enum values is pushed into the description

        Example:
            The type of room.
                * `direct` - 1:1 room
                * `group` - group room
        This function returns a list of tuples with the enum value and its description.
        """

        if self.enum is None:
            return None
        if self.description is None:
            return None
        # we want to look for the enum values in the description and need a regex that matches the enum values
        # the regex looks for lines that start with * `enum_value` - description
        # and captures the enum value and description
        # the regex is multiline, so we need to use re.MULTILINE
        try:
            match_enum_values = '|'.join(
                f'(?:{re.escape(str(enum_value))})' for enum_value in self.enum if enum_value is not None
            )
            match_descriptions = f'^\\s*\\* `({match_enum_values})`\\s*-\\s*'
        except:
            raise
        matches = list(re.finditer(match_descriptions, self.description, re.MULTILINE + re.DOTALL))
        details = dict()
        for i, match in enumerate(matches):
            if i == len(matches) - 1:
                desc_end = len(self.description)
            else:
                desc_end = matches[i + 1].start() - 1
            desc_start = match.end()
            desc = self.description[desc_start:desc_end]
            enum_value = match.group(1)
            details[enum_value] = desc.strip()
        return [(str(enum_value), d if (d := details.get(enum_value)) else '') for enum_value in self.enum]

    @property
    def enum_description(self) -> Optional[str]:
        """
        Get the enum description. Since enum value documentation is pushed into the description, we need a way to get
        the description without the enum value documentation.
        """
        if self.enum is None:
            return None
        if self.description is None:
            return None

        # look for first enum value description
        # look for the 1st line starting with "* "
        pattern = re.compile(r'(.*?)^\s*\* ', re.MULTILINE + re.DOTALL)
        m = pattern.match(self.description)
        if m:
            description = m.group(1) or ''
            return description.strip()
        return self.description

    @property
    def docstring(self) -> str:
        """
        either the full description or the description without the enum value documentation
        """
        if self.enum:
            return self.enum_description or ''
        return self.description or ''

    @staticmethod
    def _obj_ref(plist: Optional[list['OASchemaProperty']]) -> Optional[str]:
        """
        Get the referenced object schema.
        """
        if plist is None:
            return None
        object_item = next((item for item in plist if item.type == 'object'), None)
        # if there is an object item, it must not have properties
        if object_item and object_item.properties:
            raise ValueError(f'Object schema {object_item} has properties, cannot return a reference')
        ref_item = next((item for item in plist if item.ref is not None), None)
        return ref_item and ref_item.ref  # type: ignore[return-value]

    @property
    def object_ref(self) -> Optional[str]:
        """
        Get the referenced object schema.
        Example:
                "allOf": [
                  {
                    "$ref": "#/components/schemas/AgentCallerIdType"
                  },
                  {
                    "type": "object",
                    "properties": {}
                  }
                ],

        """
        return self._obj_ref(self.all_of)

    @property
    def any_ref(self) -> Optional[str]:
        """
        Any reference
        """
        return self.ref or self._obj_ref(self.all_of) or self._obj_ref(self.any_of)

    @property
    def any_type(self) -> Optional[str]:
        """
        Any type
        """
        if self.type:
            return self.type  # type: ignore[return-value]
        if not self.any_of:
            return None
        any_types = set(item.type for item in self.any_of)
        if len(any_types) > 1:
            return None
        return any_types.pop()  # type: ignore[return-value]


class OAContent(OABaseModel):
    schema_: Optional[OASchemaProperty] = None
    example: Optional[Any] = None
    examples: Optional[Any] = None
    encoding: Optional[Any] = None


class OAResponse(OABaseModel):
    description: Optional[str] = None
    headers: Optional[dict[Any, Any]] = None
    content: Optional[dict[str, OAContent]] = Field(default_factory=dict)
    ref: Optional[str] = Field(alias='$ref', default=None)


class ExternalDocs(OABaseModel):
    description: Optional[str] = None
    url: Optional[str] = None


class OAOperation(OABaseModel):
    summary: str
    operation_id: Optional[str] = None
    description: Optional[str] = ''
    parameters: Optional[list[OAParameter]] = Field(default_factory=list)
    request_body: Optional[OARequestBody] = None
    security: Optional[Any] = None
    responses: dict[str, OAResponse]
    tags: Optional[list[str]] = Field(default_factory=list)
    deprecated: Optional[bool] = None
    external_docs: Optional[ExternalDocs] = None
    request_body_name: Optional[str] = Field(alias='x-codegen-request-body-name', default=None)

    @property
    def path_parameters(self) -> list[OAParameter]:
        return [param for param in self.parameters if param.in_ == 'path']  # type: ignore[union-attr]

    @property
    def query_parameters(self) -> list[OAParameter]:
        return [param for param in self.parameters if param.in_ == 'query']  # type: ignore[union-attr]


class OASpecSchema(OABaseModel):
    title: Optional[str] = None
    type: Optional[str] = None
    required: Optional[list[str]] = Field(default_factory=list)
    properties: dict[str, OASchemaProperty] = Field(default_factory=dict)
    # all_of can exist on its own
    all_of: Optional[list[Any]] = None
    # if schema is an enum, then these are the possible values
    enum: Optional[list[Optional[str]]] = None


class OAComponents(OABaseModel):
    parameters: Optional[dict[str, OAParameter]] = Field(default_factory=dict)
    schemas: dict[str, OASchemaProperty] = Field(default_factory=dict)
    request_bodies: Optional[dict[str, OARequestBody]] = None
    security_schemes: Optional[dict[str, Any]] = None
    responses: Optional[dict[str, OAResponse]] = None


class NameAndDescription(OABaseModel):
    name: str
    description: Optional[str] = None


Tag = str | NameAndDescription


class OASpec(OABaseModel):
    openapi: str
    info: OAInfo
    servers: Optional[list[OAServer]] = None
    paths: dict[str, dict[str, OAOperation]]
    components: OAComponents
    tags: Optional[list[Tag]] = None
    security: Optional[list[Any]] = None
    external_docs: Optional[ExternalDocs] = None

    def operations(self) -> Generator[tuple[str, str, OAOperation], None, None]:
        """
        Generator of operations defined in this API spec
        """
        for path in sorted(self.paths):
            path_item = self.paths[path]
            for method in sorted(path_item):
                operation = path_item[method]
                yield path, method, operation

    def get_schema(self, schema_ref: str) -> OASchemaProperty:
        """
        Get schema by reference
        """
        ref_match = re.match(r'^#/components/schemas/(.+)$', schema_ref)
        schema_ref = ref_match and ref_match.group(1) or schema_ref
        return self.components.schemas[schema_ref]

    def deref(self, ref: str) -> OARequestBody | OAResponse | OASchemaProperty | OAParameter | None:
        """
        Dereference a component reference.

        :param ref: OpenAPI component reference such as ``#/components/responses/BadRequestError``.
        :type ref: str
        :return: Referenced component object, or ``None`` when the reference does not target ``#/components``.
        :rtype: OARequestBody | OAResponse | OASchemaProperty | OAParameter | None
        :raises ValueError: If the component type is not supported by the generator.
        """
        ref_match = re.match(r'^#/components/(.+?)/(.+)$', ref)
        if not ref_match:
            return None
        component_type: str = ref_match.group(1)
        component_name: str = ref_match.group(2)
        if component_type == 'schemas':
            return self.components.schemas[component_name]
        elif component_type == 'responses':
            return self.components.responses[component_name]  # type: ignore[index]
        elif component_type == 'parameters':
            return self.components.parameters[component_name]  # type: ignore[index]
        elif component_type == 'requestBodies':
            return self.components.request_bodies[component_name]  # type: ignore[index]
        else:
            raise ValueError(f'Unknown component type: {component_type}')

    def deref_parameters(self) -> None:
        """
        Deref all parameters defined with $ref in this API spec
        """
        for _, _, op in self.operations():
            if not op.parameters:
                continue
            op.parameters = [self.deref(p.ref) if p.ref else p for p in op.parameters]  # type: ignore[misc]
        return

    def unify_all_of_schemas(self) -> None:
        """Flatten object ``allOf`` compositions in ``components/schemas`` in-place.

        Referenced component compositions and nested inline compositions are resolved recursively.
        Properties are merged and required fields are unioned. Identical duplicate properties are
        accepted because several upstream specifications repeat a base definition for documentation.
        Some Webex specs place a ``oneOf`` inside an ``allOf`` branch only to express conditional
        validation over properties already declared by the containing object. SDK models do not
        evaluate that JSON Schema condition, so the branch is omitted only after checking that it
        contributes no new object properties. This avoids both rejecting a representable model and
        silently losing fields that the branch alone would introduce.
        :return: None.
        :raises ValueError: If a reference cannot be resolved, a composition contains a non-object
            alternative, an omitted ``oneOf`` introduces undeclared properties, duplicate properties
            conflict, or component compositions form a cycle.
        """

        def component_name(ref: str, context: str) -> str:
            """Extract a component schema name from a local reference.

            :param ref: Reference to validate and parse.
            :param context: Human-readable composition context for errors.
            :return: Referenced schema component name.
            :raises ValueError: If the reference is not a local component schema reference.
            """
            ref_match = re.match(r'^#/components/schemas/(.+)$', ref)
            if not ref_match:
                raise ValueError(f'{context}: allOf reference {ref!r} is not a component schema reference')
            return ref_match.group(1)

        def merge_property(
            properties: dict[str, OASchemaProperty],
            name: str,
            prop: OASchemaProperty,
            context: str,
        ) -> None:
            """Merge one property while rejecting incompatible duplicate definitions.

            :param properties: Accumulated property definitions.
            :param name: OpenAPI property name being merged.
            :param prop: Candidate property definition.
            :param context: Human-readable composition context for errors.
            :return: None.
            :raises ValueError: If the property was already defined differently.
            """
            existing = properties.get(name)
            if existing is None:
                properties[name] = prop.model_copy(deep=True)
                return
            if existing.model_dump(by_alias=True, exclude_none=True) != prop.model_dump(
                by_alias=True, exclude_none=True
            ):
                raise ValueError(f'{context}: conflicting allOf definitions for property {name!r}')

        def one_of_property_names(
            schema: OASchemaProperty,
            context: str,
            component_stack: tuple[str, ...],
        ) -> set[str]:
            """Collect object property names mentioned by an omitted ``oneOf`` constraint.

            :param schema: Alternative whose object fields must be retained by the parent.
            :type schema: OASchemaProperty
            :param context: Human-readable composition context for errors.
            :type context: str
            :param component_stack: Component names currently being expanded.
            :type component_stack: tuple[str, ...]
            :return: Property names declared by this alternative and nested compositions.
            :rtype: set[str]
            :raises ValueError: If an alternative is cyclic, unresolved, or non-object.
            """
            if schema.ref:
                name = component_name(schema.ref, context)
                if name in component_stack:
                    cycle = ' -> '.join((*component_stack, name))
                    raise ValueError(f'{context}: oneOf reference cycle detected: {cycle}')
                try:
                    referenced = self.components.schemas[name]
                except KeyError as error:
                    raise ValueError(f'{context}: oneOf reference {schema.ref!r} could not be resolved') from error
                return one_of_property_names(referenced, f'{context} -> {name}', (*component_stack, name))

            if schema.type not in {None, 'object'} or schema.items is not None or schema.enum is not None:
                raise ValueError(f'{context}: omitted oneOf constraints must contain object alternatives')

            names = set(schema.properties or {})
            for composition_field in ('all_of', 'any_of', 'one_of'):
                alternatives = getattr(schema, composition_field)
                for index, alternative in enumerate(alternatives or []):
                    names.update(
                        one_of_property_names(
                            alternative,
                            f'{context} {composition_field}[{index}]',
                            component_stack,
                        )
                    )
            return names

        def flatten_object(
            schema: OASchemaProperty,
            context: str,
            component_stack: tuple[str, ...],
        ) -> tuple[dict[str, OASchemaProperty], set[str]]:
            """Return merged properties and required names for one object composition.

            :param schema: Schema or reference participating in the composition.
            :type schema: OASchemaProperty
            :param context: Human-readable composition context for errors.
            :type context: str
            :param component_stack: Component names currently being expanded.
            :type component_stack: tuple[str, ...]
            :return: Merged properties and required field names.
            :rtype: tuple[dict[str, OASchemaProperty], set[str]]
            :raises ValueError: If the composition is invalid or cyclic.
            """
            if schema.ref:
                name = component_name(schema.ref, context)
                if name in component_stack:
                    cycle = ' -> '.join((*component_stack, name))
                    raise ValueError(f'{context}: allOf composition cycle detected: {cycle}')
                try:
                    referenced = self.components.schemas[name]
                except KeyError as error:
                    raise ValueError(f'{context}: allOf reference {schema.ref!r} could not be resolved') from error
                return flatten_object(referenced, f'{context} -> {name}', (*component_stack, name))

            if schema.type not in {None, 'object'} or (
                schema.type is None and schema.properties is None and schema.all_of is None
            ):
                raise ValueError(f'{context}: allOf alternatives must resolve to object schemas')

            properties: dict[str, OASchemaProperty] = {}
            required = set(schema.required or [])
            for prop_name, prop in schema.properties.items() if schema.properties else ():
                merge_property(properties, prop_name, prop, context)

            omitted_one_of_properties: list[tuple[str, set[str]]] = []
            one_of_metadata_fields = {'one_of', 'description', 'title', 'example', 'examples', 'deprecated'}
            for index, alternative in enumerate(schema.all_of or []):
                alternative_context = f'{context} allOf[{index}]'
                if alternative.one_of is not None:
                    # This is an allOf intersection branch, not an alternative object to emit.
                    # The supported case carries only a oneOf validation condition and metadata.
                    unexpected_fields = sorted(alternative.model_fields_set - one_of_metadata_fields)
                    if unexpected_fields:
                        raise ValueError(
                            f'{alternative_context}: only constraint-only oneOf alternatives may be omitted; '
                            f'unexpected fields: {", ".join(unexpected_fields)}'
                        )
                    if not alternative.one_of:
                        raise ValueError(f'{alternative_context}: oneOf must contain at least one alternative')
                    mentioned_properties: set[str] = set()
                    for one_of_index, option in enumerate(alternative.one_of):
                        mentioned_properties.update(
                            one_of_property_names(
                                option,
                                f'{alternative_context} oneOf[{one_of_index}]',
                                component_stack,
                            )
                        )
                    omitted_one_of_properties.append((alternative_context, mentioned_properties))
                    continue

                alternative_properties, alternative_required = flatten_object(
                    alternative,
                    alternative_context,
                    component_stack,
                )
                for prop_name, prop in alternative_properties.items():
                    merge_property(properties, prop_name, prop, context)
                required.update(alternative_required)

            for omitted_context, mentioned_properties in omitted_one_of_properties:
                # Keep omitting the logical condition only when every field it mentions already
                # exists in the merged object shape; otherwise dropping it would hide SDK fields.
                new_properties = sorted(mentioned_properties - properties.keys())
                if new_properties:
                    raise ValueError(
                        f'{omitted_context}: omitted oneOf alternatives introduce properties not declared '
                        f'by the object schema: {", ".join(new_properties)}'
                    )
            return properties, required

        for schema_name, schema in self.components.schemas.items():
            if schema.all_of is None:
                continue
            properties, required = flatten_object(schema, f'Schema {schema_name!r}', (schema_name,))
            schema.type = 'object'
            schema.properties = properties
            schema.required = sorted(required)
            schema.all_of = None
        return

    def unify_one_of_schemas(self) -> None:
        """
        Normalize ``oneOf`` and object-shaped ``anyOf`` schemas in-place.

        For every schema with ``oneOf`` or ``anyOf`` this method:

        1. Validates that no incompatible schema-defining fields are set. A redundant
           ``type: object`` is accepted.
        2. For object schemas with sibling ``properties`` or ``required``, keeps that declared
           shape, adds properties mentioned only by alternatives as optional fields, and omits the
           union constraint.
        3. Otherwise, dereferences component ``oneOf`` alternatives and accepts inline object alternatives.
        4. Computes the union of all properties across pure union alternatives.
        5. Marks a property as *required* only when it is required in **every** alternative.
        6. For enum-typed properties, merges the enum value lists across all alternatives
           that carry that property, preserving original order with duplicates removed.
        7. Replaces ``one_of`` with the unified ``type='object'`` / ``properties`` / ``required``
           representation on the schema object so that downstream codegen sees a normal object.

        Nested compositions and pure ``anyOf`` schemas are left intact for the type resolver. Pure
        component-level ``oneOf`` declarations must contain only object schemas so this compatibility
        normalization cannot silently change a primitive or array union into an object. Logical
        ``oneOf``, ``anyOf``, and ``not`` constraints are omitted for object-shaped siblings because
        generated SDK models do not implement JSON Schema logic. Alternative-only fields are made
        optional and their enum restrictions are dropped.

        This specifically handles object schemas such as organization schedule events, where the
        top-level ``properties`` and ``required`` fields define the SDK model while sibling
        ``oneOf``/``anyOf``/``not`` schemas describe conditional request validity. For example,
        timed and all-day event branches constrain ``allDayEnabled`` and the time fields; weekly
        recurrence branches constrain which weekday is true. The generated model retains those
        fields and their declared base types, but does not claim to enforce those conditions.

        :return: None.
        :raises ValueError: If a component-level union is empty, contains a non-object
            alternative, has conflicting alternative property definitions, has an unresolved
            reference, or is combined with unsupported schema-defining fields.
        """

        def ref_to_schema_name(ref: str) -> str:
            ref_match = re.match(r'^#/components/schemas/(.+)$', ref)
            return ref_match.group(1) if ref_match else ref

        for schema_name, schema in self.components.schemas.items():
            composition_field = next(
                (field for field in ('one_of', 'any_of') if getattr(schema, field) is not None),
                None,
            )
            if composition_field is None:
                continue
            composition_name = 'oneOf' if composition_field == 'one_of' else 'anyOf'
            alternatives = getattr(schema, composition_field)

            if not alternatives:
                raise ValueError(f'Schema {schema_name!r}: top-level {composition_name} must contain alternatives')

            # A declared property map or required list distinguishes a base object shape from a
            # pure union, whose fields must continue to be derived from its alternatives below.
            object_shape_siblings = schema.properties is not None or 'required' in schema.model_fields_set
            if object_shape_siblings:
                if schema.type not in {None, 'object'}:
                    raise ValueError(
                        f'Schema {schema_name!r}: {composition_name} object siblings require type "object" '
                        'or an omitted type'
                    )

                # Existing properties and required fields are the generated object shape. Keep
                # them verbatim and drop only the logical composition constraints: the generated
                # Pydantic model has no validators corresponding to JSON Schema oneOf/anyOf/not.
                allowed_shape_fields = {
                    'default',
                    'deprecated',
                    'description',
                    'discriminator',
                    'example',
                    'examples',
                    'nullable',
                    'not_',
                    composition_field,
                    'properties',
                    'read_only',
                    'required',
                    'title',
                    'type',
                }
                unsupported_fields = sorted(
                    field
                    for field in schema.model_fields_set - allowed_shape_fields
                    if getattr(schema, field) is not None
                )
                if unsupported_fields:
                    raise ValueError(
                        f'Schema {schema_name!r}: object {composition_name} cannot be omitted when other '
                        'schema-defining '
                        f'fields are set: {", ".join(unsupported_fields)}'
                    )

                sibling_shape_properties = {
                    name: prop.model_copy(deep=True) for name, prop in (schema.properties or {}).items()
                }
                declared_property_names = set(sibling_shape_properties)
                composition_schema_names: list[str] = []
                for index, option in enumerate(alternatives):
                    if option.ref:
                        try:
                            referenced_schema = self.get_schema(option.ref)
                        except KeyError as error:
                            raise ValueError(
                                f'Schema {schema_name!r}: {composition_name} reference {option.ref!r} '
                                'could not be resolved'
                            ) from error
                        composition_schema_names.append(ref_to_schema_name(option.ref))
                    else:
                        referenced_schema = option
                        composition_schema_names.append(f'<inline:{index}>')

                    has_object_keywords = referenced_schema.properties is not None or (
                        'required' in referenced_schema.model_fields_set
                    )
                    if schema.type == 'object' and referenced_schema.not_ is not None:
                        # A not-only branch is ambiguous without context. Under an explicitly
                        # object-typed parent, it still constrains that object even though it does
                        # not repeat properties or required names.
                        has_object_keywords = True
                    if referenced_schema.type not in {None, 'object'} or (
                        referenced_schema.type is None and not has_object_keywords
                    ):
                        raise ValueError(
                            f'Schema {schema_name!r}: {composition_name} alternatives must be object schemas '
                            'or omit type '
                            'while declaring properties or required'
                        )
                    for prop_name, prop in (referenced_schema.properties or {}).items():
                        if prop_name in declared_property_names:
                            # The parent definition supplies the stable SDK field type; an enum on
                            # an alternative is only a branch-specific validation restriction.
                            continue
                        # Preserve a new field's base type so it remains representable in the SDK,
                        # but drop its branch-local enum because the parent no longer enforces which
                        # union branch was selected. Do not add alternative.required names below:
                        # branch-only fields must remain optional in the combined object model.
                        optional_property = prop.model_copy(deep=True)
                        if optional_property.enum is not None:
                            if (
                                optional_property.type is None
                                and optional_property.enum
                                and all(type(enum_value) is bool for enum_value in optional_property.enum)
                            ):
                                optional_property.type = 'boolean'
                            optional_property.enum = None
                        existing = sibling_shape_properties.get(prop_name)
                        if existing is not None:
                            if existing.model_dump(by_alias=True, exclude_none=True) != optional_property.model_dump(
                                by_alias=True, exclude_none=True
                            ):
                                raise ValueError(
                                    f'Schema {schema_name!r}: conflicting {composition_name} definitions for '
                                    f'property {prop_name!r}'
                                )
                        else:
                            sibling_shape_properties[prop_name] = optional_property

                log.info(
                    'unify_object_union_schemas: schema_name=%s omitted_%s_refs=%s retained_properties=%s',
                    schema_name,
                    composition_name,
                    sorted(composition_schema_names),
                    list(sibling_shape_properties),
                )
                schema.type = 'object'
                schema.properties = sibling_shape_properties
                # Required fields are intentionally left as declared on the parent schema.
                schema.not_ = None
                setattr(schema, composition_field, None)
                continue

            # Pure anyOf components remain unions and are resolved by the code generator.
            if composition_field == 'any_of':
                continue

            one_of_alternatives = schema.one_of
            if one_of_alternatives is None:
                raise ValueError(f'Schema {schema_name!r}: top-level oneOf must contain alternatives')

            # A redundant ``type: object`` is compatible with the object-only flattening.
            allowed_fields = {
                'default',
                'deprecated',
                'description',
                'discriminator',
                'example',
                'examples',
                'not_',
                'nullable',
                'one_of',
                'read_only',
                'title',
            }
            if schema.type == 'object':
                allowed_fields.add('type')
            disallowed_fields = sorted(schema.model_fields_set - allowed_fields)
            if disallowed_fields:
                raise ValueError(
                    f'Schema {schema_name!r}: one_of cannot be unified when other fields are set: '
                    f'{", ".join(disallowed_fields)}'
                )

            # --- 1. Resolve references and validate inline alternatives ---
            referenced: list[OASchemaProperty] = []
            one_of_schema_names: list[str] = []
            for index, option in enumerate(one_of_alternatives):
                if option.ref:
                    try:
                        referenced_schema = self.get_schema(option.ref)
                    except KeyError as error:
                        raise ValueError(
                            f'Schema {schema_name!r}: oneOf reference {option.ref!r} could not be resolved'
                        ) from error
                    one_of_schema_names.append(ref_to_schema_name(option.ref))
                else:
                    referenced_schema = option
                    one_of_schema_names.append(f'<inline:{index}>')
                if referenced_schema.type != 'object':
                    raise ValueError(f'Schema {schema_name!r}: top-level oneOf alternatives must all be object schemas')
                referenced.append(referenced_schema)

            # --- 2. Collect all property names ---
            all_names: list[str] = []
            seen: set[str] = set()
            for ref_schema in referenced:
                for name in ref_schema.properties or {}:
                    if name not in seen:
                        all_names.append(name)
                        seen.add(name)

            # --- 3. Merge properties ---
            merged_properties: dict[str, OASchemaProperty] = {}
            for prop_name in all_names:
                instances: list[OASchemaProperty] = [
                    ref_schema.properties[prop_name]
                    for ref_schema in referenced
                    if ref_schema.properties and prop_name in ref_schema.properties
                ]
                if len(instances) == 1:
                    merged_properties[prop_name] = instances[0].model_copy(deep=True)
                else:
                    # Start with a deep copy of the first occurrence.
                    merged = instances[0].model_copy(deep=True)
                    # If property carries enum values, union them while preserving order.
                    if merged.enum is not None:
                        merged_enum: list[str | int] = list(merged.enum)  # type: ignore[arg-type]
                        seen_enum: set[str | int] = set(merged_enum)
                        for other in instances[1:]:
                            for ev in other.enum or []:
                                if ev not in seen_enum:
                                    merged_enum.append(ev)  # type: ignore[arg-type]
                                    seen_enum.add(ev)  # type: ignore[arg-type]
                        merged.enum = merged_enum  # type: ignore[assignment]
                    merged_properties[prop_name] = merged

            # --- 4. Required = intersection across all referenced schemas ---
            if referenced:
                required_in_all: set[str] = set(referenced[0].required or [])
                for ref_schema in referenced[1:]:
                    required_in_all &= set(ref_schema.required or [])
            else:
                required_in_all = set()

            # --- 5. Update the schema in-place ---
            log.info(
                'unify_one_of_schemas: schema_name=%s one_of_refs=%s merged_properties=%s',
                schema_name,
                sorted(one_of_schema_names),
                list(merged_properties.keys()),
            )

            schema.type = 'object'
            schema.properties = merged_properties
            schema.required = sorted(required_in_all)
            schema.one_of = None
        return
