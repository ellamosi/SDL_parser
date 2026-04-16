import json
import os
import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from string import Formatter

from ada_ir import AdaIRCollector, AdaSymbol, IRParam, NormalizedType
from gen.ada_config import (
    ADA_CONFIG,
    c_symbol_to_ada_identifier,
    header_basename,
    header_to_package_name,
    is_deferred_header,
    is_support_header,
    package_to_output_file,
    sanitize_ada_identifier,
)


_ALL_SYMBOLS: dict[tuple[str, str, str, int], AdaSymbol] = {}
_CONST_CAST_RE = re.compile(r"^\(\s*([A-Za-z_][A-Za-z0-9_\s\*]*)\s*\)\s*(.+)$")
_FLOAT_LITERAL_RE = re.compile(
    r"^(?P<sign>-?)(?P<body>(?:[0-9]+\.[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)(?P<suffix>[fF]?)$"
)
_INTEGER_LITERAL_RE = re.compile(
    r"^(?P<sign>-?)(?P<body>0x[0-9a-fA-F]+|[0-9]+)(?P<suffix>[uUlL]*)$"
)
_INTEGER_SUFFIX_RE = re.compile(r"(?i)([0-9a-fx]+)[uUlL]+$")
_SCALAR_TYPE_MAP = {
    "bool": "CE.bool",
    "char": "C.char",
    "double": "C.double",
    "float": "C.C_float",
    "int": "C.int",
    "intptr_t": "C.ptrdiff_t",
    "Sint8": "Interfaces.Integer_8",
    "Sint16": "Interfaces.Integer_16",
    "Sint32": "Interfaces.Integer_32",
    "Sint64": "Interfaces.Integer_64",
    "size_t": "C.size_t",
    "Uint8": "Interfaces.Unsigned_8",
    "Uint16": "Interfaces.Unsigned_16",
    "Uint32": "Interfaces.Unsigned_32",
    "Uint64": "Interfaces.Unsigned_64",
    "unsigned int": "Interfaces.Unsigned_32",
    "void": "void",
    "SDL_Time": "Interfaces.Integer_64",
}


@dataclass
class _RenderedConst:
    expr: str
    kind: str
    decl_type: str | None = None


def _symbol_key(symbol: AdaSymbol) -> tuple[str, str, str, int]:
    header = symbol.origin.header if symbol.origin is not None else ""
    line = symbol.origin.line if symbol.origin is not None else 0
    return symbol.kind, symbol.c_name, header, line


def _symbol_header(symbol: AdaSymbol) -> str | None:
    if symbol.origin is None:
        return None

    return header_basename(symbol.origin.header)


def _symbol_sort_key(symbol: AdaSymbol) -> tuple[str, int, str, str]:
    return (
        symbol.origin.header if symbol.origin is not None else "",
        symbol.origin.line if symbol.origin is not None else 0,
        symbol.kind,
        symbol.c_name,
    )


def _group_symbols(symbols: list[AdaSymbol]) -> dict[str, list[AdaSymbol]]:
    grouped = defaultdict(list)

    for symbol in symbols:
        header = _symbol_header(symbol)
        if header is None or is_support_header(header) or is_deferred_header(header):
            continue

        package_name = header_to_package_name(header)
        if package_name is None:
            continue

        grouped[package_name].append(symbol)

    return dict(sorted(grouped.items()))


def _package_name_for_symbol(symbol: AdaSymbol) -> str | None:
    header = _symbol_header(symbol)
    if header is None:
        return None

    if is_support_header(header):
        return None

    return header_to_package_name(header)


