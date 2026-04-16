# Ada Generator Tracker

This file tracks the work needed to extend `SDL_parser` so it can generate the
thin Ada binding layer used by `sdl3ada` under `SDL.Raw.*`.

## Goal

Generate auditable Ada specs that stay close to the SDL headers:

- one generated Ada package per SDL header family where that makes sense
- thin imports only for the raw layer
- no thick-wrapper ownership, lifetime, or exception policy in generated code
- enough structure and provenance in the parser output to support reproducible
  regeneration and future coverage auditing

## Non-Goals

- generating the thick `SDL.*` wrapper layer
- reproducing every hand-written convenience helper in `sdl3ada`
- full support for every macro helper in `SDL_stdinc.h`
- replacing all existing direct C imports in `sdl3ada` on day one

## Definition Of Done

The Ada work is considered usable when all of the following are true:

- `SDL_parser` can emit Ada raw specs from tracked SDL headers
- emitted files are grouped by Ada raw package, not one merged `SDL` unit
- the generator preserves enough source provenance to explain where each output
  declaration came from
- a golden subset matches the intended `sdl3ada` thin-layer shape closely
- the generated subset can be compiled inside `sdl3ada` with only small,
  explicitly tracked overlays

## Deliverables

- provenance-aware intermediate representation
- Ada generator module and package-level output layout
- Ada mapping/config layer for naming, support headers, and symbol overrides
- golden test corpus for representative SDL headers
- overlay mechanism for non-derivable helpers and curated support symbols

## Raw-Layer Conventions

The generated thin layer should follow these conventions unless an explicit
override says otherwise:

- one Ada spec per SDL header family under `SDL.Raw.*`
- generated specs remain thin imports only; ownership, allocation policy,
  exceptions, and higher-level wrappers stay out of the raw layer
- package `with` clauses are emitted before the package declaration, with
  non-`SDL.*` units before `SDL.Raw.*` units
- package-local renames use short aliases only where they materially simplify
  the spec, such as `C`, `CE`, and `CS`
- `SDL_FooBar` names map to Ada identifiers like `Foo_Bar`, but
  `sdl3ada`-specific overrides take precedence where the handwritten raw layer
  already established stable names
- scalar typedefs become Ada `subtype` declarations where the target type is
  already representable in the thin layer
- opaque C types become `*_Object` plus `*_Access` pairs, unless a shared raw
  pointer type is explicitly reused
- C enums become Ada enums with representation clauses and C convention
- structs remain C-convention records with field-level overrides for curated
  names, types, and default expressions where the handwritten raw layer
  already depends on them
- imported functions and procedures keep C names in `External_Name` and use
  Ada parameter names shaped to match the established raw layer where possible
- `const char *` results and curated string fields use `Interfaces.C.Strings`
  pointer types instead of raw addresses when that matches the existing thin
  layer
- property macros stay as Ada string constants in the raw package that owns
  them
- generated banner comments may describe provenance, but the spec should remain
  compilable in `sdl3ada` without post-processing
- cases that are not mechanically derivable should be expressed through data
  overrides or small overlays, not scattered generator conditionals

## Current Constraints

- the current parser preprocesses `SDL.h` into a merged translation unit
- line directives are stripped today, so original header provenance is lost
- the current query layer exposes declarations, but not a normalized type model
- the current generators do not need package dependency ordering, but Ada does

## Proposed File Layout

- `gen/ada.py`
- `gen/ada/`
- `gen/ada/config.py`
- `gen/ada/overrides/`
- `ada_ir.py`
- `tests/golden/ada/`
- `tests/golden/ada/expected/`

The exact filenames can move, but the split should remain:

- parser/IR code separated from generator logic
- checked-in Ada configuration separated from generic parser code
- golden outputs kept distinct from generated scratch output under `out/`

## Milestones

### M0: Freeze Target Shape

- [x] Write down the exact raw-layer conventions the generator must follow.
- [x] List header families that map to first-class `SDL.Raw.*` packages.
- [x] List support headers that stay internal or require curation.
- [x] Define the initial golden subset.

Exit criteria:

- one source-of-truth mapping exists for header family to Ada package
- the first golden subset is stable enough to implement against

### M1: Provenance-Aware IR

- [x] Preserve original header provenance through preprocessing.
- [x] Introduce an IR layer between tree-sitter matches and generators.
- [x] Represent all declarations with normalized type information.
- [x] Record referenced types and referenced symbols for dependency analysis.
- [x] Carry platform-conditional metadata into the IR.

