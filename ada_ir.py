import re
from dataclasses import dataclass, field
from typing import Any

try:
    from tree_sitter import Node
except ModuleNotFoundError:  # pragma: no cover - fallback for helper-only tests
    Node = Any

from provenance import SourceOrigin
from rules import (
    AliasRules,
    BitflagRules,
    CallbackRules,
    ConstRules,
    EnumRules,
    FnMacroRules,
    FuncRules,
    OpaqueRules,
    PropertyRules,
    StructRules,
    UnionRules,
)
from visitor import VisitorBase


_SYMBOL_REGEX = re.compile(r"\bSDL_[A-Za-z0-9_]+\b")
_ARRAY_REGEX = re.compile(r"\[(.*?)\]\s*$")
_IDENTIFIER_TYPES = {"identifier", "field_identifier", "type_identifier"}
_TYPE_PREFIXES = ("struct ", "union ", "enum ")
_PRIMITIVE_TYPES = {
    "void",
    "char",
    "signed char",
    "unsigned char",
    "short",
    "unsigned short",
    "int",
    "unsigned int",
    "long",
    "unsigned long",
    "long long",
    "unsigned long long",
    "float",
    "double",
    "size_t",
    "intptr_t",
    "uintptr_t",
    "bool",
    "_Bool",
    "wchar_t",
}


def _only(ty: str, node: Node):
    return filter(lambda child: child.type == ty, node.named_children)


def _split_type_name(node: Node) -> tuple[str, str]:
    ty = node.child_by_field_name("type")
    decl = node.child_by_field_name("declarator")

    if ty.type == "struct_specifier":
        ty = ty.child_by_field_name("name")

    ty = ty.text

    if decl is None:
        return ty.decode(), ""

    for child in node.children:
        if child.type == "type_qualifier":
            ty = child.text + b" " + ty
            break

    while decl.type != "identifier":
        match decl.type:
            case "pointer_declarator":
                decl = decl.child_by_field_name("declarator")
                ty += b"*"
            case "function_declarator":
                decl = decl.child_by_field_name("declarator")
            case "array_declarator":
                ty += decl.text[decl.text.find(b"[") :]
                decl = decl.child_by_field_name("declarator")
            case _:
                break

    return ty.decode(), decl.text.decode()


@dataclass(frozen=True)
class IRDocParam:
    name: str
    type: str
    docs: str


@dataclass(frozen=True)
class IRDocs:
    raw: str | None = None
    params: list[IRDocParam] = field(default_factory=list)
    returns: str | None = None


@dataclass(frozen=True)
class NormalizedType:
    raw: str
    base: str
    const: bool = False
    volatile: bool = False
    pointer_depth: int = 0
    array_extents: list[str] = field(default_factory=list)
    function_pointer: "FunctionSignature | None" = None


@dataclass(frozen=True)
class IRParam:
    c_name: str
    type: NormalizedType | None


@dataclass(frozen=True)
class IRMember:
    c_name: str
    type: NormalizedType


@dataclass(frozen=True)
class IRValueEntry:
    c_name: str
    value: str | None


@dataclass(frozen=True)
class IRReferences:
    types: list[str] = field(default_factory=list)
    symbols: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class FunctionSignature:
    return_type: NormalizedType
    params: list[IRParam] = field(default_factory=list)


@dataclass(frozen=True)
class AdaSymbol:
    kind: str
    c_name: str
    ada_package_hint: str | None
    origin: SourceOrigin | None
    platforms: list[str] = field(default_factory=list)
    docs: IRDocs = field(default_factory=IRDocs)
    type: NormalizedType | None = None
    members: list[IRMember] = field(default_factory=list)
    params: list[IRParam] = field(default_factory=list)
    value: str | None = None
    entries: list[IRValueEntry] = field(default_factory=list)
    references: IRReferences = field(default_factory=IRReferences)


def _extract_name(declarator: Node | None) -> str:
    if declarator is None:
        return ""

    current = declarator
    while current is not None and current.type not in _IDENTIFIER_TYPES:
        match current.type:
            case "pointer_declarator" | "array_declarator" | "function_declarator":
                current = current.child_by_field_name("declarator")
            case "type_qualifier":
                current = current.child_by_field_name("declarator")
            case "parenthesized_declarator":
                parenthesized = current
                current = current.child_by_field_name("declarator")
                if current is None and parenthesized.named_children:
                    current = parenthesized.named_children[0]
            case _:
                break

    if current is None:
        return ""

    return current.text.decode()


def _type_text(node: Node | None) -> str:
    if node is None:
        return "void"

    if node.type in {"struct_specifier", "union_specifier", "enum_specifier"}:
        name = node.child_by_field_name("name")
        if name is not None:
            return name.text.decode()

    return node.text.decode()


