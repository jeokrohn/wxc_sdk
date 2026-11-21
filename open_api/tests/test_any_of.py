"""
Tests for parsing and generating OpenAPI ``anyOf`` schemas.
"""

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, cast

import pytest
from pydantic import ValidationError

from open_api.open_api_code_generator import OACodeGenerator  # type: ignore[import-untyped]
from open_api.open_api_model import OASchemaProperty, OASpec  # type: ignore[import-untyped]
from open_api.open_api_sources import OpenApiSpecInfo  # type: ignore[import-untyped]


def _base_spec(schemas: dict[str, Any]) -> dict[str, Any]:
    """
    Build a minimal OpenAPI document for ``anyOf`` generation tests.

    :param schemas: Component schemas to include in the document.
    :type schemas: dict[str, Any]
    :return: Minimal OpenAPI document using the supplied schemas.
    :rtype: dict[str, Any]
    """
    return {
        'openapi': '3.0.3',
        'info': {
            'title': 'AnyOf Test',
            'version': 'v1',
            'description': 'Spec used to verify anyOf parsing and generation.',
        },
        'servers': [{'url': 'https://example.test/v1'}],
        'paths': {
            '/combined': {
                'get': {
                    'summary': 'Get combined response',
                    'operationId': 'getCombinedResponse',
                    'description': 'Return all anyOf test shapes.',
                    'responses': {
                        '200': {
                            'description': 'OK',
                            'content': {
                                'application/json': {
                                    'schema': {'$ref': '#/components/schemas/CombinedResponse'},
                                },
                            },
                        },
                    },
                },
            },
        },
        'components': {'schemas': schemas},
    }


def _any_of_schemas() -> dict[str, Any]:
    """
    Return schemas covering referenced, inline, nested, and primitive ``anyOf`` shapes.

    :return: Component schemas used by the generation tests.
    :rtype: dict[str, Any]
    """
    return {
        'AvailableSegment': {
            'type': 'object',
            'required': ['available'],
            'properties': {'available': {'type': 'boolean'}},
        },
        'UnavailableSegment': {
            'type': 'object',
            'required': ['reason'],
            'properties': {'reason': {'type': 'string'}},
        },
        'CombinedResponse': {
            'type': 'object',
            'properties': {
                'segments': {
                    'type': 'array',
                    'items': {
                        'anyOf': [
                            {'$ref': '#/components/schemas/AvailableSegment'},
                            {'$ref': '#/components/schemas/UnavailableSegment'},
                            {'$ref': '#/components/schemas/AvailableSegment'},
                        ],
                    },
                },
                'payload': {
                    'anyOf': [
                        {
                            'type': 'object',
                            'required': ['plainText'],
                            'properties': {'plainText': {'type': 'string'}},
                        },
                        {
                            'type': 'object',
                            'required': ['attachmentId'],
                            'properties': {'attachmentId': {'type': 'string'}},
                        },
                    ],
                },
                'choice': {
                    'anyOf': [
                        {
                            'anyOf': [
                                {'type': 'string'},
                                {'type': 'integer'},
                            ],
                        },
                        {'type': 'boolean'},
                    ],
                },
                'status': {
                    'anyOf': [
                        {'type': 'string', 'enum': ['available']},
                        {'type': 'string', 'enum': ['unavailable']},
                    ],
                },
            },
        },
    }


def _build_generator(spec_data: dict[str, Any], temp_dir: Path) -> OACodeGenerator:
    """
    Build and normalize a generator for a temporary OpenAPI document.

    :param spec_data: OpenAPI document to load.
    :type spec_data: dict[str, Any]
    :param temp_dir: Temporary directory in which to write the input specification.
    :type temp_dir: pathlib.Path
    :return: Normalized OpenAPI code generator.
    :rtype: OACodeGenerator
    """
    spec_path = temp_dir / 'spec.json'
    spec_path.write_text(json.dumps(spec_data))
    code_gen = OACodeGenerator()
    code_gen.add_open_api_spec(
        OpenApiSpecInfo(api_name='any-of-test', base_path=str(temp_dir), spec_path=str(spec_path), version='v1')
    )
    code_gen.cleanup()
    return code_gen


