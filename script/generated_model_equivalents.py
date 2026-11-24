#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11,<3.14"
# ///
"""Find existing SDK model and enum candidates for generated OpenAPI types.

The report is a source-level candidate inventory, not a semantic equivalence
decision. It compares model field names, annotations, aliases, requiredness,
defaults, and inherited declarations, and compares enum member names/values.
Operation context and descriptions still need human review before reusing or
adding a type.
"""

from __future__ import annotations

import argparse
import ast
import json
import subprocess
import sys
from argparse import Namespace
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from script.sdk_sync.ir import ModuleIR, extract, extract_from_text

# Source scanning intentionally avoids importing SDK modules. Generated files
# and partially edited SDK modules may not be import-safe while this tool runs.
SDK_SKIP_FILES = {'all_types.py', 'as_api.py', 'as_mpe.py', 'as_rest.py'}
MODEL_ROOT_NAMES = {'ApiModel', 'ApiModelWithErrors'}
BUILTIN_TYPE_NAMES = {
    'Any',
    'bool',
    'bytes',
    'datetime',
    'dict',
    'float',
    'int',
    'list',
    'None',
    'set',
    'str',
    'tuple',
}


@dataclass(frozen=True)
class SourceFieldShape:
    """Source-level details that affect a model field's wire shape.

    :param name: Python field name.
    :param annotation: Source type annotation.
    :param alias: Explicit serialization alias, if present.
    :param required: Whether the source declaration has no default.
    :param default: Source spelling of the field default.
    :param field_options: Sorted explicit options passed to ``Field``.
    """

    name: str
    annotation: str
    alias: str | None
    required: bool
    default: str | None
    field_options: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class SourceClassShape:
    """AST-level class description before ApiModel inheritance is resolved.

    :param name: Class name.
    :param bases: Source base expressions.
    :param local_fields: Local model field names in declaration order.
    :param local_field_annotations: Source annotations for local fields.
    :param local_field_shapes: Alias, default, and metadata for local fields.
    :param path: Source path.
    :param module: Dotted source module name.
    :param lineno: One-based class line number.
    """

    name: str
    bases: tuple[str, ...]
    local_fields: tuple[str, ...]
    local_field_annotations: dict[str, str]
    local_field_shapes: dict[str, SourceFieldShape]
    path: Path
    module: str
    lineno: int


@dataclass(frozen=True)
class SourceModelInfo:
    """Resolved ApiModel-like class with inherited fields merged.

    :param name: Class name.
    :param field_names: Effective local and inherited field names.
    :param field_annotations: Effective field annotations.
    :param field_shapes: Effective field-level wire metadata.
    :param path: Source path.
    :param module: Dotted source module name.
    :param lineno: One-based class line number.
    """

    name: str
    field_names: frozenset[str]
    field_annotations: dict[str, str]
    field_shapes: dict[str, SourceFieldShape]
    path: Path
    module: str
    lineno: int

    @property
    def field_count(self) -> int:
        """Return the number of effective Python model fields.

        :return: Count of merged field names.
        :rtype: int
        """
        return len(self.field_names)

    @property
    def import_path(self) -> str:
        """Return the importable module and class reference.

        :return: Dotted import path for the model class.
        :rtype: str
        """
        return f'{self.module}.{self.name}' if self.module else self.name


@dataclass(frozen=True)
class GeneratedSupersetCandidate:
    """SDK model whose fields strictly contain a generated model's fields."""

    model: SourceModelInfo
    extra_fields: frozenset[str]


@dataclass(frozen=True)
class GeneratedModelMatch:
    """Comparison result for one generated model.

    :param generated: Generated model declaration.
    :param candidates: SDK models with the same field-name set.
    :param superset_candidates: SDK candidates with compatible extra fields.
    :param generated_candidates: Candidate declarations from other selected stubs.
    """

    generated: SourceModelInfo
    candidates: tuple[SourceModelInfo, ...]
    superset_candidates: tuple[GeneratedSupersetCandidate, ...] = ()
    generated_candidates: tuple[SourceModelInfo, ...] = ()

    @property
    def status(self) -> str:
        """Return the match category for the generated model.

        :return: ``matched``, ``superset``, or ``no_match``.
        :rtype: str
        """
        if self.candidates:
            return 'matched'
        if self.generated_candidates:
            return 'cross_stub_candidate'
        if self.superset_candidates:
            return 'superset'
        return 'no_match'


@dataclass(frozen=True)
class SourceEnumInfo:
    """Source-level enum members and their wire values.

    :param name: Enum class name.
    :param members: Member names and rendered wire values.
    :param path: Source path.
    :param module: Dotted source module name.
    :param lineno: One-based class line number.
    """

    name: str
    members: tuple[tuple[str, str], ...]
    path: Path
    module: str
    lineno: int

    @property
    def import_path(self) -> str:
        """Return the importable module and enum reference.

        :return: Dotted import path for the enum.
        :rtype: str
        """
        return f'{self.module}.{self.name}' if self.module else self.name

    @property
    def values(self) -> frozenset[str]:
        """Return the enum's wire values without member-name distinctions.

        :return: Immutable set of rendered enum values.
        :rtype: frozenset[str]
        """
        return frozenset(value for _, value in self.members)


@dataclass(frozen=True)
class GeneratedEnumMatch:
    """SDK and cross-stub enum candidates for one generated enum.

    :param generated: Generated enum declaration.
    :param sdk_candidates: SDK enums with the same wire-value set.
    :param generated_candidates: Matching enums from other selected stubs.
    """

    generated: SourceEnumInfo
    sdk_candidates: tuple[SourceEnumInfo, ...]
    generated_candidates: tuple[SourceEnumInfo, ...]


@dataclass(frozen=True)
class GeneratedAnalysisResult:
    """Full generated-file analysis result plus summary metadata.

    :param generated_file: First generated file in the analysis.
    :param sdk_root: SDK source tree that was scanned.
    :param base_ref: Git ref used for changed/added filtering.
    :param added_only: Whether analysis is limited to newly added declarations.
    :param generated_total: Number of analyzed generated models.
    :param sdk_models_total: Number of SDK model declarations indexed.
    :param sdk_files_scanned: Number of SDK source files scanned.
    :param matches: Generated model candidate records.
    :param generated_enums: Generated enums selected for analysis.
    :param enum_matches: Generated enum candidate records.
    :param generated_files: All selected generated files.
    """

    generated_file: Path
    sdk_root: Path
    base_ref: str
    added_only: bool
    generated_total: int
    sdk_models_total: int
    sdk_files_scanned: int
    matches: tuple[GeneratedModelMatch, ...]
    generated_enums: tuple[SourceEnumInfo, ...] = ()
    enum_matches: tuple[GeneratedEnumMatch, ...] = ()
    generated_files: tuple[Path, ...] = ()

    @property
    def matched_total(self) -> int:
        """Return how many generated models have exact SDK matches.

        :return: Exact-match model count.
        :rtype: int
        """
        return sum(1 for match in self.matches if match.candidates)

    @property
    def superset_total(self) -> int:
        """Return how many generated models only have superset matches.

        :return: Superset-only model count.
        :rtype: int
        """
        return sum(1 for match in self.matches if not match.candidates and match.superset_candidates)

    @property
    def unmatched_total(self) -> int:
        """Return how many generated models have no SDK candidate.

        :return: Unmatched model count.
        :rtype: int
        """
        return sum(1 for match in self.matches if match.status == 'no_match')