def _normalize_base(text: str) -> str:
    normalized = text.strip()

    for prefix in _TYPE_PREFIXES:
        if normalized.startswith(prefix):
            normalized = normalized[len(prefix) :]
            break

    return normalized.strip()


def _parse_flat_type(raw: str) -> NormalizedType:
    text = raw.strip()
    const = False
    volatile = False
    array_extents = []

    while True:
        if text.startswith("const "):
            const = True
            text = text[len("const ") :].strip()
            continue

        if text.startswith("volatile "):
            volatile = True
            text = text[len("volatile ") :].strip()
            continue

        break

    while match := _ARRAY_REGEX.search(text):
        array_extents.append(match.group(1))
        text = text[: match.start()].rstrip()

    pointer_depth = 0
    while text.endswith("*"):
        pointer_depth += 1
        text = text[:-1].rstrip()

    return NormalizedType(
        raw=raw,
        base=_normalize_base(text),
        const=const,
        volatile=volatile,
        pointer_depth=pointer_depth,
        array_extents=array_extents,
    )


def _normalize_decl(node: Node) -> tuple[NormalizedType, str]:
    raw_type, fallback_name = _split_type_name(node)
    declarator = node.child_by_field_name("declarator")
    name = _extract_name(declarator) or fallback_name
    normalized = _parse_flat_type(raw_type)

    fn_params = _function_pointer_params(declarator)
    if fn_params is not None:
        normalized = NormalizedType(
            raw=normalized.raw,
            base=normalized.base,
            const=normalized.const,
            volatile=normalized.volatile,
            pointer_depth=normalized.pointer_depth,
            array_extents=normalized.array_extents,
            function_pointer=FunctionSignature(
                return_type=_parse_flat_type(raw_type),
                params=_normalize_params(fn_params),
            ),
        )

    return normalized, name


def _function_pointer_params(declarator: Node | None) -> Node | None:
    current = declarator
    while current is not None:
        if current.type == "function_declarator":
            inner = current.child_by_field_name("declarator")
            if inner is not None and inner.type == "parenthesized_declarator":
                return current.child_by_field_name("parameters")
            current = inner
            continue

        if current.type == "parenthesized_declarator":
            parenthesized = current
            current = current.child_by_field_name("declarator")
            if current is None and parenthesized.named_children:
                current = parenthesized.named_children[0]
            continue

        current = current.child_by_field_name("declarator")

    return None


def _normalize_params(params: Node) -> list[IRParam]:
    if params.text == b"(void)":
        return []

    normalized = []
    for param in _only("parameter_declaration", params):
        param_type, name = _normalize_decl(param)
        normalized.append(IRParam(c_name=name, type=param_type))

    return normalized


def _pointer_depth(node: Node | None) -> int:
    depth = 0
    current = node

    while current is not None and current.type == "pointer_declarator":
        depth += 1
        current = current.child_by_field_name("declarator")

    return depth


def _normalize_function_return(rules: FuncRules) -> NormalizedType:
    raw = _type_text(rules.function_return)
    if rules.function_return_ptr is not None:
        raw += "*" * _pointer_depth(rules.function_return_ptr)

    normalized = _parse_flat_type(raw)
    qualifiers = [n.text.decode() for n in _only("type_qualifier", rules.function_decl)]
    if "const" in qualifiers or normalized.const:
        normalized = NormalizedType(
            raw=normalized.raw,
            base=normalized.base,
            const=True,
            volatile=normalized.volatile,
            pointer_depth=normalized.pointer_depth,
            array_extents=normalized.array_extents,
            function_pointer=normalized.function_pointer,
        )

    if "volatile" in qualifiers and not normalized.volatile:
        normalized = NormalizedType(
            raw=normalized.raw,
            base=normalized.base,
            const=normalized.const,
            volatile=True,
            pointer_depth=normalized.pointer_depth,
            array_extents=normalized.array_extents,
            function_pointer=normalized.function_pointer,
        )

    return normalized


def _normalize_callback_type(rules: CallbackRules) -> NormalizedType:
    raw = _type_text(rules.callback_return)
    if rules.callback_return_ptr is not None:
        raw += "*" * _pointer_depth(rules.callback_return_ptr)

    return_type = _parse_flat_type(raw)
    return NormalizedType(
        raw=rules.root.text.decode(),
        base=return_type.base,
        const=return_type.const,
        volatile=return_type.volatile,
        pointer_depth=0,
        array_extents=[],
        function_pointer=FunctionSignature(
            return_type=return_type,
            params=_normalize_params(rules.callback_params),
        ),
    )