Exit criteria:

- any emitted Ada declaration can report its SDL header and line
- existing generators still run against the new IR or an adapter layer

### M2: Ada Type And Package Model

Current status:

- shared opaque-pointer reuse is now covered for `SDL_IOStream*` via the
  config-driven `opaque_pointer_reuse` mapping to
  `SDL.C_Pointers.IO_Stream_Pointer`, with scaffold coverage for both return
  and parameter positions
- C-to-Ada type classification now covers SDL stdinc integer aliases such as
  `Uint8`, `Sint16`, and `Sint32`, so generated packages no longer leak those
  support-header names into raw specs

- [x] Implement C-to-Ada type classification rules.
- [x] Implement package-name derivation from header family names.
- [x] Implement intra-package and inter-package dependency computation.
- [x] Implement naming conversion from `SDL_FooBar` to Ada `Foo_Bar`.
- [x] Implement support-type reuse rules for shared opaque pointers.

Exit criteria:

- IR symbols can be assigned to Ada packages deterministically
- required `with` dependencies can be derived mechanically

### M3: Ada Generator MVP

Current status:

- the generator now emits real Ada specs plus a manifest for handled symbols
- current output is usable for review and iteration, but still needs naming,
  type-policy, and golden-file tightening before it should replace handwritten
  raw specs broadly
- the preprocessor no longer skips `SDL_assert.h`, so `SDL.Raw.Assert` now
  emits into the manifest and package output
- `SDL_locale.h` now reaches `SDL.Raw.Locale`, including double-pointer return
  parsing plus config-driven return and member type overrides for
  `SDL_GetPreferredLocales` and `SDL_Locale`
- member-name overrides are now supported in the Ada renderer, which reduced
  the `SDL.Raw.Assert` diff without adding header-specific generator branches
- member-default overrides are now supported in the Ada renderer, which let
  `SDL.Raw.AsyncIO` pick up the handwritten `Outcome` record defaults and
  package-local scalar aliases without special-case generator logic
- bitflags now emit as integer subtypes plus typed constants for safe literal,
  shift, and intra-flag `or` expressions; macro-driven flag values still fall
  back to explicit unhandled comments until there is support for curated macro
  expansion or overrides
- const macros now emit Ada constants for string literals plus numeric
  literals, shifts, same-package numeric references, float literals, and
  simple casted values; duplicate preprocessor variants and macro-call bodies
  still fall back to explicit unhandled comments
- generated identifiers now avoid Ada reserved words through config-driven
  replacement plus targeted symbol overrides such as `SDL_Delay` to
  `Wait_Delay`, and smoke validation checks the generated specs for reserved
  identifier leaks
- unions now emit as Ada unchecked unions with generated variant enums and
  sanitized member names; the current non-deferred package set no longer falls
  back to unhandled union comments
- bitflag policy selection now honors the checked-in config: the default
  remains integer subtype plus constants, while explicitly allowlisted symbols
  can render as Ada enums with representation clauses when all flag values are
  derivable
- `SDL.Raw.AsyncIO` now matches the handwritten raw package closely enough for
  normalized golden comparison; the remaining direct textual diff is generator
  provenance comments plus harmless formatting differences
- package-specific rename control and parameter-mode overrides are now
  supported in the Ada renderer, which brought `SDL.Raw.Assert` into
  normalized-match territory without adding hardcoded Assert branches

- [x] Emit package prelude and package declaration boilerplate.
- [x] Emit scalar typedefs as Ada `subtype` declarations where appropriate.
- [x] Emit enums with representation clauses.
- [x] Emit bitflags using configurable policy, defaulting to integer subtype
  plus constants and allowing enum representation only where explicitly
  approved.
- [x] Emit opaque types and access types.
- [x] Emit structs and unions.
- [x] Emit callbacks as access-to-subprogram types.
- [x] Emit imported functions and procedures.
- [x] Emit property macros and other string constants.
- [x] Emit numeric constants that survive preprocessing cleanly.

Exit criteria:

- the generator can produce compilable output for the easy-header subset

### M4: Override And Overlay Support

Current status:

- symbol templates now allow a config entry to replace a generated declaration
  with curated package-local snippet lines, and `SDL_PropertiesID` now uses
  that path instead of a dedicated post-symbol injection hook