class _PackageRenderer:
    def __init__(
        self,
        *,
        package_name: str,
        symbols: list[AdaSymbol],
        all_symbols: list[AdaSymbol],
    ) -> None:
        self.package_name = package_name
        self.symbols = sorted(symbols, key=_symbol_sort_key)
        self.all_symbols = all_symbols
        self.symbol_index = {symbol.c_name: symbol for symbol in all_symbols}
        self.package_index = {
            symbol.c_name: _package_name_for_symbol(symbol)
            for symbol in all_symbols
            if _package_name_for_symbol(symbol) is not None
        }
        self.package_symbol_counts = Counter(symbol.c_name for symbol in self.symbols)
        self.withs: set[str] = set()
        self.order_index = {
            c_name: index
            for index, c_name in enumerate(
                ADA_CONFIG.get("package_symbol_order", {}).get(package_name, [])
            )
        }
        self.declarations_after_symbol = (
            ADA_CONFIG.get("package_declarations_after_symbol", {}).get(
                package_name, {}
            )
        )
        for with_name in ADA_CONFIG.get("package_required_withs", {}).get(
            package_name, []
        ):
            self.withs.add(with_name)

    def render(self) -> str:
        ordered_symbols = sorted(self.symbols, key=self._render_sort_key)
        rendered_declarations = []
        for symbol in ordered_symbols:
            declaration = self._render_symbol(symbol)
            if not declaration:
                continue

            if rendered_declarations:
                rendered_declarations.append("")
            rendered_declarations.extend(declaration)
            rendered_declarations.extend(self._declarations_after_symbol(symbol))

        standard_withs = sorted(
            with_name
            for with_name in self.withs
            if not with_name.startswith("SDL.")
        )
        sdl_withs = sorted(
            with_name for with_name in self.withs if with_name.startswith("SDL.")
        )
        headers = sorted(
            {
                symbol.origin.header
                for symbol in self.symbols
                if symbol.origin is not None and symbol.origin.header is not None
            }
        )

        lines = [
            "--  Generated by SDL_parser Ada generator.",
            f"--  Source headers: {', '.join(headers) if headers else '<unknown>'}",
        ]

        for with_name in standard_withs:
            lines.append(f"with {with_name};")

        if standard_withs and sdl_withs:
            lines.append("")

        for with_name in sdl_withs:
            lines.append(f"with {with_name};")

        if standard_withs or sdl_withs:
            lines.append("")

        lines.append(f"package {self.package_name} is")
        if self._package_preelaborate():
            lines.append("   pragma Preelaborate;")
            if rendered_declarations or self._package_prelude_lines():
                lines.append("")

        rename_lines = self._render_renames()
        if rename_lines:
            lines.extend(rename_lines)
            if rendered_declarations or self._package_prelude_lines():
                lines.append("")

        prelude_lines = self._package_prelude_lines()
        if prelude_lines:
            lines.extend(prelude_lines)
            if rendered_declarations:
                lines.append("")

        lines.extend(rendered_declarations)
        lines.append(f"end {self.package_name};")
        lines.append("")
        return "\n".join(lines)

    def _render_sort_key(self, symbol: AdaSymbol) -> tuple[int, tuple[str, int, str, str]]:
        return self.order_index.get(symbol.c_name, len(self.order_index)), _symbol_sort_key(
            symbol
        )

    def _package_preelaborate(self) -> bool:
        package_overrides = ADA_CONFIG.get("package_overrides", {})
        override = package_overrides.get(self.package_name, {})
        return override.get("preelaborate", True)

    def _package_prelude_lines(self) -> list[str]:
        return [
            f"   {line}"
            for line in ADA_CONFIG.get("package_prelude_declarations", {}).get(
                self.package_name, []
            )
        ]

    def _declarations_after_symbol(self, symbol: AdaSymbol) -> list[str]:
        declarations = self.declarations_after_symbol.get(symbol.c_name, [])
        if not declarations:
            return []

        lines = [""]
        lines.extend(f"   {line}" for line in declarations)
        return lines

    def _render_renames(self) -> list[str]:
        configured = ADA_CONFIG.get("package_renames", {}).get(self.package_name)
        if configured is not None:
            return [f"   {line}" for line in configured]

        renames = []
        if "Interfaces.C" in self.withs:
            renames.append("   package C renames Interfaces.C;")
        if "Interfaces.C.Extensions" in self.withs:
            renames.append("   package CE renames Interfaces.C.Extensions;")
        if "Interfaces.C.Strings" in self.withs:
            renames.append("   package CS renames Interfaces.C.Strings;")
        return renames

    def _render_symbol(self, symbol: AdaSymbol) -> list[str]:
        if symbol.c_name in ADA_CONFIG.get("ignored_symbols", set()):
            return []

        template = self._render_symbol_template(symbol)
        if template is not None:
            return template

        match symbol.kind:
            case "alias":
                return self._render_alias(symbol)
            case "enum":
                return self._render_enum(symbol)
            case "bitflag":
                return self._render_bitflag(symbol)
            case "opaque":
                return self._render_opaque(symbol)
            case "struct":
                return self._render_struct(symbol)
            case "union":
                return self._render_union(symbol)
            case "callback":
                return self._render_callback(symbol)
            case "function":
                return self._render_function(symbol)
            case "property":
                return self._render_property(symbol)
            case "const":
                return self._render_const(symbol)
            case _:
                return [self._comment_for_symbol(symbol, reason="Unhandled")]

    def _render_symbol_template(self, symbol: AdaSymbol) -> list[str] | None:
        template = ADA_CONFIG.get("symbol_templates", {}).get(symbol.c_name)
        if template is None:
            return None

        context = self._symbol_template_context(symbol)
        lines = []
        try:
            for line in template:
                if not line:
                    lines.append("")
                    continue
                rendered = Formatter().vformat(line, (), context)
                lines.append(f"   {rendered}")
        except KeyError as exc:
            return [
                self._comment_for_symbol(
                    symbol,
                    reason=f"Invalid symbol template placeholder {exc.args[0]!r}",
                )
            ]

        return lines

    def _symbol_template_context(self, symbol: AdaSymbol) -> dict[str, str]:
        context = {
            "c_name": symbol.c_name,
            "name": self._symbol_name(symbol),
            "package_name": self.package_name,
            "kind": symbol.kind,
            "type": "",
            "return_type": "",
        }

        if symbol.kind == "alias" and symbol.type is not None:
            context["type"] = self._map_type(symbol, symbol.type, context="alias")
        elif symbol.kind == "function":
            context["return_type"] = self._function_return_type(symbol)
        elif symbol.type is not None:
            context["type"] = self._map_type(symbol, symbol.type, context="field")

        return context

    def _render_alias(self, symbol: AdaSymbol) -> list[str]:
        if symbol.type is None:
            return [self._comment_for_symbol(symbol, reason="Alias without type metadata")]

        target = self._map_type(symbol, symbol.type, context="alias")
        return [f"   subtype {self._symbol_name(symbol)} is {target};"]

    def _render_enum(self, symbol: AdaSymbol) -> list[str]:
        if not symbol.entries:
            return [self._comment_for_symbol(symbol, reason="Enum without entries")]

        policy = self._enum_policy(symbol)
        if policy == "integer_subtype_and_constants":
            return self._render_enum_as_integer_subtype(symbol)

        name = self._symbol_name(symbol)
        self._use_type("C.int")
        lines = [f"   type {name} is", "     ("]
        enum_values = ADA_CONFIG.get("enum_literal_names", {}).get(symbol.c_name, {})

        for index, entry in enumerate(symbol.entries):
            literal_name = enum_values.get(entry.c_name, self._enum_literal_name(symbol, entry))
            suffix = "," if index + 1 < len(symbol.entries) else ")"
            lines.append(f"      {literal_name}{suffix}")

        lines.extend(
            [
                "   with",
                "     Convention => C,",
                "     Size       => C.int'Size;",
                "",
                f"   for {name} use",
                "     (",
            ]
        )

        resolved_entry_values: dict[str, int] = {}
        next_implicit_value = 0
        for index, entry in enumerate(symbol.entries):
            literal_name = enum_values.get(entry.c_name, self._enum_literal_name(symbol, entry))
            if entry.value is not None:
                rendered = self._render_enum_integer_expression(
                    entry.value,
                    resolved_entry_values,
                )
                if rendered is None:
                    value = entry.value
                    parsed_value = self._parse_enum_integer(entry.value)
                else:
                    value, parsed_value = rendered

                next_implicit_value = None if parsed_value is None else parsed_value + 1
            else:
                if next_implicit_value is None:
                    value = str(index)
                    parsed_value = index
                    next_implicit_value = index + 1
                else:
                    value = str(next_implicit_value)
                    parsed_value = next_implicit_value
                    next_implicit_value += 1

            if parsed_value is not None:
                resolved_entry_values[entry.c_name] = parsed_value

            suffix = "," if index + 1 < len(symbol.entries) else ");"
            lines.append(f"      {literal_name} => {value}{suffix}")

        return lines

    def _render_enum_as_integer_subtype(self, symbol: AdaSymbol) -> list[str]:
        if not symbol.entries:
            return [self._comment_for_symbol(symbol, reason="Enum without entries")]

        name = self._symbol_name(symbol)
        target = self._enum_integer_target_type(symbol)
        lines = [f"   subtype {name} is {target};", ""]
        enum_values = ADA_CONFIG.get("enum_literal_names", {}).get(symbol.c_name, {})

        resolved_entry_values: dict[str, int] = {}
        next_implicit_value = 0
        for index, entry in enumerate(symbol.entries):
            literal_name = enum_values.get(entry.c_name, self._enum_literal_name(symbol, entry))
            if entry.value is not None:
                rendered = self._render_enum_integer_expression(
                    entry.value,
                    resolved_entry_values,
                )
                if rendered is None:
                    value = entry.value
                    parsed_value = self._parse_enum_integer(entry.value)
                else:
                    value, parsed_value = rendered

                next_implicit_value = None if parsed_value is None else parsed_value + 1
            else:
                if next_implicit_value is None:
                    value = str(index)
                    parsed_value = index
                    next_implicit_value = index + 1
                else:
                    value = str(next_implicit_value)
                    parsed_value = next_implicit_value
                    next_implicit_value += 1

            if parsed_value is not None:
                resolved_entry_values[entry.c_name] = parsed_value

            lines.append(f"   {literal_name} : constant {name} := {value};")

        return lines

    def _render_bitflag(self, symbol: AdaSymbol) -> list[str]:
        if symbol.type is None:
            return [self._comment_for_symbol(symbol, reason="Bitflag without type metadata")]

        policy = self._bitflag_policy(symbol)
        if policy == "integer_subtype_and_constants":
            return self._render_bitflag_as_integer_subtype(symbol)
        if policy == "enum_with_representation":
            return self._render_bitflag_as_enum(symbol)

        return [self._comment_for_symbol(symbol, reason=f"Unsupported bitflag policy {policy!r}")]

    def _render_bitflag_as_integer_subtype(self, symbol: AdaSymbol) -> list[str]:
        if symbol.type is None:
            return [self._comment_for_symbol(symbol, reason="Bitflag without type metadata")]

        name = self._symbol_name(symbol)
        target = self._map_type(symbol, symbol.type, context="alias")
        lines = [f"   subtype {name} is {target};"]
        entry_names = {
            entry.c_name: self._bitflag_entry_name(symbol, entry.c_name)
            for entry in symbol.entries
        }

        for entry in symbol.entries:
            expression = self._bitflag_expression(symbol, entry.value, entry_names)
            lines.append("")
            if expression is None:
                lines.append(
                    f"   -- Unhandled bitflag value: {entry_names[entry.c_name]}"
                    f" => {entry.c_name} = {entry.value}"
                )
                continue

            lines.append(
                f"   {entry_names[entry.c_name]} : constant {name} := {expression};"
            )

        return lines

    def _render_bitflag_as_enum(self, symbol: AdaSymbol) -> list[str]:
        if symbol.type is None:
            return [self._comment_for_symbol(symbol, reason="Bitflag without type metadata")]
        if not symbol.entries:
            return [self._comment_for_symbol(symbol, reason="Bitflag without entries")]

        name = self._symbol_name(symbol)
        target = self._map_type(symbol, symbol.type, context="alias")
        entry_names = {
            entry.c_name: self._bitflag_entry_name(symbol, entry.c_name)
            for entry in symbol.entries
        }
        entry_values = {}
        for entry in symbol.entries:
            expression = self._bitflag_expression(symbol, entry.value, entry_names)
            if expression is None:
                return [
                    self._comment_for_symbol(
                        symbol,
                        reason=(
                            "Enum bitflag policy requires derivable values"
                            f" ({entry_names[entry.c_name]})"
                        ),
                    )
                ]
            entry_values[entry.c_name] = expression

        lines = [f"   type {name} is", "     ("]
        for index, entry in enumerate(symbol.entries):
            literal_name = entry_names[entry.c_name]
            suffix = "," if index + 1 < len(symbol.entries) else ")"
            lines.append(f"      {literal_name}{suffix}")

        lines.extend(
            [
                "   with",
                "     Convention => C,",
                f"     Size       => {target}'Size;",
                "",
                f"   for {name} use",
                "     (",
            ]
        )

        for index, entry in enumerate(symbol.entries):
            literal_name = entry_names[entry.c_name]
            suffix = "," if index + 1 < len(symbol.entries) else ");"
            lines.append(f"      {literal_name} => {entry_values[entry.c_name]}{suffix}")

        return lines

    def _render_opaque(self, symbol: AdaSymbol) -> list[str]:
        name = self._symbol_name(symbol)
        return [
            f"   type {name}_Object is null record;",
            f"   type {name}_Access is access all {name}_Object with",
            "     Convention => C;",
        ]

    def _render_struct(self, symbol: AdaSymbol) -> list[str]:
        name = self._symbol_name(symbol)
        if not symbol.members:
            return [
                f"   type {name} is null record with",
                "     Convention => C;",
            ]

        callback_lines = self._render_member_callback_types(symbol)
        lines = []
        if callback_lines:
            lines.extend(callback_lines)
            lines.append("")

        lines.append(f"   type {name} is record")
        for member in symbol.members:
            member_name = self._member_name(symbol, member.c_name)
            member_type = self._member_render_type(symbol, member)
            member_name = self._avoid_type_name_collision(member_name, member_type)
            default_expr = self._member_default_override(symbol, member.c_name)
            if default_expr is None:
                lines.append(f"      {member_name} : {member_type};")
            else:
                lines.append(f"      {member_name} : {member_type} := {default_expr};")

        lines.extend(["   end record with", "     Convention => C;"])
        return lines

    def _render_union(self, symbol: AdaSymbol) -> list[str]:
        name = self._symbol_name(symbol)
        if not symbol.members:
            return [self._comment_for_symbol(symbol, reason="Union without members")]

        callback_lines = self._render_member_callback_types(symbol)
        variant_type = f"{name}_Variants"
        variant_name = "Variant"
        variant_literals = [
            f"{self._member_name(symbol, member.c_name)}_Field"
            for member in symbol.members
        ]

        lines = []
        if callback_lines:
            lines.extend(callback_lines)
            lines.append("")

        lines.extend([f"   type {variant_type} is", "     ("])
        for index, literal_name in enumerate(variant_literals):
            suffix = "," if index + 1 < len(variant_literals) else ");"
            lines.append(f"      {literal_name}{suffix}")

        lines.append("")
        lines.append(
            f"   type {name} ({variant_name} : {variant_type} := {variant_literals[0]}) is record"
        )
        lines.append(f"      case {variant_name} is")

        for literal_name, member in zip(variant_literals, symbol.members, strict=True):
            member_name = self._member_name(symbol, member.c_name)
            member_type = self._member_render_type(symbol, member)
            member_name = self._avoid_type_name_collision(member_name, member_type)
            lines.append(f"         when {literal_name} =>")
            lines.append(f"            {member_name} : {member_type};")

        lines.extend(
            [
                "      end case;",
                "   end record with",
                "     Unchecked_Union,",
                "     Convention => C;",
            ]
        )
        return lines

    def _render_callback(self, symbol: AdaSymbol) -> list[str]:
        signature = symbol.type.function_pointer if symbol.type is not None else None
        if signature is None:
            return [self._comment_for_symbol(symbol, reason="Callback without signature metadata")]

        params = self._render_params(
            symbol,
            signature.params,
            callback_mode=True,
        )
        return_type = self._map_type(symbol, signature.return_type, context="return")
        kind = "procedure" if return_type == "void" else "function"
        lines = self._render_signature(
            keyword=f"type {self._symbol_name(symbol)} is access {kind}",
            params=params,
            return_type=None if kind == "procedure" else return_type,
        )
        lines.extend(["   with Convention => C;"])
        return [f"   {line}" if index == 0 else line for index, line in enumerate(lines)]

    def _render_function(self, symbol: AdaSymbol) -> list[str]:
        if symbol.type is None:
            return [self._comment_for_symbol(symbol, reason="Function without type metadata")]

        return_type = self._function_return_type(symbol)
        kind = "procedure" if return_type == "void" else "function"
        params = self._render_params(symbol, symbol.params)
        lines = self._render_signature(
            keyword=f"{kind} {self._symbol_name(symbol)}",
            params=params,
            return_type=None if kind == "procedure" else return_type,
        )
        lines.extend(
            [
                "   with",
                "     Import        => True,",
                "     Convention    => C,",
                f'     External_Name => "{symbol.c_name}";',
            ]
        )
        return [f"   {line}" if index == 0 else line for index, line in enumerate(lines)]

    def _render_property(self, symbol: AdaSymbol) -> list[str]:
        if symbol.value is None:
            return [self._comment_for_symbol(symbol, reason="Property without value")]

        value = symbol.value
        if value.startswith('"') and value.endswith('"'):
            value = value
        else:
            value = json.dumps(value)

        return [
            f"   {self._property_name(symbol)} : constant String := {value};",
        ]

    def _render_const(self, symbol: AdaSymbol) -> list[str]:
        if self.package_symbol_counts.get(symbol.c_name, 0) > 1:
            return [self._comment_for_symbol(symbol, reason="Multiple const variants")]

        rendered = self._const_value(symbol)
        if rendered is None:
            return [self._comment_for_symbol(symbol, reason="Unhandled")]

        name = self._symbol_name(symbol)
        if rendered.decl_type is None:
            return [f"   {name} : constant := {rendered.expr};"]

        return [f"   {name} : constant {rendered.decl_type} := {rendered.expr};"]

    def _render_signature(
        self,
        *,
        keyword: str,
        params: list[str],
        return_type: str | None,
    ) -> list[str]:
        if not params:
            line = keyword
            if return_type is not None:
                line += f" return {return_type}"
            return [line]

        lines = [keyword, f"     ({params[0]}"]
        for param in params[1:]:
            lines.append(f"      {param}")

        closing = ")"
        if return_type is not None:
            closing += f" return {return_type}"
        lines[-1] += closing
        return lines

    def _render_params(
        self,
        symbol: AdaSymbol,
        params: list[IRParam],
        *,
        callback_mode: bool = False,
    ) -> list[str]:
        rendered = []
        for index, param in enumerate(params):
            param_name = self._param_name(symbol, param.c_name or f"Param_{index + 1}")
            param_type = self._map_param_type(
                symbol,
                param_name=param_name,
                param=param,
                callback_mode=callback_mode,
            )
            mode = self._param_mode(
                symbol,
                param_name=param_name,
                c_name=param.c_name,
                param_type=param_type,
            )
            rendered_name = self._avoid_type_name_collision(param_name, param_type)
            rendered.append(f"{rendered_name} : {mode}{param_type};")

        if rendered:
            rendered[-1] = rendered[-1][:-1]
        return rendered

    def _map_param_type(
        self,
        symbol: AdaSymbol,
        *,
        param_name: str,
        param: IRParam,
        callback_mode: bool,
    ) -> str:
        override = ADA_CONFIG.get("symbol_overrides", {}).get(symbol.c_name, {})
        arg_overrides = override.get("arg_overrides", {})
        if param_name in arg_overrides:
            return self._use_type(arg_overrides[param_name])
        if param.c_name in arg_overrides:
            return self._use_type(arg_overrides[param.c_name])

        context = "callback_param" if callback_mode else "param"
        return self._map_type(symbol, param.type, context=context)

    def _function_return_type(self, symbol: AdaSymbol) -> str:
        override = ADA_CONFIG.get("symbol_overrides", {}).get(symbol.c_name, {})
        if "return_override" in override:
            return self._use_type(override["return_override"])

        return self._map_type(symbol, symbol.type, context="return")

    def _member_type_override(
        self,
        symbol: AdaSymbol,
        member_name: str,
    ) -> str | None:
        return (
            ADA_CONFIG.get("member_type_overrides", {})
            .get(symbol.c_name, {})
            .get(member_name)
        )

    def _member_name(self, symbol: AdaSymbol, c_name: str) -> str:
        return sanitize_ada_identifier(
            ADA_CONFIG.get("member_name_overrides", {})
            .get(symbol.c_name, {})
            .get(c_name, c_symbol_to_ada_identifier(c_name))
        )

    def _member_callback_type_name(self, symbol: AdaSymbol, c_name: str) -> str:
        return sanitize_ada_identifier(f"{self._member_name(symbol, c_name)}_Callback")

    def _member_render_type(self, symbol: AdaSymbol, member: IRMember) -> str:
        member_override = self._member_type_override(symbol, member.c_name)
        if member_override is not None:
            return self._use_type(member_override)

        if member.type.function_pointer is not None:
            return self._use_type(self._member_callback_type_name(symbol, member.c_name))

        return self._map_type(symbol, member.type, context="field")

    def _render_member_callback_types(self, symbol: AdaSymbol) -> list[str]:
        lines = []
        for member in symbol.members:
            signature = member.type.function_pointer
            if signature is None:
                continue

            callback_type_name = self._member_callback_type_name(symbol, member.c_name)
            params = self._render_params(
                symbol,
                signature.params,
                callback_mode=True,
            )
            return_type = self._map_type(symbol, signature.return_type, context="return")
            kind = "procedure" if return_type == "void" else "function"
            rendered = self._render_signature(
                keyword=f"type {callback_type_name} is access {kind}",
                params=params,
                return_type=None if kind == "procedure" else return_type,
            )
            rendered.extend(["   with Convention => C;"])
            lines.extend(
                f"   {line}" if index == 0 else line
                for index, line in enumerate(rendered)
            )
            lines.append("")

        if lines:
            lines.pop()

        return lines

    def _avoid_type_name_collision(self, name: str, type_name: str) -> str:
        normalized_type_name = type_name.removeprefix("access constant ")
        normalized_type_name = normalized_type_name.removeprefix("access all ")
        normalized_type_name = normalized_type_name.removeprefix("access ")
        simple_type_name = normalized_type_name.split(".")[-1]
        if name.lower() == simple_type_name.lower():
            return sanitize_ada_identifier(f"{name}_Value")

        return name

    def _member_default_override(
        self,
        symbol: AdaSymbol,
        member_name: str,
    ) -> str | None:
        return (
            ADA_CONFIG.get("member_default_overrides", {})
            .get(symbol.c_name, {})
            .get(member_name)
        )

    def _bitflag_entry_name(self, symbol: AdaSymbol, c_name: str) -> str:
        return (
            ADA_CONFIG.get("bitflag_constant_names", {})
            .get(symbol.c_name, {})
            .get(c_name, c_symbol_to_ada_identifier(c_name))
        )

    def _bitflag_policy(self, symbol: AdaSymbol) -> str:
        config = ADA_CONFIG.get("bitflag_policy", {})
        symbol_policies = config.get("symbol_policies", {})
        if symbol.c_name in symbol_policies:
            return symbol_policies[symbol.c_name]

        if symbol.c_name in config.get("enum_allowlist", set()):
            return "enum_with_representation"

        return config.get("default", "integer_subtype_and_constants")

    def _enum_policy(self, symbol: AdaSymbol) -> str:
        config = ADA_CONFIG.get("enum_policy", {})
        symbol_policies = config.get("symbol_policies", {})
        if symbol.c_name in symbol_policies:
            return symbol_policies[symbol.c_name]

        if symbol.c_name in config.get("integer_subtype_allowlist", set()):
            return "integer_subtype_and_constants"

        return config.get("default", "enum_with_representation")

    def _enum_integer_target_type(self, symbol: AdaSymbol) -> str:
        target = ADA_CONFIG.get("enum_integer_type_overrides", {}).get(symbol.c_name)
        if target is not None:
            return self._use_type(target)

        return self._use_type("C.int")

    def _const_value(
        self,
        symbol: AdaSymbol,
        *,
        value: str | None = None,
        trail: set[str] | None = None,
    ) -> _RenderedConst | None:
        text = symbol.value if value is None else value
        if text is None:
            return None

        text = text.strip()
        if not text:
            return None

        active_trail = set() if trail is None else set(trail)
        active_trail.add(symbol.c_name)

        while text.startswith("(") and text.endswith(")") and self._balanced_parens(text[1:-1]):
            text = text[1:-1].strip()

        if len(text) >= 2 and text[0] == text[-1] == '"':
            return _RenderedConst(expr=text, kind="string", decl_type="String")

        cast_match = _CONST_CAST_RE.match(text)
        if cast_match is not None:
            cast_type = self._use_type(
                self._map_type(
                    symbol,
                    NormalizedType(
                        raw=cast_match.group(1).strip(),
                        base=cast_match.group(1).strip(),
                    ),
                    context="alias",
                )
            )
            rendered = self._const_value(
                symbol,
                value=cast_match.group(2),
                trail=active_trail,
            )
            if rendered is None:
                return None

            return _RenderedConst(
                expr=f"{cast_type} ({rendered.expr})",
                kind=rendered.kind,
                decl_type=cast_type,
            )

        if "|" in text:
            parts = self._split_top_level(text, "|")
            if len(parts) > 1:
                rendered_parts = [
                    self._const_value(symbol, value=part, trail=active_trail)
                    for part in parts
                ]
                if any(part is None or part.kind != "integer" for part in rendered_parts):
                    return None

                part_types = {
                    part.decl_type
                    for part in rendered_parts
                    if part is not None and part.decl_type is not None
                }
                if len(part_types) == 1:
                    decl_type = next(iter(part_types))
                elif any(type_name is not None and type_name.endswith("_64") for type_name in part_types):
                    decl_type = self._use_type("Interfaces.Unsigned_64")
                else:
                    decl_type = self._use_type("Interfaces.Unsigned_32")

                return _RenderedConst(
                    expr=" or ".join(part.expr for part in rendered_parts if part is not None),
                    kind="integer",
                    decl_type=decl_type,
                )

        if "<<" in text:
            parts = self._split_top_level(text, "<<")
            if len(parts) == 2:
                left = self._const_value(symbol, value=parts[0], trail=active_trail)
                right = self._const_value(symbol, value=parts[1], trail=active_trail)
                if left is None or right is None:
                    return None
                if left.kind != "integer" or right.kind != "integer":
                    return None
                if left.expr != "1":
                    return None

                return _RenderedConst(
                    expr=f"2 ** {right.expr}",
                    kind="integer",
                    decl_type=left.decl_type or self._use_type("Interfaces.Unsigned_32"),
                )

        if integer_rendered := self._integer_const_value(text):
            return integer_rendered

        if real_rendered := self._real_const_value(text):
            return real_rendered

        if "(" in text or ")" in text or "," in text:
            return None

        referenced = self.symbol_index.get(text)
        if referenced is None or referenced.kind != "const":
            return None
        if referenced.c_name in active_trail:
            return None

        rendered = self._const_value(referenced, trail=active_trail)
        if rendered is None:
            return None

        return _RenderedConst(
            expr=self._qualified_symbol_name(referenced),
            kind=rendered.kind,
            decl_type=rendered.decl_type,
        )

    def _bitflag_expression(
        self,
        symbol: AdaSymbol,
        value: str | None,
        entry_names: dict[str, str],
    ) -> str | None:
        if value is None:
            return None

        text = value.strip()
        if not text:
            return None

        while text.startswith("(") and text.endswith(")") and self._balanced_parens(text[1:-1]):
            text = text[1:-1].strip()

        if "|" in text:
            parts = self._split_top_level(text, "|")
            normalized_parts = [
                self._bitflag_expression(symbol, part, entry_names)
                for part in parts
            ]
            if any(part is None for part in normalized_parts):
                return None
            return " or ".join(normalized_parts)

        if "<<" in text:
            parts = self._split_top_level(text, "<<")
            if len(parts) != 2:
                return None

            left = self._normalize_numeric_literal(parts[0].strip())
            right = self._normalize_numeric_literal(parts[1].strip())
            if left is None or right is None or left != "1":
                return None

            return f"2 ** {right}"

        if "(" in text or ")" in text:
            return None

        if text in entry_names:
            return entry_names[text]

        if text.startswith("SDL_"):
            return c_symbol_to_ada_identifier(text)

        return self._normalize_numeric_literal(text)

    def _param_mode(
        self,
        symbol: AdaSymbol,
        *,
        param_name: str,
        c_name: str | None,
        param_type: str,
    ) -> str:
        override = ADA_CONFIG.get("symbol_overrides", {}).get(symbol.c_name, {})
        param_modes = override.get("param_modes", {})

        if param_name in param_modes:
            return self._normalize_param_mode(param_modes[param_name])

        if c_name is not None and c_name in param_modes:
            return self._normalize_param_mode(param_modes[c_name])

        default_mode = override.get("default_param_mode")
        if default_mode is not None:
            return self._normalize_param_mode(default_mode)

        if param_type.startswith("access "):
            return ""

        return "in "

    def _normalize_param_mode(self, mode: str) -> str:
        if mode == "":
            return ""

        return mode if mode.endswith(" ") else f"{mode} "

    def _parse_enum_integer(self, text: str) -> int | None:
        literal = text.strip()
        while (
            literal.startswith("(")
            and literal.endswith(")")
            and self._balanced_parens(literal)
        ):
            inner = literal[1:-1].strip()
            if not inner or inner == literal:
                break
            literal = inner

        match = _INTEGER_LITERAL_RE.fullmatch(literal)
        if match is None:
            return None

        sign = match.group("sign")
        body = match.group("body")
        return int(f"{sign}{body}", 0)

    def _render_enum_integer_expression(
        self,
        text: str,
        resolved_entry_values: dict[str, int],
    ) -> tuple[str, int] | None:
        literal = text.strip()
        if not literal:
            return None

        while (
            literal.startswith("(")
            and literal.endswith(")")
            and self._balanced_parens(literal)
        ):
            inner = literal[1:-1].strip()
            if not inner or inner == literal:
                break
            literal = inner

        cast_match = _CONST_CAST_RE.match(literal)
        if cast_match is not None:
            return self._render_enum_integer_expression(
                cast_match.group(2),
                resolved_entry_values,
            )

        if "|" in literal:
            parts = self._split_top_level(literal, "|")
            if len(parts) > 1:
                rendered_parts = [
                    self._render_enum_integer_expression(part, resolved_entry_values)
                    for part in parts
                ]
                if any(part is None for part in rendered_parts):
                    return None

                value = 0
                for _, part_value in rendered_parts:
                    value |= part_value

                return str(value), value

        if "<<" in literal:
            parts = self._split_top_level(literal, "<<")
            if len(parts) == 2:
                left = self._render_enum_integer_expression(parts[0], resolved_entry_values)
                right = self._render_enum_integer_expression(parts[1], resolved_entry_values)
                if left is None or right is None:
                    return None

                value = left[1] << right[1]
                return str(value), value

        normalized = self._normalize_numeric_literal(literal)
        parsed = self._parse_enum_integer(literal)
        if normalized is not None and parsed is not None:
            return normalized, parsed

        if literal in resolved_entry_values:
            value = resolved_entry_values[literal]
            return str(value), value

        return None

    def _integer_const_value(self, text: str) -> _RenderedConst | None:
        match = _INTEGER_LITERAL_RE.fullmatch(text)
        if match is None:
            return None

        sign = match.group("sign")
        body = match.group("body")
        suffix = match.group("suffix").upper()
        value = int(f"{sign}{body}", 0)

        expr = self._normalize_numeric_literal(text)
        if expr is None:
            return None

        decl_type = None
        if "U" in suffix or body.lower().startswith("0x"):
            width = 64 if suffix.count("L") >= 2 or value > 0xFFFFFFFF else 32
            decl_type = self._use_type(f"Interfaces.Unsigned_{width}")
        elif suffix.count("L") >= 2:
            decl_type = self._use_type("Interfaces.Integer_64")

        return _RenderedConst(expr=expr, kind="integer", decl_type=decl_type)

    def _real_const_value(self, text: str) -> _RenderedConst | None:
        match = _FLOAT_LITERAL_RE.fullmatch(text)
        if match is None:
            return None

        expr = f"{match.group('sign')}{match.group('body')}"
        decl_type = None
        if match.group("suffix"):
            decl_type = self._use_type("C.C_float")

        return _RenderedConst(expr=expr, kind="real", decl_type=decl_type)

    def _normalize_numeric_literal(self, text: str) -> str | None:
        literal = text.strip()
        if not literal:
            return None

        sign = ""
        if literal.startswith("-"):
            sign = "-"
            literal = literal[1:].strip()
            if not literal:
                return None

        suffix_match = _INTEGER_SUFFIX_RE.fullmatch(literal)
        if suffix_match is not None:
            literal = suffix_match.group(1)

        if literal.lower().startswith("0x"):
            return f"{sign}16#{literal[2:].upper()}#"

        if literal.isdigit():
            return f"{sign}{literal}"

        return None

    def _balanced_parens(self, text: str) -> bool:
        depth = 0
        for char in text:
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
                if depth < 0:
                    return False
        return depth == 0

    def _split_top_level(self, text: str, operator: str) -> list[str]:
        parts = []
        depth = 0
        start = 0
        index = 0
        while index < len(text):
            char = text[index]
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
            elif depth == 0 and text.startswith(operator, index):
                parts.append(text[start:index].strip())
                index += len(operator)
                start = index
                continue
            index += 1

        parts.append(text[start:].strip())
        return parts

    def _map_type(
        self,
        symbol: AdaSymbol,
        ty: NormalizedType | None,
        *,
        context: str,
    ) -> str:
        if ty is None:
            return self._use_type("System.Address")

        raw = ty.raw

        if context == "return" and raw in {"char*", "const char*"}:
            return self._use_type("CS.chars_ptr")

        if context == "callback_param" and raw in {"char*", "const char*"}:
            return self._use_type("CS.chars_ptr")

        if context == "param" and raw == "const char*":
            return self._use_type("C.char_array")

        if raw == "char*[]":
            return self._use_type("access CS.chars_ptr_array")

        if raw in {"char**", "const char**"}:
            return self._use_type("System.Address")

        if ty.base == "void" and ty.pointer_depth == 1:
            return self._use_type("System.Address")

        if ty.base == "void" and ty.pointer_depth == 2:
            return self._use_type("access System.Address")

        reused_type = ADA_CONFIG.get("opaque_pointer_reuse", {}).get(ty.base)
        if reused_type is not None and ty.pointer_depth > 0:
            return self._use_type(reused_type)

        support_type_override = ADA_CONFIG.get("support_type_overrides", {}).get(ty.base)
        if support_type_override is not None:
            if ty.pointer_depth == 0:
                return self._use_type(support_type_override)
            if ty.pointer_depth == 1:
                qualifier = "access constant " if ty.const else "access "
                return self._use_type(f"{qualifier}{support_type_override}")
            return self._use_type("System.Address")

        package_alias = (
            ADA_CONFIG.get("package_scalar_aliases", {})
            .get(self.package_name, {})
            .get(ty.base)
        )
        if package_alias is not None and ty.pointer_depth == 0:
            return self._use_type(package_alias)
        if package_alias is not None and ty.pointer_depth == 1:
            qualifier = "access constant " if ty.const else "access "
            return self._use_type(f"{qualifier}{package_alias}")

        scalar_type = _SCALAR_TYPE_MAP.get(ty.base)
        if scalar_type is not None:
            if ty.pointer_depth == 0:
                return self._use_type(scalar_type)
            if ty.pointer_depth == 1:
                qualifier = "access constant " if ty.const else "access "
                return self._use_type(f"{qualifier}{scalar_type}")
            return self._use_type("System.Address")

        referenced = self.symbol_index.get(ty.base)
        if referenced is None:
            if ty.pointer_depth > 0:
                return self._use_type("System.Address")
            return self._use_type(c_symbol_to_ada_identifier(ty.base))

        referenced_header = _symbol_header(referenced)
        if referenced_header is not None and is_deferred_header(referenced_header):
            if ty.pointer_depth > 0:
                return self._use_type("System.Address")
            return self._use_type(c_symbol_to_ada_identifier(ty.base))

        referenced_package = self.package_index.get(ty.base)
        name = self._symbol_name(referenced)
        if referenced_package is not None and referenced_package != self.package_name:
            self.withs.add(referenced_package)
            name = f"{referenced_package}.{name}"

        if referenced.kind == "opaque":
            if ty.pointer_depth > 0:
                return self._use_type(f"{name}_Access")
            return self._use_type(f"{name}_Object")

        if ty.pointer_depth == 0:
            return self._use_type(name)

        if ty.pointer_depth == 1:
            qualifier = "access constant " if ty.const else "access "
            return self._use_type(f"{qualifier}{name}")

        return self._use_type("System.Address")

    def _use_type(self, type_name: str) -> str:
        if self.package_name == "SDL.Raw.System" and "System." in type_name:
            type_name = type_name.replace("System.", "Standard.System.", 1)

        stripped = type_name
        for prefix in ("aliased ", "access constant ", "access all ", "access "):
            if stripped.startswith(prefix):
                stripped = stripped[len(prefix) :]
                break

        if stripped.startswith("Interfaces.C.Extensions."):
            self.withs.add("Interfaces.C.Extensions")
        elif stripped.startswith("Interfaces.C.Strings."):
            self.withs.add("Interfaces.C.Strings")
        elif stripped.startswith("Interfaces.C.Pointers."):
            self.withs.add("Interfaces.C.Pointers")
        elif stripped.startswith("Interfaces.C."):
            self.withs.add("Interfaces.C")
        elif stripped.startswith("Interfaces."):
            self.withs.add("Interfaces")
        elif stripped.startswith("C."):
            self.withs.add("Interfaces.C")
        elif stripped.startswith("CE."):
            self.withs.add("Interfaces.C.Extensions")
        elif stripped.startswith("CS."):
            self.withs.add("Interfaces.C.Strings")
        elif stripped.startswith("System."):
            self.withs.add("System")
        elif stripped.startswith("SDL."):
            self.withs.add(stripped.rsplit(".", 1)[0])

        return type_name

    def _qualified_symbol_name(self, symbol: AdaSymbol) -> str:
        name = self._symbol_name(symbol)
        package_name = self.package_index.get(symbol.c_name)
        if package_name is not None and package_name != self.package_name:
            self.withs.add(package_name)
            return f"{package_name}.{name}"

        return name

    def _symbol_name(self, symbol: AdaSymbol) -> str:
        return c_symbol_to_ada_identifier(symbol.c_name)

    def _param_name(self, symbol: AdaSymbol, c_name: str) -> str:
        override = ADA_CONFIG.get("symbol_overrides", {}).get(symbol.c_name, {})
        arg_names = override.get("arg_names", {})
        if c_name in arg_names:
            return sanitize_ada_identifier(arg_names[c_name])

        return sanitize_ada_identifier(c_symbol_to_ada_identifier(c_name))

    def _enum_literal_name(self, symbol: AdaSymbol, entry) -> str:
        prefix = os.path.commonprefix([symbol.c_name, entry.c_name])
        if prefix.endswith("_"):
            suffix = entry.c_name[len(prefix) :]
        else:
            suffix = entry.c_name.removeprefix("SDL_")
        return c_symbol_to_ada_identifier(suffix)

    def _property_name(self, symbol: AdaSymbol) -> str:
        property_names = ADA_CONFIG.get("property_ada_names", {})
        if symbol.c_name in property_names:
            return property_names[symbol.c_name]

        raw_name = symbol.c_name
        if raw_name.startswith("SDL_PROP_"):
            raw_name = raw_name[len("SDL_PROP_") :]
        return f"{c_symbol_to_ada_identifier(raw_name)}_Property"

    def _comment_for_symbol(self, symbol: AdaSymbol, *, reason: str) -> str:
        origin = (
            f"{symbol.origin.header}:{symbol.origin.line}"
            if symbol.origin is not None
            else "<unknown>"
        )
        return (
            f"   --  {reason}: {symbol.kind} {self._symbol_name(symbol)}"
            f" => {symbol.c_name} ({origin})"
        )


