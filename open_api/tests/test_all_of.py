"""Regression tests for OpenAPI ``allOf`` normalization."""

from typing import Any

import pytest

from open_api.open_api_model import OASpec  # type: ignore[import-untyped]


def _spec_with_all_of_alternative(alternative: dict[str, Any]) -> OASpec:
    """Build an OpenAPI document with one object and one ``allOf`` alternative.

    :param alternative: Schema alternative to place in the object's ``allOf`` list.
    :type alternative: dict[str, Any]
    :return: Parsed OpenAPI document.
    :rtype: OASpec
    :raises pydantic.ValidationError: If the constructed OpenAPI document is invalid.
    """
    return OASpec.model_validate(
        {
            'openapi': '3.0.3',
            'info': {
                'title': 'allOf normalization test',
                'version': '1.0.0',
                'description': 'Fixture for allOf normalization tests.',
            },
            'servers': [{'url': 'https://example.test'}],
            'paths': {},
            'components': {
                'schemas': {
                    'Event': {
                        'type': 'object',
                        'required': ['enabled'],
                        'properties': {'enabled': {'type': 'boolean'}},
                        'allOf': [alternative],
                    },
                },
            },
        }
    )


def test_unify_all_of_omits_constraint_only_one_of() -> None:
    """Omit logical oneOf validation while retaining the surrounding object shape.

    :return: None.
    :rtype: None
    """
    spec = _spec_with_all_of_alternative(
        {
            'description': 'An event is either explicitly enabled or has no enabled field.',
            'oneOf': [
                {'required': ['enabled'], 'properties': {'enabled': {'enum': [True]}}},
                {'not': {'required': ['enabled']}},
            ],
        }
    )

    spec.unify_all_of_schemas()

    event = spec.components.schemas['Event']
    assert event.all_of is None
    assert event.required == ['enabled']
    assert list(event.properties or {}) == ['enabled']


def test_unify_all_of_rejects_one_of_with_new_properties() -> None:
    """Reject omitted oneOf constraints that would add fields to the generated model.

    :return: None.
    :rtype: None
    """
    spec = _spec_with_all_of_alternative(
        {
            'description': 'An event variant.',
            'oneOf': [
                {
                    'properties': {
                        'enabled': {'enum': [True]},
                        'newValue': {'type': 'string'},
                    }
                },
            ],
        }
    )

    with pytest.raises(ValueError, match='introduce properties not declared.*newValue'):
        spec.unify_all_of_schemas()


def test_unify_all_of_rejects_one_of_alternative_with_schema_siblings() -> None:
    """Reject oneOf alternatives that carry fields beyond composition metadata.

    :return: None.
    :rtype: None
    """
    spec = _spec_with_all_of_alternative(
        {
            'description': 'Object schema mixed with a oneOf constraint.',
            'properties': {'enabled': {'type': 'boolean'}},
            'oneOf': [{'properties': {'enabled': {'enum': [True]}}}],
        }
    )

    with pytest.raises(ValueError, match='only constraint-only oneOf alternatives may be omitted'):
        spec.unify_all_of_schemas()


def test_unify_all_of_still_rejects_non_object_alternatives() -> None:
    """Keep rejecting scalar allOf alternatives outside the supported omission case.

    :return: None.
    :rtype: None
    """
    spec = _spec_with_all_of_alternative({'type': 'string'})

    with pytest.raises(ValueError, match='allOf alternatives must resolve to object schemas'):
        spec.unify_all_of_schemas()