- `SDL_stdinc.h` now reaches the Ada support-header manifest, and the
  checked-in config classifies the memory/runtime slice around `SDL_malloc`,
  `SDL_realloc`, `SDL_free`, and the memory-function callback types so those
  support symbols can be tracked without emitting them into raw packages
- support-owned helper types such as `SDL_FunctionPointer` can now be mapped
  through config to Ada support types like `System.Address`, which prevents
  synthetic `SDL.Raw.Stdinc` dependencies from leaking into generated specs

- [x] Add config-driven symbol overrides.
- [x] Add config-driven package overrides.
- [x] Add support for curated helper snippets or templates.
- [x] Add support-header classification for symbols like `SDL_free`.
- [x] Add shared opaque-pointer reuse rules for symbols owned by support units.

Exit criteria:

- non-mechanical cases are expressed as data or small templates, not scattered
  generator conditionals

### M5: Golden Subset Validation

Current status:

- checked-in diff-based validation now covers `SDL_main.h`, `SDL_time.h`,
  `SDL_properties.h`, `SDL_process.h`, `SDL_locale.h`, `SDL_asyncio.h`,
  `SDL_assert.h`, `SDL_filesystem.h`, `SDL_thread.h`, `SDL_mutex.h`,
  `SDL_system.h`, `SDL_iostream.h`, and `SDL_surface.h`
- the first-wave header corpus is now present under `tests/golden/ada/expected`
- smoke validation now checks that every manifest package produces a spec, that
  `SDL.Raw.*` dependencies resolve to generated units without cycles, and that
  generated specs do not contain duplicate top-level declarations beyond legal
  incomplete/full type pairs
- smoke validation now also checks that generated declarations do not reuse Ada
  reserved words as identifiers
- smoke validation now also checks that generated packages do not leave unions
  on the explicit unhandled-comment path
- smoke validation now also checks that generated packages do not leak
  unresolved `SDL_stdinc.h` scalar aliases such as `Uint8` or `Sint16`
- smoke validation now also checks that `SDL_stdinc.h` support symbols like
  `SDL_free` remain present and classified in the manifest
- `ada-manifest.json` now carries package-level `with` metadata and raw-package
  dependency metadata, and that manifest data is checked against the generated
  specs
- temp-copy overlay validation against sibling `sdl3ada` is now a repeatable
  direct-shell check with `alr -n build`; the current full-overlay failure set
  is generator-shape and raw-compatibility work, not an environment blocker

- [x] Add expected outputs for the first-wave headers.
- [x] Add diff-based validation against checked-in golden files.
- [x] Add smoke checks for dependency ordering and duplicate definitions.
- [x] Validate generated output inside `sdl3ada`.

Exit criteria:

- golden outputs are stable and explainable
- generator regressions fail locally and in CI

Validation note:

- local validation must use Python 3.10 or newer; on the current machine
  `python` resolves to 3.14.3 and works, while `/usr/bin/python3` is 3.9.6 and
  fails on existing `match` syntax in `SDL_parser`
- local validation should run `python sdl_parser.py gen.ada` and the Ada test
  suite serially; both write under `out/ada`, and parallel runs can race on
  temporary preprocessor files
- attempted helper automation for the `sdl3ada` overlay build is currently
  blocked in this sandbox: when `alr` is launched from nested scripts or
  Python subprocesses it tries to initialize fresh offline-unavailable Alire
  state under `/tmp`, while the direct shell workflow succeeds

### M6: Expand Coverage

Current status:

- the full tracked second-wave header list is now checked into the Ada golden
  set: `SDL_filesystem.h`, `SDL_thread.h`, `SDL_mutex.h`, `SDL_system.h`, and
  `SDL_iostream.h`
- diff-based regression coverage now spans the original first-wave subset plus
  the full second-wave list without yet claiming handwritten-shape parity for
  the heavier deferred families
- `SDL_surface.h` now emits as `SDL.Raw.Surface` instead of remaining in the
  deferred-header manifest only, which makes it the first formerly deferred
  support-heavy family to move into real Ada package generation
- `SDL_surface.h` is also now checked into the Ada golden set, giving the
  support-heavy track its first diff-based regression anchor beyond manifest
  and smoke validation
- `SDL_events.h` now emits as `SDL.Raw.Events` instead of remaining in the
  deferred-header manifest, making it the second support-heavy family to move
  into real Ada package generation