def _base_names(node: ast.ClassDef) -> tuple[str, ...]:
    """Return source strings for class bases.

    :param node: Class AST node to inspect.
    :type node: ast.ClassDef
    :return: Base-class expressions as Python source snippets.
    :rtype: tuple[str, ...]
    """
    out: list[str] = []
    for base in node.bases:
        try:
            out.append(ast.unparse(base))
        except Exception:
            out.append('?')
    return tuple(out)


def _final_name(base: str) -> str:
    """Return the unqualified name from a base-class expression.

    :param base: Base-class expression such as ``module.Base``.
    :type base: str
    :return: Final dotted-name component.
    :rtype: str
    """
    return base.rsplit('.', maxsplit=1)[-1]


def _source_text(node: ast.AST | None) -> str | None:
    """Return stable source text for an expression when available.

    :param node: Expression node to render.
    :type node: ast.AST | None
    :return: Unparsed expression or ``None`` when no expression is present.
    :rtype: str | None
    """
    if node is None:
        return None
    try:
        return ast.unparse(node)
    except Exception:
        return '?'


def _field_shape(node: ast.AnnAssign) -> SourceFieldShape:
    """Extract wire-relevant Pydantic field metadata from an annotation.

    :param node: Annotated assignment representing a model field.
    :type node: ast.AnnAssign
    :return: Field name, annotation, alias, requiredness, and default.
    :rtype: SourceFieldShape
    """
    assert isinstance(node.target, ast.Name)
    name = node.target.id
    annotation = _source_text(node.annotation) or ''
    value = node.value
    alias = None
    default = None
    field_options: tuple[tuple[str, str], ...] = ()
    required = value is None

    if isinstance(value, ast.Call) and _final_name(_source_text(value.func) or '') == 'Field':
        keywords = {keyword.arg: keyword.value for keyword in value.keywords if keyword.arg is not None}
        field_options = tuple(sorted((name, _source_text(option) or '?') for name, option in keywords.items()))
        alias_node = keywords.get('alias') or keywords.get('serialization_alias')
        alias = _source_text(alias_node)
        default_node = keywords.get('default')
        if default_node is None and value.args:
            default_node = value.args[0]
        factory_node = keywords.get('default_factory')
        if factory_node is not None:
            default = f'default_factory={_source_text(factory_node)}'
            required = False
        elif default_node is not None:
            default = _source_text(default_node)
            required = default == '...'
        else:
            required = True
    elif value is not None:
        default = _source_text(value)
        required = default == '...'

    return SourceFieldShape(name, annotation, alias, required, default, field_options)


def _class_shapes_from_ir(module_ir: ModuleIR) -> list[SourceClassShape]:
    """Extract class shapes from a parsed module.

    :param module_ir: Intermediate representation produced by ``sdk_sync.ir``.
    :type module_ir: ModuleIR
    :return: Class shapes with local fields, annotations, bases, and location.
    :rtype: list[SourceClassShape]
    """
    source = module_ir.source_text
    tree = ast.parse(source)
    path = Path(module_ir.path)
    module = module_name_for_path(path)
    shapes: list[SourceClassShape] = []

    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        fields: list[str] = []
        field_annotations: dict[str, str] = {}
        field_shapes: dict[str, SourceFieldShape] = {}
        for child in node.body:
            if isinstance(child, ast.AnnAssign) and isinstance(child.target, ast.Name):
                field_name = child.target.id
                fields.append(field_name)
                try:
                    field_annotations[field_name] = ast.unparse(child.annotation)
                except Exception:
                    field_annotations[field_name] = ''
                field_shapes[field_name] = _field_shape(child)
        shapes.append(
            SourceClassShape(
                name=node.name,
                bases=_base_names(node),
                local_fields=tuple(fields),
                local_field_annotations=field_annotations,
                local_field_shapes=field_shapes,
                path=path,
                module=module,
                lineno=node.lineno,
            )
        )
    return shapes


def module_name_for_path(path: Path, package_root: Path | None = None) -> str:
    """Convert a Python source path to a dotted module path.

    :param path: Python file path.
    :type path: Path
    :param package_root: Directory used as the module path root.
    :type package_root: Path | None
    :return: Dotted import module name.
    :rtype: str
    """
    resolved = path.resolve()
    if package_root is None:
        package_root = REPO_ROOT
    try:
        rel = resolved.relative_to(package_root.resolve())
    except ValueError:
        try:
            rel = resolved.relative_to(package_root.resolve().parent)
        except ValueError:
            rel = path

    parts = list(rel.with_suffix('').parts)
    if parts and parts[-1] == '__init__':
        parts = parts[:-1]
    return '.'.join(parts)


def collect_enums_from_module_ir(module_ir: ModuleIR) -> list[SourceEnumInfo]:
    """Collect top-level enums and their literal wire values from source.

    :param module_ir: Parsed module source.
    :type module_ir: ModuleIR
    :return: Enums declared in the module.
    :rtype: list[SourceEnumInfo]
    """
    tree = ast.parse(module_ir.source_text)
    path = Path(module_ir.path)
    module = module_name_for_path(path)
    enums: list[SourceEnumInfo] = []
    for node in tree.body:
        if (
            not isinstance(node, ast.ClassDef)
            or node.name in {'Enum', 'SafeEnum'}
            or not any(_final_name(base) in {'Enum', 'SafeEnum'} for base in _base_names(node))
        ):
            continue
        members: list[tuple[str, str]] = []
        for child in node.body:
            target: ast.expr | None = None
            value: ast.expr | None = None
            if isinstance(child, ast.Assign) and len(child.targets) == 1:
                target, value = child.targets[0], child.value
            elif isinstance(child, ast.AnnAssign):
                target, value = child.target, child.value
            if isinstance(target, ast.Name) and value is not None and not target.id.startswith('_'):
                try:
                    rendered_value = repr(ast.literal_eval(value))
                except (ValueError, TypeError):
                    rendered_value = _source_text(value) or '?'
                members.append((target.id, rendered_value))
        enums.append(SourceEnumInfo(node.name, tuple(members), path, module, node.lineno))
    return enums