def _generate_source(spec_data: dict[str, Any], temp_dir: Path) -> str:
    """
    Generate Python source for a temporary OpenAPI document.

    :param spec_data: OpenAPI document to generate.
    :type spec_data: dict[str, Any]
    :param temp_dir: Temporary directory in which to write the input specification.
    :type temp_dir: pathlib.Path
    :return: Generated Python source.
    :rtype: str
    """
    return cast(str, _build_generator(spec_data, temp_dir).source(with_example=False))


def _import_generated_source(source: str, temp_dir: Path) -> ModuleType:
    """
    Import generated source as a temporary Python module.

    :param source: Generated Python source to import.
    :type source: str
    :param temp_dir: Temporary directory in which to write the generated module.
    :type temp_dir: pathlib.Path
    :return: Imported generated module.
    :rtype: types.ModuleType
    :raises RuntimeError: If Python cannot create an import specification for the module.
    """
    module_name = 'generated_any_of_test'
    source_path = temp_dir / f'{module_name}.py'
    source_path.write_text(source)
    module_spec = importlib.util.spec_from_file_location(module_name, source_path)
    if module_spec is None or module_spec.loader is None:
        raise RuntimeError(f'Could not create an import specification for {source_path}')
    module = importlib.util.module_from_spec(module_spec)
    sys.modules[module_name] = module
    try:
        module_spec.loader.exec_module(module)
    finally:
        sys.modules.pop(module_name, None)
    return module


def test_parser_accepts_nested_any_of_alternatives() -> None:
    """
    Verify complete nested Schema Objects are retained when parsing ``anyOf``.

    :return: None.
    """
    prop = OASchemaProperty.model_validate(
        {
            'anyOf': [
                {'$ref': '#/components/schemas/AvailableSegment'},
                {
                    'type': 'array',
                    'items': {
                        'anyOf': [
                            {'type': 'string'},
                            {'type': 'integer'},
                        ],
                    },
                },
            ],
        }
    )

    assert prop.any_of is not None
    assert prop.any_of[0].ref == '#/components/schemas/AvailableSegment'
    assert prop.any_of[1].items is not None
    assert prop.any_of[1].items.any_of is not None
    assert [option.type for option in prop.any_of[1].items.any_of] == ['string', 'integer']


def test_unify_any_of_with_object_siblings_keeps_declared_shape() -> None:
    """Keep object fields and required names while omitting sibling ``anyOf`` constraints.

    :return: None.
    :rtype: None
    """
    spec = OASpec.model_validate(
        _base_spec(
            {
                'CombinedResponse': {
                    'type': 'object',
                    'required': ['name'],
                    'properties': {
                        'name': {'type': 'string'},
                        'monday': {'type': 'boolean'},
                    },
                    'anyOf': [
                        # The parent declares monday as bool; this branch narrows it to true and
                        # introduces mondayLabel, which must survive as an optional shape field.
                        {
                            'required': ['monday', 'mondayLabel'],
                            'properties': {
                                'monday': {'enum': [True]},
                                'mondayLabel': {'type': 'string', 'enum': ['Monday']},
                            },
                        },
                        # This constraint-only branch is valid in the context of the object parent,
                        # even though it has no type, properties, or required list of its own.
                        {'not': {'required': ['monday']}},
                    ],
                    # The converter's generated ApiModel has no JSON Schema validator for this rule.
                    'not': {'required': ['monday']},
                },
            }
        )
    )

    spec.unify_all_of_schemas()
    spec.unify_one_of_schemas()

    response = spec.components.schemas['CombinedResponse']
    assert response.type == 'object'
    assert response.any_of is None
    assert response.not_ is None
    assert response.required == ['name']
    assert list(response.properties or {}) == ['name', 'monday', 'mondayLabel']
    assert response.properties is not None
    assert response.properties['monday'].enum is None
    assert response.properties['mondayLabel'].type == 'string'
    assert response.properties['mondayLabel'].enum is None