- `SDL_events.h` is also now checked into the Ada golden set, so the
  support-heavy track has diff-based regression anchors for both
  `SDL_surface.h` and `SDL_events.h`
- `SDL_video.h` is now targeted as `SDL.Raw.Video` instead of remaining in the
  deferred-header manifest, which makes it the third support-heavy family to
  move into real Ada package generation
- `SDL_video.h` is also now checked into the Ada golden set, which extends
  diff-based regression coverage deeper into the window/display support-heavy
  path
- `SDL_render.h` is now targeted as `SDL.Raw.Render` instead of remaining in
  the deferred-header manifest, which makes it the fourth support-heavy
  family to move into real Ada package generation
- `SDL_render.h` is also now checked into the Ada golden set, so the
  non-GPU support-heavy families are all generated and covered by diff-based
  regression tests: `SDL_surface.h`, `SDL_events.h`, `SDL_video.h`, and
  `SDL_render.h`
- `SDL_gpu.h` is now targeted as `SDL.Raw.GPU` instead of remaining in the
  deferred-header manifest, which starts the GPU-specific rollout after the
  simpler header families stabilized
- `SDL_gpu.h` is also now checked into the Ada golden set, so every tracked
  Ada raw header family in this plan now has both generated output and
  diff-based regression coverage
- support-heavy promotion exposed and fixed a generator bug in enum
  representation rendering: C-style integer literals, same-enum references,
  and simple `|` expressions are now reduced to Ada-static integer values
- full-overlay validation against a temp copy of sibling `sdl3ada` was rerun
  after the Ada identifier/type collision fix commit, which removed earlier
  `Display_Id : Display_Id`-style build failures and left a narrower,
  concrete blocker set in `Pixels`, `Video`, `IOStream`, and atomic support
- raw spec generation now suffixes params and record members with `_Value`
  when the emitted identifier would otherwise collide with the visible Ada
  type name, and that behavior is covered by scaffold and golden tests
- a follow-up `SDL_GLContextResetNotification` Ada-name override now avoids
  the `Gl_Context_Reset_Notification` symbol clash in `SDL.Raw.Video`, and a
  fresh temp-copy overlay build confirms that `Video` is no longer in the
  remaining blocker list
- a follow-up atomic override set now preserves `Atomic_U32`/`Get_Atomic_U32`
  naming and uses `access constant` for raw getter parameters, and a fresh
  temp-copy overlay build confirms that atomic support is no longer in the
  remaining blocker list
- a generator-level enum fallback now emits selected enums as integer subtypes
  plus constants, which clears the unordered `SDL.Raw.Pixels` enum failures
  for `Pixel_Format` and `Colorspace`; the next fresh overlay build exposed a
  new `SDL.Raw.Touch` sentinel-constant range issue after `Pixels` stopped
  failing first
- follow-up touch symbol templates now render `SDL_TOUCH_MOUSEID` and
  `SDL_MOUSE_TOUCHID` with unsigned-safe sentinel constants, and the latest
  fresh overlay build narrows the remaining hard failures to `SDL.Raw.IOStream`
  compatibility plus its unresolved `Va_List`
- `RWops` direction is now decided: SDL2-style compatibility stays in the
  thick layer, so `sdl-rwops.ads` should adapt to the generated
  `SDL.Raw.IOStream` surface instead of forcing the thin layer to preserve the
  older handwritten raw names
- that decision removes generator pressure to preserve old names like
  `Status`, `Stream_Access`, and `Windows_Handle_Property` purely for thick
  compatibility, but it does not remove the remaining thin-layer `IOStream`
  work: the generator still needs a curated Ada treatment for
  `SDL_IOvprintf` / `va_list`
- the Ada generator now emits access-to-subprogram callback typedefs for
  anonymous function-pointer members in generated structs and unions, which
  fixes the raw SDL 3 surface for `SDL_IOStreamInterface` and also covers
  other callback-member records such as `SDL_VirtualJoystickDesc` and
  `SDL_StorageInterface`
- `va_list`-typed parameters now map through the support-type override path to
  `System.Address`, which removes the unresolved `Va_List` leak from generated
  raw packages including `SDL.Raw.IOStream`, `SDL.Raw.Error`, and
  `SDL.Raw.Log`