def collect_models_from_module_irs(
    module_irs: list[ModuleIR],
    package_root: Path | None = None,
) -> list[SourceModelInfo]:
    """Collect resolved ApiModel-like classes from module IRs.

    :param module_irs: Module representations to inspect.
    :type module_irs: list[ModuleIR]
    :param package_root: Optional package root for import path rendering.
    :type package_root: Path | None
    :return: Resolved source models with inherited fields merged.
    :rtype: list[SourceModelInfo]
    """
    shapes: list[SourceClassShape] = []
    for ir in module_irs:
        module_shapes = _class_shapes_from_ir(ir)
        if package_root is not None:
            module_shapes = [
                SourceClassShape(
                    name=shape.name,
                    bases=shape.bases,
                    local_fields=shape.local_fields,
                    local_field_annotations=shape.local_field_annotations,
                    local_field_shapes=shape.local_field_shapes,
                    path=shape.path,
                    module=module_name_for_path(shape.path, package_root),
                    lineno=shape.lineno,
                )
                for shape in module_shapes
            ]
        shapes.extend(module_shapes)
    return _resolve_model_shapes(shapes)


def _resolve_model_shapes(shapes: list[SourceClassShape]) -> list[SourceModelInfo]:
    """Resolve ApiModel inheritance and effective fields for class shapes.

    :param shapes: Raw class shapes collected from source files.
    :type shapes: list[SourceClassShape]
    :return: ApiModel-derived source models.
    :rtype: list[SourceModelInfo]
    """
    by_key: dict[tuple[Path, str], SourceClassShape] = {(shape.path, shape.name): shape for shape in shapes}
    by_name: dict[str, list[SourceClassShape]] = defaultdict(list)
    for shape in shapes:
        by_name[shape.name].append(shape)

    model_cache: dict[tuple[Path, str], bool] = {}
    field_cache: dict[tuple[Path, str], frozenset[str]] = {}
    annotation_cache: dict[tuple[Path, str], dict[str, str]] = {}
    field_shape_cache: dict[tuple[Path, str], dict[str, SourceFieldShape]] = {}

    def resolve_base(shape: SourceClassShape, base: str) -> SourceClassShape | None:
        """Resolve a base-class expression to a known class shape.

        :param shape: Class shape that declares the base.
        :type shape: SourceClassShape
        :param base: Base-class expression.
        :type base: str
        :return: Matching class shape, if it can be resolved unambiguously.
        :rtype: SourceClassShape | None
        """
        base_name = _final_name(base)
        local = by_key.get((shape.path, base_name))
        if local is not None:
            return local
        candidates = by_name.get(base_name, [])
        if len(candidates) == 1:
            return candidates[0]
        return None

    def is_model(shape: SourceClassShape, visiting: frozenset[tuple[Path, str]] = frozenset()) -> bool:
        """Return whether a class shape inherits from an SDK model root.

        :param shape: Class shape to classify.
        :type shape: SourceClassShape
        :param visiting: Recursion guard for inheritance cycles.
        :type visiting: frozenset[tuple[Path, str]]
        :return: ``True`` when the shape is ApiModel-derived.
        :rtype: bool
        """
        key = (shape.path, shape.name)
        if key in model_cache:
            return model_cache[key]
        if key in visiting:
            return False
        if shape.name in MODEL_ROOT_NAMES:
            model_cache[key] = True
            return True
        for base in shape.bases:
            base_name = _final_name(base)
            if base_name in MODEL_ROOT_NAMES:
                model_cache[key] = True
                return True
            parent = resolve_base(shape, base)
            if parent is not None and is_model(parent, visiting | {key}):
                model_cache[key] = True
                return True
        model_cache[key] = False
        return False

    def effective_fields(
        shape: SourceClassShape,
        visiting: frozenset[tuple[Path, str]] = frozenset(),
    ) -> frozenset[str]:
        """Return local and inherited field names for a model shape.

        :param shape: Model class shape to resolve.
        :type shape: SourceClassShape
        :param visiting: Recursion guard for inheritance cycles.
        :type visiting: frozenset[tuple[Path, str]]
        :return: Merged field-name set.
        :rtype: frozenset[str]
        """
        key = (shape.path, shape.name)
        if key in field_cache:
            return field_cache[key]
        if key in visiting:
            return frozenset(shape.local_fields)

        fields: set[str] = set()
        for base in shape.bases:
            parent = resolve_base(shape, base)
            if parent is not None and is_model(parent):
                fields.update(effective_fields(parent, visiting | {key}))
        fields.update(shape.local_fields)
        result = frozenset(fields)
        field_cache[key] = result
        return result

    def effective_annotations(
        shape: SourceClassShape,
        visiting: frozenset[tuple[Path, str]] = frozenset(),
    ) -> dict[str, str]:
        """Return local and inherited field annotation strings.

        :param shape: Model class shape to resolve.
        :type shape: SourceClassShape
        :param visiting: Recursion guard for inheritance cycles.
        :type visiting: frozenset[tuple[Path, str]]
        :return: Mapping from effective field name to annotation source.
        :rtype: dict[str, str]
        """
        key = (shape.path, shape.name)
        if key in annotation_cache:
            return annotation_cache[key]
        if key in visiting:
            return dict(shape.local_field_annotations)

        annotations: dict[str, str] = {}
        for base in shape.bases:
            parent = resolve_base(shape, base)
            if parent is not None and is_model(parent):
                annotations.update(effective_annotations(parent, visiting | {key}))
        annotations.update(shape.local_field_annotations)
        annotation_cache[key] = annotations
        return annotations

    def effective_field_shapes(
        shape: SourceClassShape,
        visiting: frozenset[tuple[Path, str]] = frozenset(),
    ) -> dict[str, SourceFieldShape]:
        """Return local and inherited Pydantic field metadata.

        :param shape: Model class shape to resolve.
        :type shape: SourceClassShape
        :param visiting: Recursion guard for inheritance cycles.
        :type visiting: frozenset[tuple[Path, str]]
        :return: Mapping from effective field name to source field shape.
        :rtype: dict[str, SourceFieldShape]
        """
        key = (shape.path, shape.name)
        if key in field_shape_cache:
            return field_shape_cache[key]
        if key in visiting:
            return dict(shape.local_field_shapes)

        field_shapes: dict[str, SourceFieldShape] = {}
        for base in shape.bases:
            parent = resolve_base(shape, base)
            if parent is not None and is_model(parent):
                field_shapes.update(effective_field_shapes(parent, visiting | {key}))
        field_shapes.update(shape.local_field_shapes)
        field_shape_cache[key] = field_shapes
        return field_shapes

    models: list[SourceModelInfo] = []
    for shape in shapes:
        if shape.name == 'ApiModel':
            continue
        if not is_model(shape):
            continue
        models.append(
            SourceModelInfo(
                name=shape.name,
                field_names=effective_fields(shape),
                field_annotations=effective_annotations(shape),
                field_shapes=effective_field_shapes(shape),
                path=shape.path,
                module=shape.module,
                lineno=shape.lineno,
            )
        )
    models.sort(key=lambda model: (model.path.as_posix(), model.lineno, model.name))
    return models