def _render_package_stub(
    package_name: str,
    symbols: list[AdaSymbol],
    *,
    all_symbols: list[AdaSymbol] | None = None,
) -> str:
    renderer = _PackageRenderer(
        package_name=package_name,
        symbols=symbols,
        all_symbols=all_symbols or symbols,
    )
    return renderer.render()


def _package_render_metadata(
    package_name: str,
    symbols: list[AdaSymbol],
    *,
    all_symbols: list[AdaSymbol],
) -> dict[str, list[str]]:
    renderer = _PackageRenderer(
        package_name=package_name,
        symbols=symbols,
        all_symbols=all_symbols,
    )
    renderer.render()

    package_withs = sorted(renderer.withs)
    package_dependencies = sorted(
        with_name for with_name in package_withs if with_name.startswith("SDL.Raw.")
    )
    return {
        "package_withs": package_withs,
        "package_dependencies": package_dependencies,
    }


def _write_package_stubs(symbols: list[AdaSymbol]):
    out_dir = "out/ada/src"
    os.makedirs(out_dir, exist_ok=True)

    grouped = _group_symbols(symbols)
    for package_name, package_symbols in grouped.items():
        output = os.path.join(out_dir, package_to_output_file(package_name))
        with open(output, "w") as f:
            f.write(
                _render_package_stub(
                    package_name,
                    package_symbols,
                    all_symbols=symbols,
                )
            )