- generic unhandled-symbol comments now use `-gnatyc`-safe spacing, and a
  fresh overlay build confirms that the old `SDL.Raw.Pixels` style warnings
  are gone from the remaining failure set
- a fresh temp-copy `sdl3ada` overlay build confirms that the old
  `SDL.Raw.IOStream` callback-typedef and `IO_Stream_Interface` record-shape
  failures are gone, and a follow-up fresh overlay build confirms that the
  `Va_List` failure is gone too; the remaining `IOStream` issues are now the
  planned `RWops` thick-layer adaptation only
- that remaining thick-layer adaptation is now implemented in sibling
  `sdl3ada` branch `sdl3-purer-rwops` commit `382c419`
  (`Adapt RWops to generated IOStream raw surface`): `SDL.RWops` now keeps
  the older compatibility names locally, `src/sdl-raw-iostream.ads` was
  synced to the generated raw surface, and a direct `alr -n build` there now
  succeeds
- with that sibling change in place, the previously tracked `IOStream` /
  `RWops` compatibility blocker is no longer active; the remaining work in
  this plan is validation breadth and migration follow-through rather than a
  known core SDL 3.4.4 raw-layer compile blocker
- a fresh full temp-copy overlay rerun was then performed against the
  `sdl3ada` branch that includes commit `382c419`; that rerun confirmed that
  the old `RWops`, `IOStream`, `System`, `Misc`, and `Mutex` blocker set is
  cleared, but it exposed the next raw-layer blocker cluster deeper in the
  generated surface
- the current first-wave failures after that rerun are:
  `SDL.Raw.Events` enum ordering (`Event_Display_First`,
  `Event_Window_First`), visibility-safe unsigned operator rendering in
  `SDL.Raw.Audio`, `SDL.Raw.Joystick`, `SDL.Raw.Keycode`, and `SDL.Raw.Pen`,
  plus `SDL.Raw.Pen` sentinel constants that still need the same kind of
  unsigned-safe treatment already applied to `Touch`
- there are no deferred headers left in the manifest; if GPU promotion turns
  up generator limits, they now need to be tracked as concrete blockers
- initial migration decision: yes, migrate more of `sdl3ada`'s direct imports
  into generated `SDL.Raw.*`, but only header family by header family after
  that family is generated and golden-covered
- first migration candidates are now clear from the current `sdl3ada` sources:
  `sdl-events-events.adb` carries 21 direct SDL imports that line up with
  `SDL.Raw.Events`, and `sdl-video-surfaces.adb` carries 59 direct SDL imports
  that largely line up with `SDL.Raw.Surface`; support-owned calls like
  `SDL_free` still stay outside that first migration wave

- [x] Add second-wave subsystem headers.
- [x] Tackle support-heavy families separately.
- [x] Tackle GPU only after the simpler packages are stable.
- [x] Decide whether to migrate more of `sdl3ada`'s direct imports into
  generated `SDL.Raw.*`.

Exit criteria:

- the Ada generator covers a meaningful tracked subset beyond the MVP

## IR Schema Draft

This is the minimum normalized structure the Ada generator should consume.

```python
Symbol = {
    "kind": "function" | "enum" | "bitflag" | "opaque" | "struct" | "union"
            | "alias" | "callback" | "const" | "property" | "fn_macro",
    "c_name": str,
    "ada_package_hint": str | None,
    "origin": {
        "header": str,
        "line": int,
        "unit": str,
    },
    "platforms": list[str],
    "docs": {
        "raw": str | None,
        "params": list[dict],
        "returns": str | None,
    },
    "type": NormalizedType | None,
    "members": list[Member],
    "params": list[Param],
    "value": str | None,
    "references": {
        "types": list[str],
        "symbols": list[str],
    },
}

NormalizedType = {
    "base": str,
    "const": bool,
    "volatile": bool,
    "pointer_depth": int,
    "array_extents": list[str],
    "function_pointer": dict | None,
}
```

Required Ada-specific additions beyond the current rule classes:

- canonical base type name
- pointer depth and pointee qualifiers
- array extents
- callback signature decomposition
- referenced SDL types for dependency generation

## Ada Config Draft

The Ada generator should be data-driven for policy that is specific to Ada or
specific to `sdl3ada`.