def should_scan_sdk_file(path: Path) -> bool:
    """Return whether an SDK source file should be included in the scan.

    :param path: Candidate Python source path.
    :type path: Path
    :return: ``True`` if the file belongs to SDK model source.
    :rtype: bool
    """
    if path.name in SDK_SKIP_FILES:
        return False
    if path.name.startswith('as_'):
        return False
    if path.name.startswith('test_'):
        return False
    if '__pycache__' in path.parts:
        return False
    if 'tests' in path.parts:
        return False
    return True


def collect_generated_models(generated_file: Path) -> list[SourceModelInfo]:
    """Collect generated ApiModel-like classes from one file.

    :param generated_file: Auto-generated Python source file.
    :type generated_file: Path
    :return: Generated models declared in the source file.
    :rtype: list[SourceModelInfo]
    """
    return collect_models_from_module_irs([extract(generated_file)], generated_file.parent)


def collect_sdk_enums(sdk_root: Path) -> tuple[list[SourceEnumInfo], int]:
    """Collect enums from every eligible SDK Python source file.

    :param sdk_root: SDK package root to scan.
    :type sdk_root: Path
    :return: SDK enum declarations and the number of scanned files.
    :rtype: tuple[list[SourceEnumInfo], int]
    """
    enums: list[SourceEnumInfo] = []
    files_scanned = 0
    for path in sorted(sdk_root.rglob('*.py')):
        if not should_scan_sdk_file(path):
            continue
        files_scanned += 1
        try:
            enums.extend(collect_enums_from_module_ir(extract(path)))
        except SyntaxError:
            continue
    return enums, files_scanned


def _class_source_segments(module_ir: ModuleIR) -> dict[str, str]:
    """Return top-level class declaration source, including comments in bodies.

    :param module_ir: Parsed module source.
    :type module_ir: ModuleIR
    :return: Mapping from class name to its source segment.
    :rtype: dict[str, str]
    """
    tree = ast.parse(module_ir.source_text)
    segments: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            segments[node.name] = ast.get_source_segment(module_ir.source_text, node) or ''
    return segments


def changed_class_names(generated_file: Path, base_ref: str = 'HEAD') -> set[str]:
    """Find classes added or changed in a generated file relative to a Git ref.

    :param generated_file: Current generated source file.
    :type generated_file: Path
    :param base_ref: Git ref to compare against.
    :type base_ref: str
    :return: Names of added or changed top-level classes.
    :rtype: set[str]
    """
    current_ir = extract(generated_file)
    current = _class_source_segments(current_ir)
    old_source = load_generated_source_at_ref(generated_file, base_ref)
    if old_source is None:
        return set(current)
    old_ir = extract_from_text(old_source, str(generated_file))
    previous = _class_source_segments(old_ir)
    return {name for name, source in current.items() if previous.get(name) != source}


def collect_sdk_models(sdk_root: Path) -> tuple[list[SourceModelInfo], int]:
    """Collect SDK ApiModel-like classes under an SDK package root.

    :param sdk_root: SDK package directory to scan.
    :type sdk_root: Path
    :return: Tuple of collected SDK models and scanned-file count.
    :rtype: tuple[list[SourceModelInfo], int]
    """
    module_irs: list[ModuleIR] = []
    files_scanned = 0
    for path in sorted(sdk_root.rglob('*.py')):
        if not should_scan_sdk_file(path):
            continue
        files_scanned += 1
        try:
            module_irs.append(extract(path))
        except SyntaxError:
            continue
    return collect_models_from_module_irs(module_irs, sdk_root.parent), files_scanned


