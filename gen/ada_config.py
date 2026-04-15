import os
import re


ADA_CONFIG = {
    "header_packages": {
        "SDL_assert.h": "SDL.Raw.Assert",
        "SDL_asyncio.h": "SDL.Raw.AsyncIO",
        "SDL_atomic.h": "SDL.Raw.Atomic",
        "SDL_clipboard.h": "SDL.Raw.Clipboard",
        "SDL_filesystem.h": "SDL.Raw.Filesystem",
        "SDL_gpu.h": "SDL.Raw.GPU",
        "SDL_init.h": "SDL.Raw.Init",
        "SDL_iostream.h": "SDL.Raw.IOStream",
        "SDL_locale.h": "SDL.Raw.Locale",
        "SDL_main.h": "SDL.Raw.Main",
        "SDL_misc.h": "SDL.Raw.Misc",
        "SDL_mutex.h": "SDL.Raw.Mutex",
        "SDL_process.h": "SDL.Raw.Process",
        "SDL_properties.h": "SDL.Raw.Properties",
        "SDL_storage.h": "SDL.Raw.Storage",
        "SDL_system.h": "SDL.Raw.System",
        "SDL_thread.h": "SDL.Raw.Thread",
        "SDL_time.h": "SDL.Raw.Time",
        "SDL_utf8.h": "SDL.Raw.UTF_8",
    },
    "support_headers": {
        "SDL_begin_code.h",
        "SDL_bits.h",
        "SDL_close_code.h",
        "SDL_endian.h",
        "SDL_intrin.h",
        "SDL_oldnames.h",
        "SDL_platform_defines.h",
        "SDL_stdinc.h",
    },
    "deferred_headers": {
        "SDL_events.h",
        "SDL_gpu.h",
        "SDL_render.h",
        "SDL_surface.h",
        "SDL_video.h",
    },
    "opaque_pointer_reuse": {
        "SDL_IOStream": "SDL.C_Pointers.IO_Stream_Pointer",
    },
    "symbol_overrides": {
        "SDL_RunApp": {"arg_overrides": {"ArgV": "System.Address"}},
    },
    "symbol_ada_names": {
        "SDL_main_func": "Main_Function",
        "SDL_PropertiesID": "ID",
        "SDL_PropertyType": "Property_Types",
        "SDL_CleanupPropertyCallback": "Cleanup_Callback",
        "SDL_EnumeratePropertiesCallback": "Enumerate_Callback",
        "SDL_AsyncIOTaskType": "AsyncIO_Task_Types",
        "SDL_AsyncIOResult": "AsyncIO_Results",
        "SDL_ProcessIO": "Process_IO",
        "SDL_DateFormat": "Date_Formats",
        "SDL_TimeFormat": "Time_Formats",
        "SDL_DateTime": "Date_Time",
        "SDL_AsyncIOOutcome": "AsyncIO_Outcome",
    },
    "bitflag_policy": {
        "default": "integer_subtype_and_constants",
        "enum_allowlist": set(),
    },
}


_HEADER_STEM_OVERRIDES = {
    "asyncio": "AsyncIO",
    "gpu": "GPU",
    "iostream": "IOStream",
    "utf8": "UTF_8",
}

_TOKEN_OVERRIDES = {
    "gdk": "GDK",
    "gpu": "GPU",
    "io": "IO",
    "utf": "UTF",
}

_IDENTIFIER_SPLIT_REGEX = re.compile(
    r"[A-Z]+(?=[A-Z][a-z]|\d|_|$)|[A-Z]?[a-z]+|\d+"
)


def header_basename(header: str | None) -> str | None:
    if header is None:
        return None

    return os.path.basename(header)


def is_support_header(header: str | None) -> bool:
    base = header_basename(header)
    return base in ADA_CONFIG["support_headers"]


def is_deferred_header(header: str | None) -> bool:
    base = header_basename(header)
    return base in ADA_CONFIG["deferred_headers"]


def header_to_package_name(header: str | None) -> str | None:
    base = header_basename(header)
    if base is None:
        return None

    header_packages = ADA_CONFIG["header_packages"]
    if base in header_packages:
        return header_packages[base]

    if not base.endswith(".h"):
        return None

    stem = base[:-2]
    if stem == "SDL":
        return "SDL.Raw"

    if stem.startswith("SDL_"):
        stem = stem[4:]

    if stem in _HEADER_STEM_OVERRIDES:
        suffix = _HEADER_STEM_OVERRIDES[stem]
    else:
        suffix = "".join(
            _TOKEN_OVERRIDES.get(token, token.capitalize())
            for token in stem.split("_")
            if token
        )

    return f"SDL.Raw.{suffix}"


def c_symbol_to_ada_identifier(name: str) -> str:
    symbol_names = ADA_CONFIG["symbol_ada_names"]
    if name in symbol_names:
        return symbol_names[name]

    if name.startswith("SDL_"):
        name = name[4:]

    parts = []
    for chunk in filter(None, name.split("_")):
        parts.extend(_IDENTIFIER_SPLIT_REGEX.findall(chunk))

    if not parts:
        return name

    normalized = []
    for part in parts:
        lowered = part.lower()
        normalized.append(_TOKEN_OVERRIDES.get(lowered, part.capitalize()))

    return "_".join(normalized)


def package_to_output_file(package_name: str) -> str:
    return f"{package_name.lower().replace('.', '-')}.ads"