```python
ADA_CONFIG = {
    "header_packages": {
        "SDL_assert.h": "SDL.Raw.Assert",
        "SDL_asyncio.h": "SDL.Raw.AsyncIO",
        "SDL_properties.h": "SDL.Raw.Properties",
        "SDL_main.h": "SDL.Raw.Main",
    },
    "support_headers": {
        "SDL_stdinc.h",
        "SDL_bits.h",
        "SDL_endian.h",
    },
    "opaque_pointer_reuse": {
        "SDL_IOStream": "SDL.C_Pointers.IO_Stream_Pointer",
    },
    "symbol_overrides": {
        "SDL_RunApp": {"arg_overrides": {"ArgV": "System.Address"}},
    },
    "bitflag_policy": {
        "default": "integer_subtype_and_constants",
        "enum_allowlist": set(),
    },
}
```

## First-Wave Golden Headers

These should be implemented before broader subsystem work:

- `SDL_assert.h`
- `SDL_asyncio.h`
- `SDL_properties.h`
- `SDL_main.h`
- `SDL_time.h`
- `SDL_locale.h`
- `SDL_process.h`

Why these first:

- they exercise callbacks, enums, constants, strings, opaque handles, and
  imported functions
- they avoid the worst header-family explosions
- they expose the main Ada policy decisions early

## Second-Wave Headers

- `SDL_iostream.h`
- `SDL_thread.h`
- `SDL_mutex.h`
- `SDL_system.h`
- `SDL_filesystem.h`

These are the next step because they exercise:

- cross-package dependencies
- pointer-array helpers
- callback-heavy interfaces
- support-type reuse

## Formerly Deferred Headers

- `SDL_surface.h`
- `SDL_events.h`
- `SDL_video.h`
- `SDL_render.h`
- `SDL_gpu.h`

These started out deferred because they carry one or more of:

- large constant surfaces
- many transitive dependencies
- unions or layout-sensitive records
- strong interaction with hand-written thick wrappers

Current state:

- all five now emit real `SDL.Raw.*` specs and are covered by checked-in
  golden files
- the remaining work is no longer header-family deferral, but specific
  compatibility blockers called out below for full `sdl3ada` overlay builds

## Type Mapping Rules

Initial default rules:

- scalar typedef to scalar type: emit `subtype`
- enum: emit Ada enum plus representation clause
- bitflag typedef plus macros: emit integer subtype plus constants
- opaque struct typedef: emit `null record` plus access type
- `void *`: emit `System.Address`
- `const char *` input parameter: emit `Interfaces.C.char_array` unless a
  symbol override chooses `Interfaces.C.Strings.chars_ptr`
- returned C string: emit `Interfaces.C.Strings.chars_ptr`
- callback typedef: emit access-to-subprogram with `Convention => C`
- pointer arrays returned from SDL: use generated `Interfaces.C.Pointers`
  instantiations where needed

## Validation Plan

- initial unit coverage now exists for package mapping, name conversion,
  scaffold grouping, support-type reuse, and Ada identifier collision handling
- the generator runs successfully against the local SDL 3.4.4 core checkout
  using `python sdl_parser.py gen.ada`
- the checked-in handwritten golden corpus now spans every tracked raw header
  family in this plan, validated through normalized diff tests
- [x] generator unit tests for name conversion and type mapping
- [x] golden diff tests for first-wave headers
- [ ] compile generated first-wave packages in isolation where practical
- [ ] compile generated output inside `sdl3ada` without compatibility overlays
- [ ] inspect provenance records on selected declarations

## Open Questions

- Should the Ada generator read one merged IR and regroup by original header,
  or should parsing move to one-header-at-a-time for Ada mode?
- Should unions be emitted immediately, or should some union-heavy families be
  blocked behind explicit allowlists?
- Should function-like macros ever be emitted directly, or only through curated
  overlays?

## Current Blockers

- No environment blocker is currently stopping Ada generation against the core
  SDL 3.4.4 checkout or `sdl3ada` integration validation.
- The previous `RWops` compatibility blocker was resolved in sibling
  `sdl3ada` commit `382c419`, and the follow-up full overlay rerun was
  completed. The current raw-layer compile blockers for the core SDL 3.4.4
  target are:
  1. `SDL.Raw.Events` still emits enum declarations whose representation
     values are not ordered in Ada source order, which currently stops
     `sdl-raw-events.ads` at `Event_Display_First` and `Event_Window_First`.
  2. `SDL.Raw.Audio`, `SDL.Raw.Joystick`, `SDL.Raw.Keycode`, and
     `SDL.Raw.Pen` still emit unsigned-typed constant expressions that rely on
     operators not directly visible in the generated package, which stops
     those specs before the thicker wrappers compile.
  3. `SDL.Raw.Pen` still emits typed sentinel constants that fall outside the
     target raw ID subtype ranges, which is the same class of issue already
     fixed earlier for `Touch`.