def load_generated_source_at_ref(generated_file: Path, base_ref: str, repo_root: Path = REPO_ROOT) -> str | None:
    """Load a generated file's historical contents from Git.

    :param generated_file: Current generated source file.
    :type generated_file: Path
    :param base_ref: Git ref to read from.
    :type base_ref: str
    :param repo_root: Repository root for the ``git show`` invocation.
    :type repo_root: Path
    :return: File contents at the ref, or ``None`` if the blob is absent.
    :rtype: str | None
    """
    try:
        rel = generated_file.resolve().relative_to(repo_root.resolve())
        blob_path = rel.as_posix()
    except ValueError:
        blob_path = generated_file.as_posix()

    proc = subprocess.run(
        ['git', 'show', f'{base_ref}:{blob_path}'],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return None
    return proc.stdout


def filter_added_models(models: list[SourceModelInfo], generated_file: Path, base_ref: str) -> list[SourceModelInfo]:
    """Keep only models whose class names are absent from a base ref.

    :param models: Current generated models.
    :type models: list[SourceModelInfo]
    :param generated_file: Current generated source path.
    :type generated_file: Path
    :param base_ref: Git ref used as the previous version.
    :type base_ref: str
    :return: Models considered newly added.
    :rtype: list[SourceModelInfo]
    """
    old_source = load_generated_source_at_ref(generated_file, base_ref)
    if old_source is None:
        return models

    old_ir = extract_from_text(old_source, str(generated_file))
    old_models = collect_models_from_module_irs([old_ir], generated_file.parent)
    old_names = {model.name for model in old_models}
    return [model for model in models if model.name not in old_names]


def filter_added_enums(enums: list[SourceEnumInfo], generated_file: Path, base_ref: str) -> list[SourceEnumInfo]:
    """Keep only enums whose names are absent at a Git ref.

    :param enums: Current generated enums.
    :type enums: list[SourceEnumInfo]
    :param generated_file: Current generated source file.
    :type generated_file: Path
    :param base_ref: Git ref used for comparison.
    :type base_ref: str
    :return: Enums considered newly added.
    :rtype: list[SourceEnumInfo]
    """
    old_source = load_generated_source_at_ref(generated_file, base_ref)
    if old_source is None:
        return enums
    old_ir = extract_from_text(old_source, str(generated_file))
    old_names = {enum.name for enum in collect_enums_from_module_ir(old_ir)}
    return [enum for enum in enums if enum.name not in old_names]


def _strip_outer_optional(annotation: str) -> str:
    """Remove one outer optional wrapper from an annotation string.

    :param annotation: Annotation source string.
    :type annotation: str
    :return: Annotation without ``Optional`` or ``| None`` when present.
    :rtype: str
    """
    annotation = ''.join(annotation.split())
    if annotation.startswith('Optional[') and annotation.endswith(']'):
        return annotation[len('Optional[') : -1]
    if annotation.startswith('Union[') and annotation.endswith(']'):
        parts = [part for part in annotation[len('Union[') : -1].split(',') if part not in {'None', 'NoneType'}]
        if len(parts) == 1:
            return parts[0]
    if annotation.endswith('|None'):
        return annotation[:-5]
    if annotation.startswith('None|'):
        return annotation[5:]
    return annotation


def _strip_typing_prefixes(annotation: str) -> str:
    """Remove common module prefixes from an annotation string.

    :param annotation: Annotation source string.
    :type annotation: str
    :return: Annotation with ``typing.`` and ``builtins.`` prefixes removed.
    :rtype: str
    """
    for prefix in ('typing.', 'builtins.'):
        annotation = annotation.replace(prefix, '')
    return annotation


def _canonical_annotation(annotation: str) -> str:
    """Normalize an annotation string for lightweight comparison.

    :param annotation: Annotation source string.
    :type annotation: str
    :return: Canonical annotation string.
    :rtype: str
    """
    return _strip_typing_prefixes(_strip_outer_optional(annotation))


def _container_arg(annotation: str, container: str) -> str | None:
    """Return the single inner argument for a simple container annotation.

    :param annotation: Annotation source string.
    :type annotation: str
    :param container: Container name such as ``list``.
    :type container: str
    :return: Inner annotation string, or ``None`` if not a matching container.
    :rtype: str | None
    """
    prefix = f'{container}['
    if annotation.startswith(prefix) and annotation.endswith(']'):
        return annotation[len(prefix) : -1]
    return None


def _top_level_type_name(annotation: str) -> str:
    """Return the leading type name from an annotation string.

    :param annotation: Annotation source string.
    :type annotation: str
    :return: Top-level type name without module qualification.
    :rtype: str
    """
    for separator in ('[', '|', ','):
        annotation = annotation.split(separator, maxsplit=1)[0]
    return annotation.rsplit('.', maxsplit=1)[-1]


def annotations_compatible(generated_annotation: str, sdk_annotation: str) -> bool:
    """Return whether two annotation strings are compatible for supersets.

    This is intentionally looser than the legacy runtime type comparison. It
    blocks obvious primitive/container mismatches while allowing generated and
    hand-maintained custom model names to differ.

    :param generated_annotation: Generated model annotation string.
    :type generated_annotation: str
    :param sdk_annotation: SDK model annotation string.
    :type sdk_annotation: str
    :return: ``True`` when the annotations are compatible enough for a superset.
    :rtype: bool
    """
    generated_annotation = _canonical_annotation(generated_annotation)
    sdk_annotation = _canonical_annotation(sdk_annotation)
    if generated_annotation == sdk_annotation:
        return True

    for container in ('list', 'set', 'tuple'):
        generated_inner = _container_arg(generated_annotation, container)
        sdk_inner = _container_arg(sdk_annotation, container)
        if generated_inner is not None and sdk_inner is not None:
            return annotations_compatible(generated_inner, sdk_inner)

    generated_name = _top_level_type_name(generated_annotation)
    sdk_name = _top_level_type_name(sdk_annotation)
    if generated_name in BUILTIN_TYPE_NAMES or sdk_name in BUILTIN_TYPE_NAMES:
        return False

    # User-defined model and enum names often differ between generated files and
    # the hand-maintained SDK. Field-name superset matching is the structural
    # signal; this only blocks obvious primitive/container mismatches.
    return bool(generated_name and sdk_name)


def common_fields_are_type_compatible(generated_model: SourceModelInfo, sdk_model: SourceModelInfo) -> bool:
    """Return whether shared fields have compatible annotation strings.

    :param generated_model: Generated model being matched.
    :type generated_model: SourceModelInfo
    :param sdk_model: SDK candidate model.
    :type sdk_model: SourceModelInfo
    :return: ``True`` when all generated fields are type-compatible.
    :rtype: bool
    """
    for field_name in generated_model.field_names:
        generated_annotation = generated_model.field_annotations.get(field_name, '')
        sdk_annotation = sdk_model.field_annotations.get(field_name, '')
        if not annotations_compatible(generated_annotation, sdk_annotation):
            return False
    return True


def _canonical_annotation_shape(annotation: str) -> str:
    """Normalize common annotation spelling without discarding wire distinctions.

    :param annotation: Source annotation.
    :type annotation: str
    :return: Canonical nested type representation.
    :rtype: str
    """
    try:
        node = ast.parse(annotation, mode='eval').body
    except SyntaxError:
        return ''.join(annotation.split())

    def shape(value: ast.AST) -> object:
        """Return a recursive canonical representation for an AST node.

        :param value: Annotation expression node.
        :type value: ast.AST
        :return: Hashable tuple/string representation of the expression.
        :rtype: object
        """
        if isinstance(value, ast.Name):
            return value.id
        if isinstance(value, ast.Attribute):
            return ('Attribute', shape(value.value), value.attr)
        if isinstance(value, ast.Constant):
            return ('constant', value.value)
        if isinstance(value, ast.Subscript):
            base = shape(value.value)
            args = (
                tuple(shape(element) for element in value.slice.elts)
                if isinstance(value.slice, ast.Tuple)
                else (shape(value.slice),)
            )
            base_name = base[-1] if isinstance(base, tuple) else base
            if base_name == 'Optional':
                return ('Union', args[0], ('constant', None))
            if base_name == 'Union':
                return ('Union', *sorted(args, key=repr))
            return ('Subscript', base, *args)
        if isinstance(value, ast.BinOp) and isinstance(value.op, ast.BitOr):
            return ('Union', *sorted((shape(value.left), shape(value.right)), key=repr))
        if isinstance(value, ast.Tuple):
            return ('Tuple', *(shape(element) for element in value.elts))
        if isinstance(value, ast.Slice):
            return ('Slice', shape(value.lower) if value.lower else None, shape(value.upper) if value.upper else None)
        return ast.dump(value, include_attributes=False)

    return repr(shape(node))


def model_shape_differences(generated: SourceModelInfo, candidate: SourceModelInfo) -> dict[str, list[str]]:
    """Compare field annotations, aliases, requiredness, defaults, and order.

    :param generated: Generated model candidate.
    :type generated: SourceModelInfo
    :param candidate: Existing or cross-stub model candidate.
    :type candidate: SourceModelInfo
    :return: Field-by-field differences, empty when source shapes align.
    :rtype: dict[str, list[str]]
    """
    differences: dict[str, list[str]] = {}
    if tuple(generated.field_shapes) != tuple(candidate.field_shapes):
        differences['field_order'] = [
            f'generated={list(generated.field_shapes)!r}',
            f'candidate={list(candidate.field_shapes)!r}',
        ]
    for name in sorted(generated.field_names | candidate.field_names):
        generated_field = generated.field_shapes.get(name)
        candidate_field = candidate.field_shapes.get(name)
        if generated_field is None or candidate_field is None:
            differences[name] = ['field exists on only one model']
            continue
        field_differences: list[str] = []
        if _canonical_annotation_shape(generated_field.annotation) != _canonical_annotation_shape(
            candidate_field.annotation
        ):
            field_differences.append(f'annotation: {generated_field.annotation} != {candidate_field.annotation}')
        if generated_field.alias != candidate_field.alias:
            field_differences.append(f'alias: {generated_field.alias!r} != {candidate_field.alias!r}')
        if generated_field.required != candidate_field.required:
            field_differences.append(f'required: {generated_field.required} != {candidate_field.required}')
        if generated_field.default != candidate_field.default:
            field_differences.append(f'default: {generated_field.default!r} != {candidate_field.default!r}')
        if generated_field.field_options != candidate_field.field_options:
            field_differences.append(
                f'Field options: {generated_field.field_options!r} != {candidate_field.field_options!r}'
            )
        if field_differences:
            differences[name] = field_differences
    return differences


def find_generated_equivalent_models(
    generated_models: list[SourceModelInfo],
    sdk_models: list[SourceModelInfo],
    generated_peer_models: list[SourceModelInfo] | None = None,
) -> tuple[GeneratedModelMatch, ...]:
    """Find exact and fallback superset candidates for generated models.

    Exact field-name matches are preferred. Superset candidates are only
    reported when no exact candidate exists.

    :param generated_models: Generated models to compare.
    :type generated_models: list[SourceModelInfo]
    :param sdk_models: SDK models to search.
    :type sdk_models: list[SourceModelInfo]
    :return: Per-generated-model match records.
    :rtype: tuple[GeneratedModelMatch, ...]
    """
    candidates_by_fields: dict[frozenset[str], list[SourceModelInfo]] = defaultdict(list)
    for sdk_model in sdk_models:
        candidates_by_fields[sdk_model.field_names].append(sdk_model)

    generated_peer_models = generated_peer_models or []
    matches: list[GeneratedModelMatch] = []
    for generated_model in generated_models:
        candidates = tuple(
            sorted(
                candidates_by_fields.get(generated_model.field_names, []),
                key=lambda model: (model.module, model.name, model.lineno),
            )
        )
        superset_candidates: tuple[GeneratedSupersetCandidate, ...] = ()
        if not candidates:
            superset_candidates = tuple(
                sorted(
                    (
                        GeneratedSupersetCandidate(
                            model=sdk_model,
                            extra_fields=sdk_model.field_names - generated_model.field_names,
                        )
                        for sdk_model in sdk_models
                        if generated_model.field_names < sdk_model.field_names
                        and common_fields_are_type_compatible(generated_model, sdk_model)
                    ),
                    key=lambda candidate: (
                        len(candidate.extra_fields),
                        candidate.model.module,
                        candidate.model.name,
                        candidate.model.lineno,
                    ),
                )
            )
        generated_candidates = tuple(
            sorted(
                (
                    model
                    for model in generated_peer_models
                    if (model.path, model.name) != (generated_model.path, generated_model.name)
                    and generated_model.field_names <= model.field_names
                    and common_fields_are_type_compatible(generated_model, model)
                ),
                key=lambda model: (
                    len(model.field_names - generated_model.field_names),
                    model.module,
                    model.name,
                    model.lineno,
                ),
            )
        )
        matches.append(
            GeneratedModelMatch(
                generated=generated_model,
                candidates=candidates,
                superset_candidates=superset_candidates,
                generated_candidates=generated_candidates,
            )
        )
    return tuple(matches)


def find_generated_enum_matches(
    generated_enums: list[SourceEnumInfo],
    sdk_enums: list[SourceEnumInfo],
    generated_peer_enums: list[SourceEnumInfo] | None = None,
) -> tuple[GeneratedEnumMatch, ...]:
    """Find SDK and cross-stub enums with identical wire-value sets.

    :param generated_enums: Selected generated enums to compare.
    :type generated_enums: list[SourceEnumInfo]
    :param sdk_enums: Existing SDK enums to search.
    :type sdk_enums: list[SourceEnumInfo]
    :param generated_peer_enums: Selected generated enums used as cross-stub candidates.
    :type generated_peer_enums: list[SourceEnumInfo] | None
    :return: Candidate enums for each generated enum.
    :rtype: tuple[GeneratedEnumMatch, ...]
    """
    generated_peer_enums = generated_peer_enums or []
    matches: list[GeneratedEnumMatch] = []
    for generated in generated_enums:
        sdk_candidates = tuple(
            sorted(
                (candidate for candidate in sdk_enums if candidate.values == generated.values),
                key=lambda item: item.import_path,
            )
        )
        generated_candidates = tuple(
            sorted(
                (
                    candidate
                    for candidate in generated_peer_enums
                    if (candidate.path, candidate.name) != (generated.path, generated.name)
                    and candidate.values == generated.values
                ),
                key=lambda item: item.import_path,
            )
        )
        matches.append(GeneratedEnumMatch(generated, sdk_candidates, generated_candidates))
    return tuple(matches)


def analyse_generated_file(
    generated_file: Path,
    sdk_root: Path = Path('wxc_sdk'),
    added_only: bool = False,
    base_ref: str = 'HEAD',
) -> GeneratedAnalysisResult:
    """Analyze one generated file against SDK source models.

    :param generated_file: Auto-generated Python source to inspect.
    :type generated_file: Path
    :param sdk_root: SDK package root to scan.
    :type sdk_root: Path
    :param added_only: Whether to analyze only class names absent at ``base_ref``.
    :type added_only: bool
    :param base_ref: Git ref used for ``added_only`` filtering.
    :type base_ref: str
    :return: Complete generated-file analysis result.
    :rtype: GeneratedAnalysisResult
    """
    generated_file = generated_file.resolve()
    sdk_root = sdk_root.resolve()

    all_generated_models = collect_generated_models(generated_file)
    generated_models = (
        filter_added_models(all_generated_models, generated_file, base_ref) if added_only else all_generated_models
    )
    sdk_models, sdk_files_scanned = collect_sdk_models(sdk_root)

    generated_enums = collect_enums_from_module_ir(extract(generated_file))
    if added_only:
        generated_enums = filter_added_enums(generated_enums, generated_file, base_ref)
    sdk_enums, _ = collect_sdk_enums(sdk_root)
    return GeneratedAnalysisResult(
        generated_file=generated_file,
        sdk_root=sdk_root,
        base_ref=base_ref,
        added_only=added_only,
        generated_total=len(all_generated_models),
        sdk_models_total=len(sdk_models),
        sdk_files_scanned=sdk_files_scanned,
        matches=find_generated_equivalent_models(generated_models, sdk_models),
        generated_enums=tuple(generated_enums),
        enum_matches=find_generated_enum_matches(generated_enums, sdk_enums),
        generated_files=(generated_file,),
    )


def analyse_generated_files(
    generated_files: list[Path],
    sdk_root: Path = Path('wxc_sdk'),
    changed_only: bool = True,
    base_ref: str = 'HEAD',
) -> GeneratedAnalysisResult:
    """Compare selected generated files with SDK and one another.

    :param generated_files: Selected generated stub paths.
    :type generated_files: list[Path]
    :param sdk_root: SDK package root to scan.
    :type sdk_root: Path
    :param changed_only: Restrict comparisons to changed or newly added class declarations.
    :type changed_only: bool
    :param base_ref: Git ref used to identify changed declarations.
    :type base_ref: str
    :return: Candidate inventory for selected model and enum declarations.
    :rtype: GeneratedAnalysisResult
    """
    resolved_files = tuple(path.resolve() for path in generated_files)
    if not resolved_files:
        raise ValueError('at least one generated file is required')
    sdk_root = sdk_root.resolve()
    module_irs = [extract(path) for path in resolved_files]
    all_models = collect_models_from_module_irs(module_irs)
    all_enums = [enum for ir in module_irs for enum in collect_enums_from_module_ir(ir)]
    if changed_only:
        changed_by_path = {path: changed_class_names(path, base_ref) for path in resolved_files}
        selected_models = [
            model for model in all_models if model.name in changed_by_path.get(model.path.resolve(), set())
        ]
        selected_enums = [enum for enum in all_enums if enum.name in changed_by_path.get(enum.path.resolve(), set())]
    else:
        selected_models = all_models
        selected_enums = all_enums

    sdk_models, sdk_files_scanned = collect_sdk_models(sdk_root)
    sdk_enums, enum_files_scanned = collect_sdk_enums(sdk_root)
    generated_model_matches = find_generated_equivalent_models(
        selected_models,
        sdk_models,
        generated_peer_models=all_models,
    )
    generated_enum_matches = find_generated_enum_matches(
        selected_enums,
        sdk_enums,
        generated_peer_enums=all_enums,
    )

    return GeneratedAnalysisResult(
        generated_file=resolved_files[0],
        sdk_root=sdk_root,
        base_ref=base_ref,
        added_only=False,
        generated_total=len(selected_models),
        sdk_models_total=len(sdk_models),
        sdk_files_scanned=max(sdk_files_scanned, enum_files_scanned),
        matches=generated_model_matches,
        generated_enums=tuple(selected_enums),
        enum_matches=generated_enum_matches,
        generated_files=resolved_files,
    )


def _path_for_output(path: Path) -> str:
    """Return a stable path string for human and JSON output.

    :param path: Path to render.
    :type path: Path
    :return: Repository-relative path when possible, otherwise original path.
    :rtype: str
    """
    try:
        return path.resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def _model_ref(model: SourceModelInfo) -> dict[str, object]:
    """Return the JSON-compatible reference for a source model.

    :param model: Source model to serialize.
    :type model: SourceModelInfo
    :return: JSON-compatible model reference.
    :rtype: dict[str, object]
    """
    return {
        'name': model.name,
        'module': model.module,
        'import_path': model.import_path,
        'source': _path_for_output(model.path),
        'line': model.lineno,
        'field_count': model.field_count,
        'fields': sorted(model.field_names),
        'field_shapes': {
            name: {
                'annotation': field.annotation,
                'alias': field.alias,
                'required': field.required,
                'default': field.default,
                'field_options': dict(field.field_options),
            }
            for name, field in model.field_shapes.items()
        },
    }


def _enum_ref(enum: SourceEnumInfo) -> dict[str, object]:
    """Return a JSON-compatible reference for a source enum.

    :param enum: Enum declaration to serialize.
    :type enum: SourceEnumInfo
    :return: Enum path, members, and values.
    :rtype: dict[str, object]
    """
    return {
        'name': enum.name,
        'module': enum.module,
        'import_path': enum.import_path,
        'source': _path_for_output(enum.path),
        'line': enum.lineno,
        'members': [{'name': name, 'value': value} for name, value in enum.members],
    }


def render_generated_json(result: GeneratedAnalysisResult) -> str:
    """Render a generated-file analysis result as JSON.

    :param result: Analysis result to render.
    :type result: GeneratedAnalysisResult
    :return: Pretty-printed JSON report.
    :rtype: str
    """
    payload = {
        'summary': {
            'generated_file': _path_for_output(result.generated_file),
            'generated_files': [
                _path_for_output(path) for path in (result.generated_files or (result.generated_file,))
            ],
            'sdk_root': _path_for_output(result.sdk_root),
            'added_only': result.added_only,
            'base_ref': result.base_ref,
            'generated_models_total': result.generated_total,
            'generated_models_analyzed': len(result.matches),
            'sdk_models_indexed': result.sdk_models_total,
            'sdk_files_scanned': result.sdk_files_scanned,
            'matched_models': result.matched_total,
            'models_with_same_field_names': result.matched_total,
            'superset_models': result.superset_total,
            'unmatched_models': result.unmatched_total,
            'generated_enums_analyzed': len(result.enum_matches),
            'enums_with_candidates': sum(
                1 for match in result.enum_matches if match.sdk_candidates or match.generated_candidates
            ),
        },
        'models': [
            {
                **_model_ref(match.generated),
                'status': match.status,
                'matches': [_model_ref(candidate) for candidate in match.candidates],
                'match_shape_differences': {
                    candidate.import_path: model_shape_differences(match.generated, candidate)
                    for candidate in match.candidates
                },
                'cross_stub_matches': [
                    {
                        **_model_ref(candidate),
                        'shape_differences': model_shape_differences(match.generated, candidate),
                    }
                    for candidate in match.generated_candidates
                ],
                'superset_matches': [
                    {
                        **_model_ref(candidate.model),
                        'additional_fields': sorted(candidate.extra_fields),
                        'shape_differences': model_shape_differences(match.generated, candidate.model),
                    }
                    for candidate in match.superset_candidates
                ],
            }
            for match in result.matches
        ],
        'enums': [
            {
                **_enum_ref(match.generated),
                'sdk_candidates': [_enum_ref(candidate) for candidate in match.sdk_candidates],
                'cross_stub_candidates': [_enum_ref(candidate) for candidate in match.generated_candidates],
            }
            for match in result.enum_matches
        ],
    }
    return json.dumps(payload, indent=2)


def render_generated_text(result: GeneratedAnalysisResult) -> str:
    """Render a generated-file analysis result as plain text.

    :param result: Analysis result to render.
    :type result: GeneratedAnalysisResult
    :return: Human-readable report text.
    :rtype: str
    """
    lines: list[str] = []
    w = lines.append

    w('=' * 72)
    w('Generated Model and Enum Candidate Report')
    w('=' * 72)
    w(f'Generated file          : {_path_for_output(result.generated_file)}')
    if result.generated_files:
        w(f'Generated files         : {len(result.generated_files)} selected')
    w(f'SDK root                : {_path_for_output(result.sdk_root)}')
    if result.added_only:
        w(f'Mode                    : added only since {result.base_ref}')
    else:
        w('Mode                    : all generated models')
    w(f'Generated models found  : {result.generated_total}')
    w(f'Generated models checked: {len(result.matches)}')
    w(f'SDK files scanned       : {result.sdk_files_scanned}')
    w(f'SDK models indexed      : {result.sdk_models_total}')
    w(f'Models with same field names: {result.matched_total}')
    w(f'Superset-only models    : {result.superset_total}')
    w(f'Unmatched models        : {result.unmatched_total}')
    w('')

    for index, match in enumerate(result.matches, 1):
        generated = match.generated
        w('-' * 72)
        w(f'{index}. {generated.name}  line {generated.lineno}  fields={generated.field_count}')
        w(f'Fields: {", ".join(sorted(generated.field_names)) or "(none)"}')
        if match.candidates:
            w('SDK candidates with identical field names (compare full shape before reuse):')
            for candidate in match.candidates:
                w(
                    f'  - {candidate.import_path} '
                    f'({_path_for_output(candidate.path)}:{candidate.lineno}, fields={candidate.field_count})'
                )
                differences = model_shape_differences(generated, candidate)
                if differences:
                    for field_name, field_differences in differences.items():
                        w(f'      {field_name}: {"; ".join(field_differences)}')
                else:
                    w('      declared field metadata matches; inspect model-level behavior and semantics')
        if match.generated_candidates:
            w('Cross-stub candidates with matching/subset field shapes:')
            for candidate in match.generated_candidates:
                w(f'  - {candidate.import_path} ({_path_for_output(candidate.path)}:{candidate.lineno})')
                for field_name, field_differences in model_shape_differences(generated, candidate).items():
                    w(f'      {field_name}: {"; ".join(field_differences)}')
        if match.superset_candidates:
            w('SDK candidates with additional fields:')
        for superset_candidate in match.superset_candidates:
            extra_fields = ', '.join(sorted(superset_candidate.extra_fields))
            w(
                f'  - {superset_candidate.model.import_path} '
                f'({_path_for_output(superset_candidate.model.path)}:{superset_candidate.model.lineno}, '
                f'fields={superset_candidate.model.field_count}; additional attributes: {extra_fields})'
            )
            for field_name, field_differences in model_shape_differences(generated, superset_candidate.model).items():
                w(f'      {field_name}: {"; ".join(field_differences)}')
        if not match.candidates and not match.superset_candidates and not match.generated_candidates:
            w('Candidates: none found by structural scan; perform semantic/resource search as required by the skill.')

    w('')
    w('Enum candidate inventory (matching wire values are candidates, not semantic proof):')
    for enum_match in result.enum_matches:
        generated_enum = enum_match.generated
        w(f'- {generated_enum.import_path} values={sorted(generated_enum.values)!r}')
        for sdk_enum_candidate in enum_match.sdk_candidates:
            w(f'    SDK: {sdk_enum_candidate.import_path} members={sdk_enum_candidate.members!r}')
        for stub_enum_candidate in enum_match.generated_candidates:
            w(f'    selected stub: {stub_enum_candidate.import_path} members={stub_enum_candidate.members!r}')
        if not enum_match.sdk_candidates and not enum_match.generated_candidates:
            w('    no matching enum values found')

    return '\n'.join(lines)


def parse_args() -> Namespace:
    """Parse command-line arguments for standalone generated-file mode.

    :return: Parsed command-line namespace.
    :rtype: argparse.Namespace
    """
    parser = argparse.ArgumentParser(
        description='Report existing SDK model and enum candidates for generated OpenAPI types.',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument('generated_files', nargs='+', help='Selected auto-generated Python source files to analyze')
    parser.add_argument('--format', choices=['text', 'json'], default='text', help='Output format (default: text)')
    parser.add_argument('--output', '-o', help='Write report to FILE (default: stdout)')
    parser.add_argument('--sdk-root', default='wxc_sdk', help='SDK package root to scan (default: wxc_sdk)')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        '--added-only', action='store_true', help='Only analyze models/enums added since --base-ref (one file)'
    )
    mode.add_argument(
        '--changed-only',
        action='store_true',
        help='Only analyze class declarations added or changed since --base-ref',
    )
    parser.add_argument('--base-ref', default='HEAD', help='Git base ref used to identify changed declarations')
    return parser.parse_args()


def main() -> None:
    """Run the standalone generated-file CLI entry point.

    :return: ``None``.
    :rtype: None
    """
    args = parse_args()
    generated_files = [Path(path) for path in args.generated_files]
    if args.added_only:
        if len(generated_files) != 1:
            raise SystemExit(
                '--added-only accepts exactly one generated file; use --changed-only for multi-file audits'
            )
        result = analyse_generated_file(
            generated_file=generated_files[0],
            sdk_root=Path(args.sdk_root),
            added_only=True,
            base_ref=args.base_ref,
        )
    else:
        result = analyse_generated_files(
            generated_files=generated_files,
            sdk_root=Path(args.sdk_root),
            changed_only=args.changed_only,
            base_ref=args.base_ref,
        )
    report = render_generated_json(result) if args.format == 'json' else render_generated_text(result)

    if args.output:
        Path(args.output).write_text(report)
    else:
        print(report)


if __name__ == '__main__':
    main()