def _parse_doc(docs: str, data: IRParam) -> IRDocParam | None:
    if data.type is None:
        return None

    name = data.c_name
    n = 0
    while (n := docs.find("\\param", n)) != -1:
        f = docs.find("\\", n + 1)
        if f == -1:
            f = len(docs)

        brace_e = docs.find("]", n, f)
        brace_e = max(brace_e, n + len("\\param")) + 1

        if not docs[brace_e:].strip().startswith(name):
            n = f
            continue

        brace_s = docs.find("[", n, brace_e)
        if brace_s == -1:
            space = docs.find(".", n + len("\\param") + 1, f)
            return IRDocParam(
                name=name,
                type=data.type.raw,
                docs=docs[space + 1 : f - 4].strip(),
            )

        space = docs.find(" ", brace_e + 1, f)
        return IRDocParam(
            name=name,
            type=data.type.raw,
            docs=docs[space + 1 : f - 4].strip(),
        )

    return None


def _parse_return_docs(docs: str) -> str | None:
    n = docs.find("\\returns")
    if n == -1:
        return None

    f = docs.find("\n", n + 1)
    if f == -1:
        f = len(docs)

    b = docs.find("[", n, f)
    if b == -1:
        return docs[n + len("\\returns") + 1 : f].strip()

    e = docs.find("]", b, f)
    return docs[e + 1 : f].strip()


def _normalize_docs(doc_node: Node | None, params: list[IRParam]) -> IRDocs:
    if doc_node is None:
        return IRDocs()

    raw = doc_node.text.decode()
    return IRDocs(
        raw=raw,
        params=[parsed for param in params if (parsed := _parse_doc(raw, param)) is not None],
        returns=_parse_return_docs(raw),
    )


def _type_references(ty: NormalizedType | None) -> set[str]:
    if ty is None:
        return set()

    refs = set()
    if ty.base and ty.base not in _PRIMITIVE_TYPES:
        refs.add(ty.base)

    if ty.function_pointer is not None:
        refs.update(_type_references(ty.function_pointer.return_type))
        for param in ty.function_pointer.params:
            refs.update(_type_references(param.type))

    return refs


def _symbol_references(text: str | None) -> set[str]:
    if text is None:
        return set()

    return set(_SYMBOL_REGEX.findall(text))


def _build_references(
    *,
    symbol_name: str,
    ty: NormalizedType | None,
    params: list[IRParam],
    members: list[IRMember],
    entries: list[IRValueEntry],
    value: str | None,
) -> IRReferences:
    type_refs = set()
    symbol_refs = _symbol_references(value)

    type_refs.update(_type_references(ty))
    for param in params:
        type_refs.update(_type_references(param.type))
    for member in members:
        type_refs.update(_type_references(member.type))
    for entry in entries:
        symbol_refs.update(_symbol_references(entry.value))

    type_refs.discard(symbol_name)
    symbol_refs.discard(symbol_name)

    return IRReferences(types=sorted(type_refs), symbols=sorted(symbol_refs))