## IOStream Boundary Decision

Policy:

- `SDL.Raw.IOStream` should stay thin and SDL3-shaped
- `SDL.RWops` should carry SDL2-style compatibility in the thick layer
- the Ada generator should not preserve old handwritten raw names solely for
  `RWops`

Expected to disappear once `RWops` is adapted:

- references to old raw names such as `Status`, `Ready`, `Error`,
  `End_Of_File`, `Not_Ready`, `Read_Only`, `Write_Only`
- references to `Stream_Access`
- references to older property constant names like
  `Windows_Handle_Property`, `Stdio_File_Property`,
  `File_Descriptor_Property`, `Android_AAsset_Property`,
  `Memory_Pointer_Property`, `Memory_Size_Property`,
  `Memory_Free_Function_Property`, `Dynamic_Memory_Property`, and
  `Dynamic_Chunk_Size_Property`
- any reliance on a thin-layer `Create_Interface` helper that exists only to
  match the previous handwritten raw package

Will remain thin-layer blockers after `RWops` is adapted:

- no known `SDL.Raw.IOStream` thin-layer blockers remain after the callback
  and `va_list` fixes; the next check is a fresh overlay build once `RWops`
  is adapted

Concrete split:

- thick-layer adaptation belongs in `sdl3ada/src/sdl-rwops.ads` and
  `sdl3ada/src/sdl-rwops.adb`
- thin-layer shape fixes belong in `SDL_parser`'s Ada generator and tests
- the thick-layer side is now implemented in sibling `sdl3ada` branch
  `sdl3-purer-rwops` commit `382c419`

## Immediate Next Actions

- [x] implement provenance preservation in preprocessing
- [x] define the IR dataclasses and adapter layer from current rule matches
- [x] add Ada config skeleton with the first-wave header map
- [x] scaffold `gen/ada.py` against the IR
- [x] get `gen.ada` running against the local SDL 3.4.4 checkout
- [x] rerun the full temp-copy `sdl3ada` overlay build after the Ada
  identifier/type collision fix
- [x] add the first golden expected outputs from the current `sdl3ada` raw layer
- [x] expand the golden subset to `Assert`, `AsyncIO`, and `Locale`
- [x] replace unordered `SDL.Raw.Pixels` enums with an Ada-safe emission shape
- [x] resolve the `SDL.Raw.Video` GL reset-notification naming conflict
- [x] decide that `sdl-rwops.ads` should adapt to generated `SDL.Raw.IOStream`
  names instead of pushing legacy aliases into the thin layer
- [x] adapt `sdl-rwops.ads` and `sdl-rwops.adb` to the generated
  `SDL.Raw.IOStream` naming surface where the mismatch is only compatibility
  naming
- [x] teach the Ada generator to emit the `SDL_IOStreamInterface` callback
  typedefs required by SDL 3
- [x] teach the Ada generator to emit `IO_Stream_Interface` with
  access-to-subprogram fields instead of scalar placeholder fields
- [x] decide and implement a curated Ada treatment for `SDL_IOvprintf` /
  `va_list`
- [x] align generated atomic raw names with the existing `sdl-atomics.*` layer
- [x] render `SDL.Raw.Touch` sentinel IDs with unsigned-safe constants
- [x] decide whether to normalize unhandled-comment formatting for `-gnatyc`
  cleanliness once `IOStream` is no longer blocking the overlay build
- [x] rerun the full temp-copy `sdl3ada` overlay build against the branch that
  includes `382c419` to confirm the next end-to-end parser output integration
  state
- [ ] fix Ada enum-emission policy for ordered raw compilation in
  `SDL.Raw.Events`
- [ ] make unsigned constant emission visibility-safe in `SDL.Raw.Audio`,
  `SDL.Raw.Joystick`, `SDL.Raw.Keycode`, and `SDL.Raw.Pen`
- [ ] render `SDL.Raw.Pen` sentinel IDs with unsigned-safe constants
- [ ] rerun the full temp-copy `sdl3ada` overlay build after the `Events` /
  unsigned-constant / `Pen` fixes
