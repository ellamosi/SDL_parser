import unittest
from unittest.mock import patch

from ada_ir import (
    AdaSymbol,
    FunctionSignature,
    IRMember,
    IRParam,
    IRValueEntry,
    NormalizedType,
)
from gen.ada import _group_symbols, _render_package_stub
from gen.ada_config import (
    ADA_CONFIG,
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
    type_: NormalizedType | None = None,
    members: list[IRMember] | None = None,
    params: list[IRParam] | None = None,
    entries: list[IRValueEntry] | None = None,
) -> AdaSymbol:
    return AdaSymbol(
        kind=kind,
        c_name=c_name,
        ada_package_hint=None,
        origin=SourceOrigin(unit="SDL", header=header, line=line),
        value=value,
        type=type_,
        members=members or [],
        params=params or [],
        entries=entries or [],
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
        self.assertEqual(
            c_symbol_to_ada_identifier("SDL_GLContextResetNotification"),
            "Gl_Context_Reset_Notifications",
        )
        self.assertEqual(c_symbol_to_ada_identifier("SDL_AtomicU32"), "Atomic_U32")
        self.assertEqual(
            c_symbol_to_ada_identifier("SDL_GetAtomicU32"),
            "Get_Atomic_U32",
        )
        self.assertEqual(c_symbol_to_ada_identifier("SDL_Delay"), "Wait_Delay")
        self.assertEqual(c_symbol_to_ada_identifier("type"), "Kind")
        self.assertEqual(c_symbol_to_ada_identifier("entry"), "Item")

    def test_header_classification_separates_support_and_deferred_work(self):
        self.assertTrue(is_support_header("SDL_stdinc.h"))
        self.assertFalse(is_deferred_header("SDL_gpu.h"))
        self.assertFalse(is_support_header("SDL_assert.h"))
        self.assertFalse(is_deferred_header("SDL_assert.h"))

    def test_package_output_file_matches_sdl3ada_filenames(self):
        self.assertEqual(package_to_output_file("SDL.Raw.Assert"), "sdl-raw-assert.ads")
        self.assertEqual(
            package_to_output_file("SDL.Raw.IOStream"), "sdl-raw-iostream.ads"
        )


class AdaScaffoldTests(unittest.TestCase):
    def test_group_symbols_uses_origin_headers_and_skips_support_headers(self):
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

        self.assertEqual(sorted(grouped.keys()), ["SDL.Raw.GPU", "SDL.Raw.Main"])
        self.assertEqual(
            [symbol.c_name for symbol in grouped["SDL.Raw.GPU"]],
            ["SDL_CreateGPUDevice"],
        )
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

    def test_render_package_stub_applies_package_prelude_and_ignores_symbols(self):
        stub = _render_package_stub(
            "SDL.Raw.Main",
            [
                _symbol(
                    c_name="SDL_PS2_SKIP_IOP_RESET",
                    kind="fn_macro",
                    header="SDL3/SDL_main.h",
                ),
                _symbol(
                    c_name="SDL_main_func",
                    kind="opaque",
                    header="SDL3/SDL_main.h",
                ),
            ],
        )

        self.assertIn(
            "subtype Window_Class_Styles is Interfaces.Unsigned_32;",
            stub,
        )
        self.assertIn("with Interfaces;", stub)
        self.assertIn("type Main_Function_Object is null record;", stub)
        self.assertNotIn("Ps_2_Skip_Iop_Reset", stub)

    def test_render_package_stub_inserts_post_alias_declarations(self):
        stub = _render_package_stub(
            "SDL.Raw.Properties",
            [
                _symbol(
                    c_name="SDL_PropertiesID",
                    kind="alias",
                    header="SDL3/SDL_properties.h",
                    type_=NormalizedType(raw="Uint32", base="Uint32"),
                ),
            ],
        )

        self.assertIn("subtype ID is Interfaces.Unsigned_32;", stub)
        self.assertGreater(
            stub.find("No_Properties : constant ID := 0;"),
            stub.find("subtype ID is Interfaces.Unsigned_32;"),
        )

    def test_render_package_stub_supports_symbol_templates(self):
        original_templates = dict(ADA_CONFIG.get("symbol_templates", {}))
        templates = dict(original_templates)
        templates["SDL_CustomID"] = [
            "subtype {name} is {type};",
            "",
            'Template_Marker : constant String := "{c_name}";',
        ]

        with patch.dict(ADA_CONFIG, {"symbol_templates": templates}, clear=False):
            stub = _render_package_stub(
                "SDL.Raw.Custom",
                [
                    _symbol(
                        c_name="SDL_CustomID",
                        kind="alias",
                        header="SDL3/SDL_custom.h",
                        type_=NormalizedType(raw="Uint32", base="Uint32"),
                    ),
                ],
            )

        self.assertIn("subtype Custom_Id is Interfaces.Unsigned_32;", stub)
        self.assertIn('Template_Marker : constant String := "SDL_CustomID";', stub)
        self.assertEqual(stub.count("subtype Custom_Id is Interfaces.Unsigned_32;"), 1)

    def test_render_package_stub_emits_bitflag_subtype_and_safe_constants(self):
        stub = _render_package_stub(
            "SDL.Raw.Init",
            [
                _symbol(
                    c_name="SDL_InitFlags",
                    kind="bitflag",
                    header="SDL3/SDL_init.h",
                    type_=NormalizedType(raw="Uint32", base="Uint32"),
                    entries=[
                        IRValueEntry(c_name="SDL_INIT_AUDIO", value="0x00000010u"),
                        IRValueEntry(c_name="SDL_INIT_VIDEO", value="(1u << 5)"),
                    ],
                ),
            ],
        )

        self.assertIn("subtype Init_Flags is Interfaces.Unsigned_32;", stub)
        self.assertIn("Init_Audio : constant Init_Flags := 16#00000010#;", stub)
        self.assertIn("Init_Video : constant Init_Flags := 2 ** 5;", stub)

    def test_render_package_stub_emits_allowlisted_bitflags_as_enums(self):
        original_policy = dict(ADA_CONFIG["bitflag_policy"])
        policy = dict(original_policy)
        policy["enum_allowlist"] = set(original_policy.get("enum_allowlist", set()))
        policy["enum_allowlist"].add("SDL_PowerFlags")

        with patch.dict(ADA_CONFIG, {"bitflag_policy": policy}, clear=False):
            stub = _render_package_stub(
                "SDL.Raw.Power",
                [
                    _symbol(
                        c_name="SDL_PowerFlags",
                        kind="bitflag",
                        header="SDL3/SDL_power.h",
                        type_=NormalizedType(raw="Uint32", base="Uint32"),
                        entries=[
                            IRValueEntry(c_name="SDL_POWER_UNKNOWN", value="0"),
                            IRValueEntry(c_name="SDL_POWER_CHARGING", value="(1u << 3)"),
                        ],
                    ),
                ],
            )

        self.assertIn("type Power_Flags is", stub)
        self.assertIn("Convention => C,", stub)
        self.assertIn("Size       => Interfaces.Unsigned_32'Size;", stub)
        self.assertIn("Unknown,", stub)
        self.assertIn("Charging)", stub)
        self.assertIn("Unknown => 0,", stub)
        self.assertIn("Charging => 2 ** 3);", stub)
        self.assertNotIn("subtype Power_Flags is", stub)

    def test_render_package_stub_continues_enum_values_after_negative_literal(self):
        stub = _render_package_stub(
            "SDL.Raw.Surface",
            [
                _symbol(
                    c_name="SDL_ScaleMode",
                    kind="enum",
                    header="SDL3/SDL_surface.h",
                    entries=[
                        IRValueEntry(c_name="SDL_SCALEMODE_INVALID", value="-1"),
                        IRValueEntry(c_name="SDL_SCALEMODE_NEAREST", value=None),
                        IRValueEntry(c_name="SDL_SCALEMODE_LINEAR", value=None),
                        IRValueEntry(c_name="SDL_SCALEMODE_PIXELART", value=None),
                    ],
                ),
            ],
        )

        self.assertIn("Scalemode_Invalid => -1,", stub)
        self.assertIn("Scalemode_Nearest => 0,", stub)
        self.assertIn("Scalemode_Linear => 1,", stub)
        self.assertIn("Scalemode_Pixelart => 2);", stub)

    def test_render_package_stub_can_emit_selected_enums_as_integer_subtypes(self):
        original_policy = dict(ADA_CONFIG["enum_policy"])
        policy = dict(original_policy)
        policy["integer_subtype_allowlist"] = set(
            original_policy.get("integer_subtype_allowlist", set())
        )
        policy["integer_subtype_allowlist"].add("SDL_TestEnum")

        original_types = dict(ADA_CONFIG.get("enum_integer_type_overrides", {}))
        enum_types = dict(original_types)
        enum_types["SDL_TestEnum"] = "Interfaces.Unsigned_32"

        with patch.dict(
            ADA_CONFIG,
            {
                "enum_policy": policy,
                "enum_integer_type_overrides": enum_types,
            },
            clear=False,
        ):
            stub = _render_package_stub(
                "SDL.Raw.Test",
                [
                    _symbol(
                        c_name="SDL_TestEnum",
                        kind="enum",
                        header="SDL3/SDL_test.h",
                        entries=[
                            IRValueEntry(c_name="SDL_TEST_ALPHA", value="0x20u"),
                            IRValueEntry(c_name="SDL_TEST_BETA", value="SDL_TEST_ALPHA"),
                            IRValueEntry(c_name="SDL_TEST_GAMMA", value="0x10u"),
                        ],
                    ),
                ],
            )

        self.assertIn("subtype Test_Enum is Interfaces.Unsigned_32;", stub)
        self.assertIn("Alpha : constant Test_Enum := 16#20#;", stub)
        self.assertIn("Beta : constant Test_Enum := 32;", stub)
        self.assertIn("Gamma : constant Test_Enum := 16#10#;", stub)
        self.assertNotIn("for Test_Enum use", stub)

    def test_render_package_stub_avoids_param_names_that_match_type_names(self):
        stub = _render_package_stub(
            "SDL.Raw.Video",
            [
                _symbol(
                    c_name="SDL_DisplayID",
                    kind="alias",
                    header="SDL3/SDL_video.h",
                    type_=NormalizedType(raw="Uint32", base="Uint32"),
                ),
                _symbol(
                    c_name="SDL_GetDisplayName",
                    kind="function",
                    header="SDL3/SDL_video.h",
                    type_=NormalizedType(
                        raw="const char*",
                        base="char",
                        const=True,
                        pointer_depth=1,
                    ),
                    params=[
                        IRParam(
                            c_name="displayID",
                            type=NormalizedType(
                                raw="SDL_DisplayID",
                                base="SDL_DisplayID",
                            ),
                        ),
                    ],
                ),
            ],
        )

        self.assertIn("(Display_Id_Value : in Display_Id)", stub)

    def test_render_package_stub_avoids_member_names_that_match_type_names(self):
        stub = _render_package_stub(
            "SDL.Raw.Video",
            [
                _symbol(
                    c_name="SDL_DisplayID",
                    kind="alias",
                    header="SDL3/SDL_video.h",
                    type_=NormalizedType(raw="Uint32", base="Uint32"),
                ),
                _symbol(
                    c_name="SDL_DisplayModeData",
                    kind="struct",
                    header="SDL3/SDL_video.h",
                    members=[
                        IRMember(
                            c_name="displayID",
                            type=NormalizedType(
                                raw="SDL_DisplayID",
                                base="SDL_DisplayID",
                            ),
                        ),
                    ],
                ),
            ],
        )

        self.assertIn("Display_Id_Value : Display_Id;", stub)

    def test_render_package_stub_resolves_enum_literals_and_c_numeric_syntax(self):
        stub = _render_package_stub(
            "SDL.Raw.Test",
            [
                _symbol(
                    c_name="SDL_TestEnum",
                    kind="enum",
                    header="SDL3/SDL_test.h",
                    entries=[
                        IRValueEntry(c_name="SDL_TEST_ALPHA", value="0x10u"),
                        IRValueEntry(c_name="SDL_TEST_BETA", value="SDL_TEST_ALPHA"),
                        IRValueEntry(
                            c_name="SDL_TEST_GAMMA",
                            value="(SDL_TEST_ALPHA | 0x01u)",
                        ),
                    ],
                ),
            ],
        )

        self.assertIn("Alpha => 16#10#,", stub)
        self.assertIn("Beta => 16,", stub)
        self.assertIn("Gamma => 17);", stub)

    def test_render_package_stub_emits_callback_types_for_function_pointer_members(self):
        stub = _render_package_stub(
            "SDL.Raw.IOStream",
            [
                _symbol(
                    c_name="SDL_IOStatus",
                    kind="enum",
                    header="SDL3/SDL_iostream.h",
                    entries=[
                        IRValueEntry(c_name="SDL_IO_STATUS_READY", value="0"),
                    ],
                ),
                _symbol(
                    c_name="SDL_IOStreamInterface",
                    kind="struct",
                    header="SDL3/SDL_iostream.h",
                    members=[
                        IRMember(
                            c_name="size",
                            type=NormalizedType(
                                raw="Sint64 (*)(void *userdata)",
                                base="Sint64",
                                function_pointer=FunctionSignature(
                                    return_type=NormalizedType(
                                        raw="Sint64",
                                        base="Sint64",
                                    ),
                                    params=[
                                        IRParam(
                                            c_name="userdata",
                                            type=NormalizedType(
                                                raw="void*",
                                                base="void",
                                                pointer_depth=1,
                                            ),
                                        ),
                                    ],
                                ),
                            ),
                        ),
                        IRMember(
                            c_name="read",
                            type=NormalizedType(
                                raw="size_t (*)(void *userdata, void *ptr, size_t size, SDL_IOStatus *status)",
                                base="size_t",
                                function_pointer=FunctionSignature(
                                    return_type=NormalizedType(
                                        raw="size_t",
                                        base="size_t",
                                    ),
                                    params=[
                                        IRParam(
                                            c_name="userdata",
                                            type=NormalizedType(
                                                raw="void*",
                                                base="void",
                                                pointer_depth=1,
                                            ),
                                        ),
                                        IRParam(
                                            c_name="ptr",
                                            type=NormalizedType(
                                                raw="void*",
                                                base="void",
                                                pointer_depth=1,
                                            ),
                                        ),
                                        IRParam(
                                            c_name="size",
                                            type=NormalizedType(
                                                raw="size_t",
                                                base="size_t",
                                            ),
                                        ),
                                        IRParam(
                                            c_name="status",
                                            type=NormalizedType(
                                                raw="SDL_IOStatus*",
                                                base="SDL_IOStatus",
                                                pointer_depth=1,
                                            ),
                                        ),
                                    ],
                                ),
                            ),
                        ),
                    ],
                ),
            ],
        )

        self.assertIn(
            "type Size_Callback is access function\n     (Userdata : in System.Address) return Interfaces.Integer_64",
            stub,
        )
        self.assertIn(
            "type Read_Callback is access function\n     (Userdata : in System.Address;\n      Ptr : in System.Address;\n      Size : in C.size_t;\n      Status : access IO_Status) return C.size_t",
            stub,
        )
        self.assertIn("Size : Size_Callback;", stub)
        self.assertIn("Read : Read_Callback;", stub)

    def test_render_package_stub_comments_unsupported_bitflag_expressions(self):
        stub = _render_package_stub(
            "SDL.Raw.Mouse",
            [
                _symbol(
                    c_name="SDL_MouseButtonFlags",
                    kind="bitflag",
                    header="SDL3/SDL_mouse.h",
                    type_=NormalizedType(raw="Uint32", base="Uint32"),
                    entries=[
                        IRValueEntry(
                            c_name="SDL_BUTTON_LMASK",
                            value="SDL_BUTTON_MASK(SDL_BUTTON_LEFT)",
                        ),
                    ],
                ),
            ],
        )

        self.assertIn("subtype Mouse_Button_Flags is Interfaces.Unsigned_32;", stub)
        self.assertIn(
            "-- Unhandled bitflag value: Button_Lmask",
            stub,
        )

    def test_render_package_stub_comments_underivable_enum_bitflags(self):
        original_policy = dict(ADA_CONFIG["bitflag_policy"])
        policy = dict(original_policy)
        policy["enum_allowlist"] = set(original_policy.get("enum_allowlist", set()))
        policy["enum_allowlist"].add("SDL_MouseButtonFlags")

        with patch.dict(ADA_CONFIG, {"bitflag_policy": policy}, clear=False):
            stub = _render_package_stub(
                "SDL.Raw.Mouse",
                [
                    _symbol(
                        c_name="SDL_MouseButtonFlags",
                        kind="bitflag",
                        header="SDL3/SDL_mouse.h",
                        type_=NormalizedType(raw="Uint32", base="Uint32"),
                        entries=[
                            IRValueEntry(
                                c_name="SDL_BUTTON_LMASK",
                                value="SDL_BUTTON_MASK(SDL_BUTTON_LEFT)",
                            ),
                        ],
                    ),
                ],
            )

        self.assertIn(
            "--  Enum bitflag policy requires derivable values (Button_Lmask):",
            stub,
        )

    def test_render_package_stub_maps_sdl_stdinc_scalar_aliases(self):
        stub = _render_package_stub(
            "SDL.Raw.Haptic",
            [
                _symbol(
                    c_name="SDL_HapticDirectionType",
                    kind="alias",
                    header="SDL3/SDL_haptic.h",
                    type_=NormalizedType(raw="Uint8", base="Uint8"),
                ),
                _symbol(
                    c_name="SDL_HapticDirection",
                    kind="struct",
                    header="SDL3/SDL_haptic.h",
                    members=[
                        IRMember(
                            c_name="type",
                            type=NormalizedType(raw="Uint8", base="Uint8"),
                        ),
                        IRMember(
                            c_name="dir",
                            type=NormalizedType(raw="Sint32", base="Sint32"),
                        ),
                    ],
                ),
                _symbol(
                    c_name="SDL_SetHapticLevel",
                    kind="function",
                    header="SDL3/SDL_haptic.h",
                    type_=NormalizedType(raw="bool", base="bool"),
                    params=[
                        IRParam(
                            c_name="level",
                            type=NormalizedType(raw="Sint16", base="Sint16"),
                        ),
                        IRParam(
                            c_name="channels",
                            type=NormalizedType(raw="Uint8", base="Uint8"),
                        ),
                    ],
                ),
            ],
        )

        self.assertIn("subtype Haptic_Direction_Type is Interfaces.Unsigned_8;", stub)
        self.assertIn("Kind : Interfaces.Unsigned_8;", stub)
        self.assertIn("Dir : Interfaces.Integer_32;", stub)
        self.assertIn("(Level : in Interfaces.Integer_16;", stub)
        self.assertIn("Channels : in Interfaces.Unsigned_8) return CE.bool", stub)

    def test_render_package_stub_emits_string_and_numeric_consts(self):
        stub = _render_package_stub(
            "SDL.Raw.Hints",
            [
                _symbol(
                    c_name="SDL_HINT_APP_NAME",
                    kind="const",
                    header="SDL3/SDL_hints.h",
                    value='"SDL_APP_NAME"',
                ),
                _symbol(
                    c_name="SDL_CACHELINE_SIZE",
                    kind="const",
                    header="SDL3/SDL_cpuinfo.h",
                    value="128",
                ),
                _symbol(
                    c_name="SDL_STANDARD_GRAVITY",
                    kind="const",
                    header="SDL3/SDL_sensor.h",
                    value="9.80665f",
                ),
            ],
        )

        self.assertIn(
            'Hint_App_Name : constant String := "SDL_APP_NAME";',
            stub,
        )
        self.assertIn("Cacheline_Size : constant := 128;", stub)
        self.assertIn("Standard_Gravity : constant C.C_float := 9.80665;", stub)

    def test_render_package_stub_emits_numeric_const_expressions_and_casts(self):
        stub = _render_package_stub(
            "SDL.Raw.Audio",
            [
                _symbol(
                    c_name="SDL_AudioDeviceID",
                    kind="alias",
                    header="SDL3/SDL_audio.h",
                    type_=NormalizedType(raw="Uint32", base="Uint32"),
                ),
                _symbol(
                    c_name="SDL_AUDIO_MASK_FLOAT",
                    kind="const",
                    header="SDL3/SDL_audio.h",
                    value="(1u<<8)",
                ),
                _symbol(
                    c_name="SDL_AUDIO_DEVICE_DEFAULT_PLAYBACK",
                    kind="const",
                    header="SDL3/SDL_audio.h",
                    value="((SDL_AudioDeviceID) 0xFFFFFFFFu)",
                ),
            ],
        )

        self.assertIn(
            "Audio_Mask_Float : constant Interfaces.Unsigned_32 := 2 ** 8;",
            stub,
        )
        self.assertIn(
            "Audio_Device_Default_Playback : constant Audio_Device_Id :="
            " Audio_Device_Id (16#FFFFFFFF#);",
            stub,
        )

    def test_render_package_stub_resolves_const_references(self):
        stub = _render_package_stub(
            "SDL.Raw.Joystick",
            [
                _symbol(
                    c_name="SDL_HAT_RIGHT",
                    kind="const",
                    header="SDL3/SDL_joystick.h",
                    value="0x02u",
                ),
                _symbol(
                    c_name="SDL_HAT_UP",
                    kind="const",
                    header="SDL3/SDL_joystick.h",
                    value="0x01u",
                ),
                _symbol(
                    c_name="SDL_HAT_RIGHTUP",
                    kind="const",
                    header="SDL3/SDL_joystick.h",
                    value="(SDL_HAT_RIGHT|SDL_HAT_UP)",
                ),
            ],
        )

        self.assertIn("Hat_Right : constant Interfaces.Unsigned_32 := 16#02#;", stub)
        self.assertIn("Hat_Up : constant Interfaces.Unsigned_32 := 16#01#;", stub)
        self.assertIn(
            "Hat_Rightup : constant Interfaces.Unsigned_32 := Hat_Right or Hat_Up;",
            stub,
        )

    def test_render_package_stub_comments_duplicate_const_variants(self):
        stub = _render_package_stub(
            "SDL.Raw.Cpuinfo",
            [
                _symbol(
                    c_name="SDL_CACHELINE_SIZE",
                    kind="const",
                    header="SDL3/SDL_cpuinfo.h",
                    line=1,
                    value="64",
                ),
                _symbol(
                    c_name="SDL_CACHELINE_SIZE",
                    kind="const",
                    header="SDL3/SDL_cpuinfo.h",
                    line=2,
                    value="128",
                ),
            ],
        )

        self.assertNotIn("Cacheline_Size : constant", stub)
        self.assertIn("--  Multiple const variants: const Cacheline_Size", stub)

    def test_render_package_stub_reuses_shared_opaque_support_pointer(self):
        stub = _render_package_stub(
            "SDL.Raw.Process",
            [
                _symbol(
                    c_name="SDL_Process",
                    kind="opaque",
                    header="SDL3/SDL_process.h",
                ),
                _symbol(
                    c_name="SDL_GetProcessInput",
                    kind="function",
                    header="SDL3/SDL_process.h",
                    type_=NormalizedType(
                        raw="SDL_IOStream*",
                        base="SDL_IOStream",
                        pointer_depth=1,
                    ),
                    params=[
                        IRParam(
                            c_name="self",
                            type=NormalizedType(
                                raw="SDL_Process*",
                                base="SDL_Process",
                                pointer_depth=1,
                            ),
                        )
                    ],
                ),
                _symbol(
                    c_name="SDL_SetProcessInput",
                    kind="function",
                    header="SDL3/SDL_process.h",
                    type_=NormalizedType(raw="void", base="void"),
                    params=[
                        IRParam(
                            c_name="self",
                            type=NormalizedType(
                                raw="SDL_Process*",
                                base="SDL_Process",
                                pointer_depth=1,
                            ),
                        ),
                        IRParam(
                            c_name="stream",
                            type=NormalizedType(
                                raw="SDL_IOStream*",
                                base="SDL_IOStream",
                                pointer_depth=1,
                            ),
                        ),
                    ],
                ),
            ],
        )

        self.assertIn("with SDL.C_Pointers;", stub)
        self.assertIn(
            "(Self : in Process_Access) return SDL.C_Pointers.IO_Stream_Pointer",
            stub,
        )
        self.assertIn(
            "Stream : in SDL.C_Pointers.IO_Stream_Pointer",
            stub,
        )

    def test_render_package_stub_uses_support_type_overrides_without_support_withs(self):
        stub = _render_package_stub(
            "SDL.Raw.Loadso",
            [
                _symbol(
                    c_name="SDL_LoadFunction",
                    kind="function",
                    header="SDL3/SDL_loadso.h",
                    type_=NormalizedType(
                        raw="SDL_FunctionPointer",
                        base="SDL_FunctionPointer",
                    ),
                    params=[
                        IRParam(
                            c_name="handle",
                            type=NormalizedType(
                                raw="SDL_SharedObject*",
                                base="SDL_SharedObject",
                                pointer_depth=1,
                            ),
                        ),
                        IRParam(
                            c_name="name",
                            type=NormalizedType(
                                raw="const char*",
                                base="char",
                                const=True,
                                pointer_depth=1,
                            ),
                        ),
                    ],
                ),
                _symbol(
                    c_name="SDL_FunctionPointer",
                    kind="alias",
                    header="SDL3/SDL_stdinc.h",
                    type_=NormalizedType(raw="void*", base="void", pointer_depth=1),
                ),
                _symbol(
                    c_name="SDL_SharedObject",
                    kind="opaque",
                    header="SDL3/SDL_loadso.h",
                ),
            ],
        )

        self.assertNotIn("with SDL.Raw.Stdinc;", stub)
        self.assertIn(
            "(Handle : in Shared_Object_Access;",
            stub,
        )
        self.assertIn(
            "Name : in C.char_array) return System.Address",
            stub,
        )

    def test_render_package_stub_maps_va_list_to_system_address(self):
        stub = _render_package_stub(
            "SDL.Raw.Error",
            [
                _symbol(
                    c_name="SDL_SetErrorV",
                    kind="function",
                    header="SDL3/SDL_error.h",
                    type_=NormalizedType(raw="bool", base="bool"),
                    params=[
                        IRParam(
                            c_name="fmt",
                            type=NormalizedType(
                                raw="const char*",
                                base="char",
                                const=True,
                                pointer_depth=1,
                            ),
                        ),
                        IRParam(
                            c_name="ap",
                            type=NormalizedType(raw="va_list", base="va_list"),
                        ),
                    ],
                ),
            ],
        )

        self.assertIn("with System;", stub)
        self.assertIn(
            "Fmt : in C.char_array;\n      Ap : in System.Address) return CE.bool",
            stub,
        )
        self.assertNotIn("Va_List", stub)

    def test_render_package_stub_qualifies_system_support_types_inside_raw_system(self):
        stub = _render_package_stub(
            "SDL.Raw.System",
            [
                _symbol(
                    c_name="SDL_GetAndroidJNIEnv",
                    kind="function",
                    header="SDL3/SDL_system.h",
                    type_=NormalizedType(raw="void*", base="void", pointer_depth=1),
                ),
            ],
        )

        self.assertIn(
            "function Get_Android_Jni_Env return Standard.System.Address",
            stub,
        )
        self.assertNotIn("return System.Address", stub)

    def test_render_package_stub_supports_aliased_member_type_overrides(self):
        stub = _render_package_stub(
            "SDL.Raw.Mutex",
            [
                _symbol(
                    c_name="SDL_InitState",
                    kind="struct",
                    header="SDL3/SDL_mutex.h",
                    members=[
                        IRMember(
                            c_name="status",
                            type=NormalizedType(
                                raw="SDL_AtomicInt",
                                base="SDL_AtomicInt",
                            ),
                        ),
                    ],
                ),
            ],
        )

        self.assertIn("with SDL.Raw.Atomic;", stub)
        self.assertIn("Status : aliased SDL.Raw.Atomic.Atomic_Int;", stub)

    def test_render_package_stub_preserves_misc_open_url_chars_ptr_surface(self):
        stub = _render_package_stub(
            "SDL.Raw.Misc",
            [
                _symbol(
                    c_name="SDL_OpenURL",
                    kind="function",
                    header="SDL3/SDL_misc.h",
                    type_=NormalizedType(raw="bool", base="bool"),
                    params=[
                        IRParam(
                            c_name="url",
                            type=NormalizedType(
                                raw="const char*",
                                base="char",
                                const=True,
                                pointer_depth=1,
                            ),
                        ),
                    ],
                ),
            ],
        )

        self.assertIn("with Interfaces.C.Strings;", stub)
        self.assertIn("package CS renames Interfaces.C.Strings;", stub)
        self.assertIn(
            "function Open_URL\n     (URL : in CS.chars_ptr) return CE.bool",
            stub,
        )

    def test_render_package_stub_uses_gnatyc_safe_unhandled_comment_spacing(self):
        stub = _render_package_stub(
            "SDL.Raw.Pixels",
            [
                _symbol(
                    c_name="SDL_DEFINE_PIXELFORMAT",
                    kind="fn_macro",
                    header="SDL3/SDL_pixels.h",
                ),
            ],
        )

        self.assertIn(
            "--  Unhandled: fn_macro Define_Pixelformat => SDL_DEFINE_PIXELFORMAT",
            stub,
        )

    def test_render_package_stub_overrides_atomic_u32_names_and_getter_access_modes(self):
        stub = _render_package_stub(
            "SDL.Raw.Atomic",
            [
                _symbol(
                    c_name="SDL_AtomicInt",
                    kind="struct",
                    header="SDL3/SDL_atomic.h",
                    members=[
                        IRMember(
                            c_name="value",
                            type=NormalizedType(raw="int", base="int"),
                        ),
                    ],
                ),
                _symbol(
                    c_name="SDL_GetAtomicInt",
                    kind="function",
                    header="SDL3/SDL_atomic.h",
                    type_=NormalizedType(raw="int", base="int"),
                    params=[
                        IRParam(
                            c_name="a",
                            type=NormalizedType(
                                raw="SDL_AtomicInt*",
                                base="SDL_AtomicInt",
                                pointer_depth=1,
                            ),
                        ),
                    ],
                ),
                _symbol(
                    c_name="SDL_AtomicU32",
                    kind="struct",
                    header="SDL3/SDL_atomic.h",
                    members=[
                        IRMember(
                            c_name="value",
                            type=NormalizedType(raw="Uint32", base="Uint32"),
                        ),
                    ],
                ),
                _symbol(
                    c_name="SDL_GetAtomicU32",
                    kind="function",
                    header="SDL3/SDL_atomic.h",
                    type_=NormalizedType(raw="Uint32", base="Uint32"),
                    params=[
                        IRParam(
                            c_name="a",
                            type=NormalizedType(
                                raw="SDL_AtomicU32*",
                                base="SDL_AtomicU32",
                                pointer_depth=1,
                            ),
                        ),
                    ],
                ),
                _symbol(
                    c_name="SDL_GetAtomicPointer",
                    kind="function",
                    header="SDL3/SDL_atomic.h",
                    type_=NormalizedType(raw="void*", base="void", pointer_depth=1),
                    params=[
                        IRParam(
                            c_name="a",
                            type=NormalizedType(
                                raw="void**",
                                base="void",
                                pointer_depth=2,
                            ),
                        ),
                    ],
                ),
            ],
        )

        self.assertIn("type Atomic_U32 is record", stub)
        self.assertIn(
            "function Get_Atomic_Int\n     (A : access constant Atomic_Int) return C.int",
            stub,
        )
        self.assertIn(
            "function Get_Atomic_U32\n     (A : access constant Atomic_U32) return Interfaces.Unsigned_32",
            stub,
        )
        self.assertIn(
            "function Get_Atomic_Pointer\n     (A : access constant System.Address) return System.Address",
            stub,
        )

    def test_render_package_stub_emits_unsigned_touch_sentinel_constants(self):
        stub = _render_package_stub(
            "SDL.Raw.Touch",
            [
                _symbol(
                    c_name="SDL_TouchID",
                    kind="alias",
                    header="SDL3/SDL_touch.h",
                    type_=NormalizedType(raw="Uint64", base="Uint64"),
                ),
                _symbol(
                    c_name="SDL_FingerID",
                    kind="alias",
                    header="SDL3/SDL_touch.h",
                    type_=NormalizedType(raw="Uint64", base="Uint64"),
                ),
                _symbol(
                    c_name="SDL_TOUCH_MOUSEID",
                    kind="const",
                    header="SDL3/SDL_touch.h",
                    value="((SDL_MouseID)-1)",
                ),
                _symbol(
                    c_name="SDL_MOUSE_TOUCHID",
                    kind="const",
                    header="SDL3/SDL_touch.h",
                    value="((SDL_TouchID)-1)",
                ),
            ],
        )

        self.assertIn("with SDL.Raw.Mouse;", stub)
        self.assertIn(
            "Touch_Mouseid : constant SDL.Raw.Mouse.Mouse_Id := SDL.Raw.Mouse.Mouse_Id'Last;",
            stub,
        )
        self.assertIn(
            "Mouse_Touchid : constant Touch_Id := Touch_Id'Last;",
            stub,
        )

    def test_render_package_stub_sanitizes_reserved_member_and_param_identifiers(self):
        stub = _render_package_stub(
            "SDL.Raw.Haptic",
            [
                _symbol(
                    c_name="SDL_HapticConstant",
                    kind="struct",
                    header="SDL3/SDL_haptic.h",
                    members=[
                        IRMember(
                            c_name="type",
                            type=NormalizedType(
                                raw="Uint16",
                                base="Uint16",
                            ),
                        ),
                        IRMember(
                            c_name="delay",
                            type=NormalizedType(
                                raw="Uint16",
                                base="Uint16",
                            ),
                        ),
                        IRMember(
                            c_name="end",
                            type=NormalizedType(
                                raw="Sint64",
                                base="Sint64",
                            ),
                        ),
                    ],
                ),
                _symbol(
                    c_name="SDL_GetGamepadStringForType",
                    kind="function",
                    header="SDL3/SDL_gamepad.h",
                    type_=NormalizedType(raw="const char*", base="char", const=True, pointer_depth=1),
                    params=[
                        IRParam(
                            c_name="type",
                            type=NormalizedType(raw="int", base="int"),
                        ),
                        IRParam(
                            c_name="entry",
                            type=NormalizedType(raw="int", base="int"),
                        ),
                    ],
                ),
            ],
        )

        self.assertIn("Kind : Interfaces.Unsigned_16;", stub)
        self.assertIn("Delay_Value : Interfaces.Unsigned_16;", stub)
        self.assertIn("End_Value : Interfaces.Integer_64;", stub)
        self.assertIn("(Kind : in C.int;", stub)
        self.assertIn("Item : in C.int) return CS.chars_ptr", stub)

    def test_render_package_stub_emits_unchecked_unions(self):
        stub = _render_package_stub(
            "SDL.Raw.Haptic",
            [
                _symbol(
                    c_name="SDL_HapticEffectType",
                    kind="alias",
                    header="SDL3/SDL_haptic.h",
                    type_=NormalizedType(raw="Uint16", base="Uint16"),
                ),
                _symbol(
                    c_name="SDL_HapticConstant",
                    kind="struct",
                    header="SDL3/SDL_haptic.h",
                    members=[
                        IRMember(
                            c_name="type",
                            type=NormalizedType(raw="Uint16", base="Uint16"),
                        )
                    ],
                ),
                _symbol(
                    c_name="SDL_HapticPeriodic",
                    kind="struct",
                    header="SDL3/SDL_haptic.h",
                    members=[
                        IRMember(
                            c_name="type",
                            type=NormalizedType(raw="Uint16", base="Uint16"),
                        )
                    ],
                ),
                _symbol(
                    c_name="SDL_HapticEffect",
                    kind="union",
                    header="SDL3/SDL_haptic.h",
                    members=[
                        IRMember(
                            c_name="type",
                            type=NormalizedType(
                                raw="SDL_HapticEffectType",
                                base="SDL_HapticEffectType",
                            ),
                        ),
                        IRMember(
                            c_name="constant",
                            type=NormalizedType(
                                raw="SDL_HapticConstant",
                                base="SDL_HapticConstant",
                            ),
                        ),
                        IRMember(
                            c_name="periodic",
                            type=NormalizedType(
                                raw="SDL_HapticPeriodic",
                                base="SDL_HapticPeriodic",
                            ),
                        ),
                    ],
                ),
            ],
        )

        self.assertIn("type Haptic_Effect_Variants is", stub)
        self.assertIn("Kind_Field,", stub)
        self.assertIn("Constant_Value_Field,", stub)
        self.assertIn("Periodic_Field);", stub)
        self.assertIn(
            "type Haptic_Effect (Variant : Haptic_Effect_Variants := Kind_Field) is record",
            stub,
        )
        self.assertIn("when Kind_Field =>", stub)
        self.assertIn("Kind : Haptic_Effect_Type;", stub)
        self.assertIn("when Constant_Value_Field =>", stub)
        self.assertIn("Constant_Value : Haptic_Constant;", stub)
        self.assertIn("Unchecked_Union,", stub)
        self.assertIn("Convention => C;", stub)


if __name__ == "__main__":
    unittest.main()