def _write_manifest(symbols: list[AdaSymbol]):
    packages = defaultdict(list)
    support_headers = defaultdict(list)
    deferred_headers = defaultdict(list)
    unmapped_headers = defaultdict(list)

    for symbol in symbols:
        header = _symbol_header(symbol)
        if header is None:
            unmapped_headers["<unknown>"].append(symbol)
            continue

        if is_support_header(header):
            support_headers[header].append(symbol)
            continue

        if is_deferred_header(header):
            deferred_headers[header].append(symbol)
            continue

        package_name = header_to_package_name(header)
        if package_name is None:
            unmapped_headers[header].append(symbol)
            continue

        packages[package_name].append(symbol)

    package_metadata = {
        package_name: _package_render_metadata(
            package_name,
            package_symbols,
            all_symbols=symbols,
        )
        for package_name, package_symbols in sorted(packages.items())
    }
    support_symbol_classifications = {}
    configured_support_classes = ADA_CONFIG.get("support_symbol_classifications", {})
    for header, header_symbols in sorted(support_headers.items()):
        for symbol in header_symbols:
            classification = configured_support_classes.get(symbol.c_name)
            if classification is None:
                continue

            support_symbol_classifications[symbol.c_name] = {
                "header": header,
                "kind": symbol.kind,
                "classification": classification,
            }

    configured_deferred_classes = ADA_CONFIG.get("deferred_header_classifications", {})
    deferred_header_classifications = {
        header: {
            "classification": configured_deferred_classes.get(header, "deferred"),
            "symbol_count": len(header_symbols),
        }
        for header, header_symbols in sorted(deferred_headers.items())
    }

    manifest = {
        "packages": {
            package_name: [asdict(symbol) for symbol in package_symbols]
            for package_name, package_symbols in sorted(packages.items())
        },
        "package_withs": {
            package_name: metadata["package_withs"]
            for package_name, metadata in package_metadata.items()
        },
        "package_dependencies": {
            package_name: metadata["package_dependencies"]
            for package_name, metadata in package_metadata.items()
        },
        "support_headers": {
            header: [asdict(symbol) for symbol in header_symbols]
            for header, header_symbols in sorted(support_headers.items())
        },
        "support_symbol_classifications": support_symbol_classifications,
        "deferred_headers": {
            header: [asdict(symbol) for symbol in header_symbols]
            for header, header_symbols in sorted(deferred_headers.items())
        },
        "deferred_header_classifications": deferred_header_classifications,
        "unmapped_headers": {
            header: [asdict(symbol) for symbol in header_symbols]
            for header, header_symbols in sorted(unmapped_headers.items())
        },
    }

    os.makedirs("out/ada", exist_ok=True)
    with open("out/ada/ada-manifest.json", "w") as f:
        json.dump(manifest, f, indent=2)


class Visitor(AdaIRCollector):
    def __del__(self) -> None:
        for symbol in self.symbols:
            _ALL_SYMBOLS[_symbol_key(symbol)] = symbol

        symbols = list(_ALL_SYMBOLS.values())
        _write_manifest(symbols)
        _write_package_stubs(symbols)
