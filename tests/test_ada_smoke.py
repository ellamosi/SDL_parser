import json
import re
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = ROOT / "out" / "ada" / "ada-manifest.json"
ACTUAL_DIR = ROOT / "out" / "ada" / "src"

PACKAGE_RE = re.compile(r"^package (SDL\.Raw\.[A-Za-z0-9_]+) is$", re.MULTILINE)
ALL_WITH_RE = re.compile(r"^with ([A-Za-z0-9_.]+);$", re.MULTILINE)
WITH_RE = re.compile(r"^with (SDL\.Raw\.[A-Za-z0-9_]+);$", re.MULTILINE)
UNRESOLVED_STDINC_ALIAS_RE = re.compile(
    r"\b(?:Uint_8|Uint_16|Uint_32|Uint_64|Sint_8|Sint_16|Sint_32|Sint_64)\b"
)
ADA_RESERVED_WORDS = {
    "abort",
    "abs",
    "abstract",
    "accept",
    "access",
    "aliased",
    "all",
    "and",
    "array",
    "at",
    "begin",
    "body",
    "case",
    "constant",
    "declare",
    "delay",
    "delta",
    "digits",
    "do",
    "else",
    "elsif",
    "end",
    "entry",
    "exception",
    "exit",
    "for",
    "function",
    "generic",
    "goto",
    "if",
    "in",
    "interface",
    "is",
    "limited",
    "loop",
    "mod",
    "new",
    "not",
    "null",
    "of",
    "or",
    "others",
    "out",
    "overriding",
    "package",
    "pragma",
    "private",
    "procedure",
    "protected",
    "raise",
    "range",
    "record",
    "rem",
    "renames",
    "requeue",
    "return",
    "reverse",
    "select",
    "separate",
    "some",
    "subtype",
    "synchronized",
    "tagged",
    "task",
    "terminate",
    "then",
    "type",
    "until",
    "use",
    "when",
    "while",
    "with",
    "xor",
}


def _load_generated_packages() -> dict[str, Path]:
    packages = {}
    for path in sorted(ACTUAL_DIR.glob("*.ads")):
        text = path.read_text()
        match = PACKAGE_RE.search(text)
        if match is None:
            continue

        packages[match.group(1)] = path
    return packages


def _package_withs(path: Path) -> list[str]:
    return ALL_WITH_RE.findall(path.read_text())


def _package_dependencies(path: Path) -> list[str]:
    return WITH_RE.findall(path.read_text())


def _top_level_declarations(path: Path) -> list[tuple[str, str]]:
    text = path.read_text()
    declarations = []
    for line in text.splitlines():
        if line.startswith("   type "):
            name = line.removeprefix("   type ").split()[0]
            if " is " in line:
                declarations.append((name, "type_full"))
            else:
                declarations.append((name.rstrip(";"), "type_incomplete"))
        elif line.startswith("   subtype "):
            name = line.removeprefix("   subtype ").split()[0]
            declarations.append((name, "subtype"))
        elif line.startswith("   function "):
            name = line.removeprefix("   function ").split()[0]
            declarations.append((name, "function"))
        elif line.startswith("   procedure "):
            name = line.removeprefix("   procedure ").split()[0]
            declarations.append((name, "procedure"))
        elif line.startswith("   package "):
            name = line.removeprefix("   package ").split()[0]
            declarations.append((name, "package"))
        else:
            match = re.match(r"^   ([A-Za-z][A-Za-z0-9_]*) : constant\b", line)
            if match is not None:
                declarations.append((match.group(1), "constant"))

    return declarations


def _find_cycle(graph: dict[str, set[str]]) -> list[str] | None:
    seen = set()
    active = []
    active_set = set()

    def walk(node: str) -> list[str] | None:
        seen.add(node)
        active.append(node)
        active_set.add(node)

        for dependency in sorted(graph[node]):
            if dependency not in seen:
                cycle = walk(dependency)
                if cycle is not None:
                    return cycle
            elif dependency in active_set:
                start = active.index(dependency)
                return active[start:] + [dependency]

        active.pop()
        active_set.remove(node)
        return None

    for node in sorted(graph):
        if node in seen:
            continue

        cycle = walk(node)
        if cycle is not None:
            return cycle

    return None