def test_generator_emits_object_fields_with_any_of_siblings(tmp_path: Path) -> None:
    """Generate the declared object model and ignore its sibling ``anyOf`` constraint.

    :param tmp_path: Pytest-provided temporary directory.
    :type tmp_path: pathlib.Path
    :return: None.
    :rtype: None
    """
    spec = _base_spec(
        {
            'CombinedResponse': {
                'type': 'object',
                'properties': {
                    'monday': {'type': 'boolean'},
                    'tuesday': {'type': 'boolean'},
                },
                'anyOf': [
                    {'required': ['monday'], 'properties': {'monday': {'enum': [True]}}},
                    {'required': ['tuesday'], 'properties': {'tuesday': {'enum': [True]}}},
                ],
            },
        }
    )

    source = _generate_source(spec, tmp_path)

    assert 'monday: Optional[bool] = None' in source
    assert 'tuesday: Optional[bool] = None' in source


@pytest.mark.parametrize(
    'schema',
    [
        {'type': 'boolean', 'enum': [True]},
        {'type': 'boolean', 'enum': [False, True]},
        {'enum': [True]},
        {'enum': [False]},
    ],
)
def test_parser_accepts_boolean_enums(schema: dict[str, Any]) -> None:
    """
    Verify explicitly typed and type-inferred boolean enum schemas are accepted.

    :param schema: Boolean enum schema to validate.
    :type schema: dict[str, Any]
    :return: None.
    :rtype: None
    """
    prop = OASchemaProperty.model_validate(schema)

    assert prop.enum is not None
    assert all(type(value) is bool for value in prop.enum)


@pytest.mark.parametrize(
    'schema',
    [
        {'enum': [True, 'enabled']},
        {'enum': [True, 1]},
        {'type': 'string', 'enum': [True]},
        {'type': 'integer', 'enum': [False]},
        {'type': 'boolean', 'enum': [1]},
        {'type': 'boolean', 'enum': ['true']},
    ],
)
def test_parser_rejects_mixed_or_mismatched_boolean_enums(schema: dict[str, Any]) -> None:
    """
    Verify boolean enum members cannot be mixed with or declared as other scalar types.

    :param schema: Invalid boolean enum schema to validate.
    :type schema: dict[str, Any]
    :return: None.
    :rtype: None
    """
    with pytest.raises(ValidationError):
        OASchemaProperty.model_validate(schema)


def test_generator_emits_boolean_enums_as_bool(tmp_path: Path) -> None:
    """
    Verify explicit, inferred, and composed boolean enums generate Python ``bool`` fields.

    :param tmp_path: Pytest-provided temporary directory.
    :type tmp_path: pathlib.Path
    :return: None.
    :rtype: None
    """
    boolean_enum_schema = _base_spec(
        {
            'CombinedResponse': {
                'type': 'object',
                'properties': {
                    'explicit': {'type': 'boolean', 'enum': [True]},
                    'inferred': {'enum': [False]},
                    'choice': {'anyOf': [{'enum': [True]}, {'enum': [False]}]},
                },
            },
        }
    )

    code_gen = _build_generator(boolean_enum_schema, tmp_path)
    source = code_gen.source(with_example=False)

    assert 'explicit: Optional[bool] = None' in source
    assert 'inferred: Optional[bool] = None' in source
    assert 'choice: Optional[bool] = None' in source
    assert 'class CombinedResponseExplicit(str, Enum):' not in source
    assert 'class CombinedResponseInferred(str, Enum):' not in source
    assert 'class CombinedResponseChoiceAnyOf1(str, Enum):' not in source


