import unittest

from ada_ir import AdaSymbol
from gen.ada import _group_symbols, _render_package_stub
from gen.ada_config import (
    c_symbol_to_ada_identifier,
    header_to_package_name,
    is_deferred_header,
    is_support_header,
    package_to_output_file,
)
from provenance import SourceOrigin


def _symbol(
    *,
    c_name: str,
    kind: str,
    header: str,
    line: int = 1,
    value: str | None = None,
) -> AdaSymbol:
    return AdaSymbol(
        kind=kind,
        c_name=c_name,
        ada_package_hint=None,
        origin=SourceOrigin(unit="SDL", header=header, line=line),
        value=value,
    )


class AdaConfigTests(unittest.TestCase):
    def test_header_mapping_uses_existing_raw_package_names(self):
        self.assertEqual(header_to_package_name("SDL_assert.h"), "SDL.Raw.Assert")
        self.assertEqual(header_to_package_name("SDL_iostream.h"), "SDL.Raw.IOStream")
        self.assertEqual(header_to_package_name("SDL_utf8.h"), "SDL.Raw.UTF_8")

    def test_c_symbol_name_conversion_matches_raw_layer_style(self):
        self.assertEqual(c_symbol_to_ada_identifier("SDL_RunApp"), "Run_App")
        self.assertEqual(
            c_symbol_to_ada_identifier("SDL_GDKSuspendComplete"),
            "GDK_Suspend_Complete",
        )
        self.assertEqual(
            c_symbol_to_ada_identifier("SDL_main_func"),
            "Main_Function",
        )
        self.assertEqual(
            c_symbol_to_ada_identifier("SDL_PropertiesID"),
            "ID",
        )
        self.assertEqual(
            c_symbol_to_ada_identifier("SDL_IOStreamInterface"),
            "IO_Stream_Interface",
        )

    def test_header_classification_separates_support_and_deferred_work(self):
        self.assertTrue(is_support_header("SDL_stdinc.h"))
        self.assertTrue(is_deferred_header("SDL_gpu.h"))
        self.assertFalse(is_support_header("SDL_assert.h"))
        self.assertFalse(is_deferred_header("SDL_assert.h"))

    def test_package_output_file_matches_sdl3ada_filenames(self):
        self.assertEqual(package_to_output_file("SDL.Raw.Assert"), "sdl-raw-assert.ads")
        self.assertEqual(
            package_to_output_file("SDL.Raw.IOStream"), "sdl-raw-iostream.ads"
        )


class AdaScaffoldTests(unittest.TestCase):
    def test_group_symbols_uses_origin_headers_and_skips_non_mvp_families(self):
        grouped = _group_symbols(
            [
                _symbol(
                    c_name="SDL_SetMainReady",
                    kind="function",
                    header="SDL3/SDL_main.h",
                ),
                _symbol(
                    c_name="SDL_malloc",
                    kind="function",
                    header="SDL3/SDL_stdinc.h",
                ),
                _symbol(
                    c_name="SDL_CreateGPUDevice",
                    kind="function",
                    header="SDL3/SDL_gpu.h",
                ),
            ]
        )

        self.assertEqual(sorted(grouped.keys()), ["SDL.Raw.Main"])
        self.assertEqual([symbol.c_name for symbol in grouped["SDL.Raw.Main"]], ["SDL_SetMainReady"])

    def test_render_package_stub_emits_real_opaque_declarations(self):
        stub = _render_package_stub(
            "SDL.Raw.Process",
            [
                _symbol(
                    c_name="SDL_Process",
                    kind="opaque",
                    header="SDL3/SDL_process.h",
                    line=44,
                )
            ],
        )

        self.assertIn("package SDL.Raw.Process is", stub)
        self.assertIn("type Process_Object is null record;", stub)
        self.assertIn("type Process_Access is access all Process_Object", stub)
        self.assertIn("end SDL.Raw.Process;", stub)

    def test_render_package_stub_uses_property_name_overrides(self):
        stub = _render_package_stub(
            "SDL.Raw.Properties",
            [
                _symbol(
                    c_name="SDL_PROP_NAME_STRING",
                    kind="property",
                    header="SDL3/SDL_properties.h",
                    value='"SDL.name"',
                )
            ],
        )

        self.assertIn('Name_Property : constant String := "SDL.name";', stub)


if __name__ == "__main__":
    unittest.main()