def _reserved_identifier_hits(path: Path) -> list[str]:
    hits = []
    for lineno, line in enumerate(path.read_text().splitlines(), start=1):
        for pattern in (
            r"^\s*([A-Za-z][A-Za-z0-9_]*)\s*:",
            r"\(([A-Za-z][A-Za-z0-9_]*)\s*:",
            r";\s*([A-Za-z][A-Za-z0-9_]*)\s*:",
            r"^\s*function\s+([A-Za-z][A-Za-z0-9_]*)\b",
            r"^\s*procedure\s+([A-Za-z][A-Za-z0-9_]*)\b",
            r"^\s*type\s+([A-Za-z][A-Za-z0-9_]*)\b",
            r"^\s*subtype\s+([A-Za-z][A-Za-z0-9_]*)\b",
        ):
            match = re.search(pattern, line)
            if match is None:
                continue

            identifier = match.group(1)
            if identifier.lower() in ADA_RESERVED_WORDS:
                hits.append(f"{identifier} at line {lineno}")

    return hits


class AdaSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        subprocess.run(
            [sys.executable, "sdl_parser.py", "gen.ada"],
            cwd=ROOT,
            check=True,
        )

    def test_manifest_packages_have_generated_specs(self):
        manifest = json.loads(MANIFEST_PATH.read_text())
        expected_packages = set(manifest["packages"])
        actual_packages = set(_load_generated_packages())
        self.assertEqual(expected_packages, actual_packages)

    def test_generated_dependency_graph_is_resolved_and_acyclic(self):
        packages = _load_generated_packages()
        graph = {}

        for package_name, path in packages.items():
            dependencies = set(_package_dependencies(path))
            missing = sorted(dependency for dependency in dependencies if dependency not in packages)
            self.assertEqual(
                [],
                missing,
                msg=f"{package_name} references missing generated packages: {missing}",
            )
            graph[package_name] = dependencies

        cycle = _find_cycle(graph)
        self.assertIsNone(cycle, msg=f"Generated Ada package dependency cycle: {' -> '.join(cycle or [])}")

    def test_manifest_dependency_metadata_matches_generated_withs(self):
        manifest = json.loads(MANIFEST_PATH.read_text())
        package_withs = manifest["package_withs"]
        package_dependencies = manifest["package_dependencies"]

        for package_name, path in sorted(_load_generated_packages().items()):
            with self.subTest(package=package_name):
                actual_withs = sorted(_package_withs(path))
                self.assertEqual(package_withs[package_name], actual_withs)
                self.assertEqual(
                    package_dependencies[package_name],
                    sorted(with_name for with_name in actual_withs if with_name.startswith("SDL.Raw.")),
                )

    def test_manifest_tracks_classified_stdinc_support_symbols(self):
        manifest = json.loads(MANIFEST_PATH.read_text())
        stdinc_symbols = {
            symbol["c_name"] for symbol in manifest["support_headers"].get("SDL_stdinc.h", [])
        }
        classifications = manifest["support_symbol_classifications"]

        self.assertIn("SDL_stdinc.h", manifest["support_headers"])
        for symbol_name in (
            "SDL_malloc",
            "SDL_calloc",
            "SDL_realloc",
            "SDL_free",
            "SDL_malloc_func",
            "SDL_free_func",
            "SDL_GetMemoryFunctions",
            "SDL_SetMemoryFunctions",
        ):
            with self.subTest(symbol=symbol_name):
                self.assertIn(symbol_name, stdinc_symbols)
                self.assertIn(symbol_name, classifications)
                self.assertEqual("SDL_stdinc.h", classifications[symbol_name]["header"])

        self.assertEqual(
            "memory_allocator",
            classifications["SDL_free"]["classification"],
        )
        self.assertEqual(
            "memory_callback",
            classifications["SDL_free_func"]["classification"],
        )
        self.assertEqual(
            "memory_management_api",
            classifications["SDL_GetMemoryFunctions"]["classification"],
        )

    def test_manifest_tracks_deferred_header_classifications(self):
        manifest = json.loads(MANIFEST_PATH.read_text())
        deferred_headers = manifest["deferred_headers"]
        classifications = manifest["deferred_header_classifications"]

        self.assertEqual(sorted(deferred_headers), sorted(classifications))

        expected = {}
        self.assertEqual(expected, {header: data["classification"] for header, data in classifications.items()})

        for header, data in classifications.items():
            with self.subTest(header=header):
                self.assertGreater(data["symbol_count"], 0)
                self.assertEqual(data["symbol_count"], len(deferred_headers[header]))

    def test_generated_specs_do_not_reference_synthetic_stdinc_raw_package(self):
        for package_name, path in sorted(_load_generated_packages().items()):
            with self.subTest(package=package_name):
                self.assertNotIn(
                    "SDL.Raw.Stdinc",
                    path.read_text(),
                    msg=f"{package_name} still references synthetic SDL.Raw.Stdinc support package",
                )

    def test_generated_specs_do_not_leave_c_enum_representation_syntax(self):
        pattern = re.compile(r"=>\s*(?:0x|\(?SDL_[A-Z0-9_]+)")

        for package_name, path in sorted(_load_generated_packages().items()):
            with self.subTest(package=package_name):
                bad_lines = []
                for lineno, line in enumerate(path.read_text().splitlines(), start=1):
                    stripped = line.strip()
                    if stripped.startswith("--"):
                        continue
                    if "External_Name =>" in line:
                        continue
                    if pattern.search(line):
                        bad_lines.append(f"{lineno}: {stripped}")

                self.assertEqual(
                    [],
                    bad_lines,
                    msg=f"{package_name} still contains C-style enum representation syntax: {bad_lines}",
                )

    def test_surface_header_now_generates_as_a_real_raw_package(self):
        manifest = json.loads(MANIFEST_PATH.read_text())
        self.assertIn("SDL.Raw.Surface", manifest["packages"])
        self.assertNotIn("SDL_surface.h", manifest["deferred_headers"])

        surface_symbols = {
            symbol["c_name"] for symbol in manifest["packages"]["SDL.Raw.Surface"]
        }
        self.assertTrue(
            {"SDL_Surface", "SDL_CreateSurface", "SDL_DestroySurface"} <= surface_symbols
        )

        surface_path = ACTUAL_DIR / "sdl-raw-surface.ads"
        self.assertTrue(surface_path.exists(), msg="Expected generated SDL.Raw.Surface spec")

    def test_events_header_now_generates_as_a_real_raw_package(self):
        manifest = json.loads(MANIFEST_PATH.read_text())
        self.assertIn("SDL.Raw.Events", manifest["packages"])
        self.assertNotIn("SDL_events.h", manifest["deferred_headers"])

        event_symbols = {
            symbol["c_name"] for symbol in manifest["packages"]["SDL.Raw.Events"]
        }
        self.assertTrue(
            {"SDL_EventType", "SDL_Event", "SDL_PollEvent", "SDL_WaitEvent"} <= event_symbols
        )

        events_path = ACTUAL_DIR / "sdl-raw-events.ads"
        self.assertTrue(events_path.exists(), msg="Expected generated SDL.Raw.Events spec")

    def test_video_header_now_generates_as_a_real_raw_package(self):
        manifest = json.loads(MANIFEST_PATH.read_text())
        self.assertIn("SDL.Raw.Video", manifest["packages"])
        self.assertNotIn("SDL_video.h", manifest["deferred_headers"])

        video_symbols = {
            symbol["c_name"] for symbol in manifest["packages"]["SDL.Raw.Video"]
        }
        self.assertTrue(
            {"SDL_DisplayID", "SDL_WindowID", "SDL_Window", "SDL_CreateWindow"} <= video_symbols
        )

        video_path = ACTUAL_DIR / "sdl-raw-video.ads"
        self.assertTrue(video_path.exists(), msg="Expected generated SDL.Raw.Video spec")

    def test_render_header_now_generates_as_a_real_raw_package(self):
        manifest = json.loads(MANIFEST_PATH.read_text())
        self.assertIn("SDL.Raw.Render", manifest["packages"])
        self.assertNotIn("SDL_render.h", manifest["deferred_headers"])

        render_symbols = {
            symbol["c_name"] for symbol in manifest["packages"]["SDL.Raw.Render"]
        }
        self.assertTrue(
            {"SDL_Renderer", "SDL_Texture", "SDL_CreateRenderer", "SDL_RenderPresent"} <= render_symbols
        )

        render_path = ACTUAL_DIR / "sdl-raw-render.ads"
        self.assertTrue(render_path.exists(), msg="Expected generated SDL.Raw.Render spec")

    def test_gpu_header_now_generates_as_a_real_raw_package(self):
        manifest = json.loads(MANIFEST_PATH.read_text())
        self.assertIn("SDL.Raw.GPU", manifest["packages"])
        self.assertNotIn("SDL_gpu.h", manifest["deferred_headers"])

        gpu_symbols = {
            symbol["c_name"] for symbol in manifest["packages"]["SDL.Raw.GPU"]
        }
        self.assertTrue(
            {"SDL_GPUDevice", "SDL_GPUBuffer", "SDL_CreateGPUDevice", "SDL_SubmitGPUCommandBuffer"} <= gpu_symbols
        )

        gpu_path = ACTUAL_DIR / "sdl-raw-gpu.ads"
        self.assertTrue(gpu_path.exists(), msg="Expected generated SDL.Raw.GPU spec")

    def test_generated_specs_have_no_duplicate_top_level_declarations(self):
        for package_name, path in sorted(_load_generated_packages().items()):
            with self.subTest(package=package_name):
                declarations = _top_level_declarations(path)
                grouped = {}
                for name, kind in declarations:
                    grouped.setdefault(name, []).append(kind)

                duplicates = []
                for name, kinds in grouped.items():
                    normalized_kinds = sorted(kinds)
                    if normalized_kinds == ["type_full", "type_incomplete"]:
                        continue
                    if len(normalized_kinds) > 1:
                        duplicates.append(f"{name} ({', '.join(normalized_kinds)})")

                self.assertEqual(
                    [],
                    sorted(duplicates),
                    msg=f"{package_name} contains duplicate top-level declarations: {duplicates}",
                )

    def test_generated_specs_do_not_use_ada_reserved_words_as_identifiers(self):
        for package_name, path in sorted(_load_generated_packages().items()):
            with self.subTest(package=package_name):
                self.assertEqual(
                    [],
                    _reserved_identifier_hits(path),
                    msg=f"{package_name} contains Ada reserved-word identifiers",
                )

    def test_generated_specs_have_no_unhandled_union_comments(self):
        for package_name, path in sorted(_load_generated_packages().items()):
            with self.subTest(package=package_name):
                self.assertNotIn(
                    "-- Unhandled: union ",
                    path.read_text(),
                    msg=f"{package_name} still contains an unrendered union",
                )

    def test_generated_specs_do_not_leave_stdinc_scalar_aliases_unmapped(self):
        for package_name, path in sorted(_load_generated_packages().items()):
            with self.subTest(package=package_name):
                self.assertIsNone(
                    UNRESOLVED_STDINC_ALIAS_RE.search(path.read_text()),
                    msg=f"{package_name} still contains unresolved SDL_stdinc scalar aliases",
                )


if __name__ == "__main__":
    unittest.main()