def test_generator_emits_nested_unions_and_tracks_references(tmp_path: Path) -> None:
    """
    Verify referenced and recursively nested ``anyOf`` schemas generate stable unions.

    :param tmp_path: Pytest-provided temporary directory.
    :type tmp_path: pathlib.Path
    :return: None.
    """
    code_gen = _build_generator(_base_spec(_any_of_schemas()), tmp_path)
    source = code_gen.source(with_example=False)
    combined_response = code_gen.class_registry.get('CombinedResponse')
    assert combined_response is not None
    assert combined_response.attributes is not None
    attributes = {attribute.name: attribute for attribute in combined_response.attributes}

    assert 'segments: Optional[list[Union[AvailableSegment, UnavailableSegment]]] = None' in source
    assert 'payload: Optional[Union[CombinedResponsePayloadAnyOf1, CombinedResponsePayloadAnyOf2]] = None' in source
    assert 'choice: Optional[Union[Union[str, int], bool]] = None' in source
    assert 'status: Optional[str] = None' in source
    assert attributes['segments'].class_references == ('AvailableSegment', 'UnavailableSegment')
    assert attributes['payload'].class_references == (
        'CombinedResponsePayloadAnyOf1',
        'CombinedResponsePayloadAnyOf2',
    )


def test_inline_object_alternatives_have_deterministic_names(tmp_path: Path) -> None:
    """
    Verify inline ``anyOf`` objects receive stable owner-and-property-based names.

    :param tmp_path: Pytest-provided temporary directory.
    :type tmp_path: pathlib.Path
    :return: None.
    """
    source = _generate_source(_base_spec(_any_of_schemas()), tmp_path)

    assert 'class CombinedResponsePayloadAnyOf1(ApiModel):' in source
    assert 'class CombinedResponsePayloadAnyOf2(ApiModel):' in source


def test_generated_union_validates_referenced_and_inline_alternatives(tmp_path: Path) -> None:
    """
    Verify generated Pydantic models accept referenced and inline ``anyOf`` alternatives.

    :param tmp_path: Pytest-provided temporary directory.
    :type tmp_path: pathlib.Path
    :return: None.
    """
    source = _generate_source(_base_spec(_any_of_schemas()), tmp_path)
    generated = _import_generated_source(source, tmp_path)

    response = generated.CombinedResponse.model_validate(
        {
            'segments': [{'available': True}, {'reason': 'maintenance'}],
            'payload': {'attachmentId': 'attachment-1'},
            'choice': 42,
            'status': 'available',
        }
    )

    assert isinstance(response.segments[0], generated.AvailableSegment)
    assert isinstance(response.segments[1], generated.UnavailableSegment)
    assert isinstance(response.payload, generated.CombinedResponsePayloadAnyOf2)
    assert response.choice == 42
    assert response.status == 'available'


def test_same_primitive_any_of_retains_primitive_annotation(tmp_path: Path) -> None:
    """
    Verify same-type primitive alternatives preserve the legacy primitive annotation.

    :param tmp_path: Pytest-provided temporary directory.
    :type tmp_path: pathlib.Path
    :return: None.
    """
    source = _generate_source(_base_spec(_any_of_schemas()), tmp_path)

    assert 'status: Optional[str] = None' in source
    assert 'CombinedResponseStatusAnyOf' not in source


def test_empty_any_of_has_contextual_error(tmp_path: Path) -> None:
    """
    Verify an empty ``anyOf`` identifies its containing property.

    :param tmp_path: Pytest-provided temporary directory.
    :type tmp_path: pathlib.Path
    :return: None.
    """
    schemas = {
        'CombinedResponse': {
            'type': 'object',
            'properties': {'segments': {'anyOf': []}},
        },
    }

    with pytest.raises(ValueError, match=r'CombinedResponse\.segments.*anyOf.*at least one alternative'):
        _generate_source(_base_spec(schemas), tmp_path)


def test_any_of_rejects_schema_defining_siblings(tmp_path: Path) -> None:
    """
    Verify schema-defining siblings cannot silently override ``anyOf`` alternatives.

    :param tmp_path: Pytest-provided temporary directory.
    :type tmp_path: pathlib.Path
    :return: None.
    """
    schemas = {
        'CombinedResponse': {
            'type': 'object',
            'properties': {
                'segments': {
                    'type': 'string',
                    'anyOf': [
                        {'type': 'string'},
                        {'type': 'integer'},
                    ],
                },
            },
        },
    }

    with pytest.raises(ValueError, match=r'CombinedResponse\.segments.*anyOf.*schema-defining fields: type'):
        _generate_source(_base_spec(schemas), tmp_path)