def symbol_from_rules(
    rules: (
        FuncRules
        | EnumRules
        | OpaqueRules
        | StructRules
        | UnionRules
        | BitflagRules
        | AliasRules
        | CallbackRules
        | FnMacroRules
        | PropertyRules
        | ConstRules
    ),
    *,
    platforms: list[str] | None = None,
) -> AdaSymbol:
    symbol: AdaSymbol
    current_platforms = list(platforms or [])

    match rules:
        case FuncRules():
            params = _normalize_params(rules.function_params)
            ty = _normalize_function_return(rules)
            symbol = AdaSymbol(
                kind="function",
                c_name=rules.function_name.text.decode(),
                ada_package_hint=None,
                origin=rules.origin,
                platforms=current_platforms,
                docs=_normalize_docs(rules.function_docs, params),
                type=ty,
                params=params,
            )
        case EnumRules():
            entries = [
                IRValueEntry(
                    c_name=entry.child_by_field_name("name").text.decode(),
                    value=entry.child_by_field_name("value").text.decode()
                    if entry.child_by_field_name("value") is not None
                    else None,
                )
                for entry in _only("enumerator", rules.enum_entries)
            ]
            symbol = AdaSymbol(
                kind="enum",
                c_name=rules.enum_name.text.decode(),
                ada_package_hint=None,
                origin=rules.origin,
                platforms=current_platforms,
                entries=entries,
            )
        case OpaqueRules():
            symbol = AdaSymbol(
                kind="opaque",
                c_name=rules.opaque_name.text.decode(),
                ada_package_hint=None,
                origin=rules.origin,
                platforms=current_platforms,
            )
        case StructRules():
            members = []
            for member in _only("field_declaration", rules.struct_members):
                if member.child_by_field_name("declarator") is None:
                    continue

                ty, name = _normalize_decl(member)
                members.append(IRMember(c_name=name, type=ty))

            symbol = AdaSymbol(
                kind="struct",
                c_name=rules.struct_name.text.decode(),
                ada_package_hint=None,
                origin=rules.origin,
                platforms=current_platforms,
                members=members,
            )
        case UnionRules():
            members = []
            for member in _only("field_declaration", rules.union_members):
                if member.child_by_field_name("declarator") is None:
                    continue

                ty, name = _normalize_decl(member)
                members.append(IRMember(c_name=name, type=ty))

            symbol = AdaSymbol(
                kind="union",
                c_name=rules.union_name.text.decode(),
                ada_package_hint=None,
                origin=rules.origin,
                platforms=current_platforms,
                members=members,
            )
        case BitflagRules():
            entries = [
                IRValueEntry(
                    c_name=flag.child_by_field_name("name").text.decode(),
                    value=flag.child_by_field_name("value").text.decode()
                    if flag.child_by_field_name("value") is not None
                    else None,
                )
                for flag in rules.flags
                if flag.type == "preproc_def"
            ]
            symbol = AdaSymbol(
                kind="bitflag",
                c_name=rules.bitflag_name.text.decode(),
                ada_package_hint=None,
                origin=rules.origin,
                platforms=current_platforms,
                type=_parse_flat_type(rules.bitflag_type.text.decode()),
                entries=entries,
            )
        case AliasRules():
            ty, _ = _normalize_decl(rules.root)
            symbol = AdaSymbol(
                kind="alias",
                c_name=rules.alias_name.text.decode(),
                ada_package_hint=None,
                origin=rules.origin,
                platforms=current_platforms,
                type=ty,
            )
        case CallbackRules():
            symbol = AdaSymbol(
                kind="callback",
                c_name=rules.callback_name.text.decode(),
                ada_package_hint=None,
                origin=rules.origin,
                platforms=current_platforms,
                type=_normalize_callback_type(rules),
            )
        case FnMacroRules():
            symbol = AdaSymbol(
                kind="fn_macro",
                c_name=rules.fn_macro_name.text.decode(),
                ada_package_hint=None,
                origin=rules.origin,
                platforms=current_platforms,
                params=[
                    IRParam(c_name=param.text.decode(), type=None)
                    for param in rules.fn_macro_params.named_children
                ],
                value=rules.fn_macro_body.text.decode(),
            )
        case PropertyRules():
            symbol = AdaSymbol(
                kind="property",
                c_name=rules.prop_name.text.decode(),
                ada_package_hint=None,
                origin=rules.origin,
                platforms=current_platforms,
                value=rules.prop_key.text.decode(),
            )
        case ConstRules():
            symbol = AdaSymbol(
                kind="const",
                c_name=rules.const_name.text.decode(),
                ada_package_hint=None,
                origin=rules.origin,
                platforms=current_platforms,
                value=rules.const_value.text.decode(),
            )
        case _:
            raise TypeError(f"Unsupported rules type: {type(rules)!r}")

    return AdaSymbol(
        kind=symbol.kind,
        c_name=symbol.c_name,
        ada_package_hint=symbol.ada_package_hint,
        origin=symbol.origin,
        platforms=symbol.platforms,
        docs=symbol.docs,
        type=symbol.type,
        members=symbol.members,
        params=symbol.params,
        value=symbol.value,
        entries=symbol.entries,
        references=_build_references(
            symbol_name=symbol.c_name,
            ty=symbol.type,
            params=symbol.params,
            members=symbol.members,
            entries=symbol.entries,
            value=symbol.value,
        ),
    )


class AdaIRCollector(VisitorBase):
    def __init__(self, unit: str) -> None:
        super().__init__(unit)
        self.unit = unit
        self.symbols: list[AdaSymbol] = []
        self._platforms: list[str] = []

    def start_platform_code(self, platforms: list[str]):
        self._platforms = list(platforms)

    def end_platform_code(self):
        self._platforms = []

    def _append(self, rules):
        self.symbols.append(symbol_from_rules(rules, platforms=self._platforms))

    def visit_function(self, rules: FuncRules):
        self._append(rules)

    def visit_enum(self, rules: EnumRules):
        self._append(rules)

    def visit_opaque(self, rules: OpaqueRules):
        self._append(rules)

    def visit_struct(self, rules: StructRules):
        self._append(rules)

    def visit_union(self, rules: UnionRules):
        self._append(rules)

    def visit_bitflag(self, rules: BitflagRules):
        self._append(rules)

    def visit_alias(self, rules: AliasRules):
        self._append(rules)

    def visit_callback(self, rules: CallbackRules):
        self._append(rules)

    def visit_fn_macro(self, rules: FnMacroRules):
        self._append(rules)

    def visit_property(self, rules: PropertyRules):
        self._append(rules)

    def visit_const(self, rules: ConstRules):
        self._append(rules)
