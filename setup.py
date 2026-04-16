import os
import sys
from pathlib import Path


_REPO_ROOT = Path(__file__).resolve().parent
_WORKSPACE_ROOT = _REPO_ROOT.parent


def _detect_sdl_root() -> Path:
    env_root = os.environ.get("SDL_PARSER_SDL_ROOT")
    candidates = [
        Path(env_root) if env_root else None,
        _WORKSPACE_ROOT / "sdl3ada" / ".deps" / "SDL" / "include",
        _WORKSPACE_ROOT / "SDL-3.4.4" / "include",
        _WORKSPACE_ROOT / "SDL" / "include",
        _REPO_ROOT / "include",
    ]

    for candidate in candidates:
        if candidate is None:
            continue

        if (candidate / "SDL3" / "SDL.h").exists():
            return candidate

    return _REPO_ROOT / "include"


# NOTE: this is relative to `sdl_parser.py` if a relative path.
SDL_ROOT = str(_detect_sdl_root())


# NOTE: these are relative paths from SDL_ROOT,
# which defaults to "include" in the root of the project.
# All these paths should be reasonable defaults.
PATH_BY_UNIT = {
    "SDL": "SDL3/SDL.h",
    "SDL_main": "SDL3/SDL_main.h",
}

# Validation, don't touch

if not Path(SDL_ROOT).exists():
    print("Error: SDL_ROOT is not a valid path. Please edit setup.py.")

if not PATH_BY_UNIT:
    print("Error: no units chosen to parse. Please edit PATH_BY_UNIT in setup.py.")
    sys.exit(1)

_SDL_MODULES = {"SDL", "SDL_main", "SDL_vulkan", "SDL_image", "SDL_mixer", "SDL_ttf"}
for k, v in PATH_BY_UNIT.items():
    if k not in _SDL_MODULES:
        print(
            f"Unsupported module {k} in setup.py/PATH_BY_UNIT. Expected one of {_SDL_MODULES}."
        )
        sys.exit(1)
    if not (Path(SDL_ROOT) / v).exists():
        print(f"Invalid path {v} for module {k} in setup.py/PATH_BY_UNIT.")
        sys.exit(1)
