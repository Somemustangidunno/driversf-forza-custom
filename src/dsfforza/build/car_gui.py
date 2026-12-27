"""Garage pictures, HUD badges and plates, and names for enabled car packages.

The car manager calls generate() to write packages_hud.lua and runtime lists
for dsfcars.asi. Each missing plugin capability falls back independently to a
redirected copy of gui.sp, Fonts.fchunk or each language's global.fchunk.
Both paths leave the original files intact (research/car-packages.md).

The manager uses the package images and the same assignments as gui_assets.build
with --wide-glyphs.

- a maker DSF has (gui_assets.vanilla_codes on the vanilla vehicleStats): its vanilla badge
  (Manufacturer, ManufacturerName); else a 16-bit badge glyph from badge.png
  (ManufacturerGlyph, one per maker group) and a ManufacturerName string;
- a model DSF has under that maker, by its exact name (no family fallback where the package has a
  plate of its own: every Corvette had the one "Corvette" plate): its vanilla plate (Model, ModelName); else a 16-bit
  plate glyph from plate.png (ModelGlyph, shared by name and artwork) and a ModelName string;
- the garage picture from picture.dds (Picture1 "dsfforza_<media>", the name register.lua
  checks a hud entry against);
- GarageEmblem = 1..MAX_EMBLEMS when the car's package carries a garage card emblem
  (emblem.dds, dsfcar.EMBLEM) and the font has that texture (gui_assets.FORZA_LOGO_UID),
  either already present or added from the packages. With `hud.multi_emblem` in the plugin's
  capabilities, up to gui_assets.MAX_EMBLEMS (12) distinct emblem payloads are deduplicated
  (most common first in slot 1 at CARD_SF_BOX for backward compatibility) and packed into
  one 512x256 FORZA_LOGO_UID atlas (either at runtime via `emblem` / `emblem_slot` lines in
  glyphs.txt or in the generated Fonts.fchunk). Without `hud.multi_emblem`, only the single
  most-common emblem goes in as GarageEmblem = 1; other packages keep the SF disc
  (research/gui-assets.md, "Garage card emblem").

Codes and string IDs are taken where the game's current files have none: 16-bit codes from
WIDE_FIRST (256) up past every code the vehicles_font has; strings from FIRST_STRING_ID
(700000) up, reusing an ID that already has the same text (so cars of one maker share the
ManufacturerName a merged install gave it, and with it the garage group); the maker list's
one-character badge strings at GLYPH_STRING_BASE + code (mod_hud.cpp kGlyphStringBase).
"""

from __future__ import annotations

import os
from pathlib import Path

from dsfforza.build import _fs
from dsfforza.formats import chnk

GENERATED = Path("dsfcars") / "generated"
REDIRECT = "redirect.txt"
PICTURES_LIST = Path("dsfcars") / "cars" / "pictures.txt"
STRINGS_LIST = Path("dsfcars") / "cars" / "strings.txt"
GLYPHS_LIST = Path("dsfcars") / "cars" / "glyphs.txt"
HUD_LUA = Path("Common") / "UserLuaScripts" / "dsfcars" / "packages_hud.lua"
MAKERS_LUA = HUD_LUA.with_name("makers.lua")
# The maker list sorts its groups by the raw ManufacturerName ("ID:<n>", research/asi.md, "Garage and save"), and the
# game numbers its makers in no order. Every maker gets a string ID of its own from here up, numbered in the
# alphabetical order of its name, and the vanilla entries are pointed at it by register.lua (makers.lua).
MAKER_FIRST = 800000
GUI = Path("Install") / "gui.sp"
FONTS = Path("media") / "Fonts.fchunk"
LOCALE = Path("Locale")

CAP_GUI_PICTURES = "archive.gui_pictures"
CAP_LOCALE_STRINGS = "locale.strings"
CAP_HUD_FONTS = "hud.fonts"
CAP_MULTI_EMBLEM = "hud.multi_emblem"
CAP_HIRES_EMBLEM = "hud.hires_emblem"
EMBLEM_COMPAT_GLOB = "emblem_compat_*.dds"
# The generated gui.sp is only ever read through dsfcars.asi ([archive] redirect_list), whose CHNK
# reader takes up to [archive] max_entries root entries (tools/asi/dsfcars.ini; mod_archive.cpp
# g_max_entries), so there is room for a SPOI per picture, as in the vanilla gui.sp. With the
# vanilla reader's 1100, 721 pictures went 5 to a SPOI and 360 went 3 to a SPOI, and both crashed
# the garage (gui_assets.add_pictures, issue #540).
GUI_ROOT_LIMIT = 16384


# --- the SFPD fork's (ported onto upstream v1.0.2) ---


def alphabetical_makers(hud: dict, makers_of: dict, strings: dict[int, str], used: set[int]) -> dict:
    """The makers' string IDs in alphabetical order: {"strings": {id: text}, "vanilla": {old ID string: new},
    ...}. `hud` entries of the packages' cars are changed in place; `makers_of`: car ID -> its maker text."""
    g = _gui()
    text_of = {}  # maker text (upper case) -> the text as the game writes it
    vanilla_ids = {}  # the vanilla ManufacturerName string -> maker text
    for fields in g.vanilla_stats().values():
        try:
            raw = fields["ManufacturerName"]
            text = strings[int(raw.split(":")[1])]
        except (KeyError, ValueError, IndexError):
            continue
        vanilla_ids[raw] = text.upper()
        text_of.setdefault(text.upper(), text)
    for text in makers_of.values():
        text_of.setdefault(text, text)
    ranked = sorted(text_of, key=lambda t: (t.casefold(), t))
    if MAKER_FIRST + len(ranked) >= 900000 or any(MAKER_FIRST + i in used for i in range(len(ranked))):
        raise SystemExit("the string IDs for the alphabetical maker list are taken")
    alias = {text: f"ID:{MAKER_FIRST + i}" for i, text in enumerate(ranked)}
    for car_id, text in makers_of.items():
        hud[car_id]["ManufacturerName"] = alias[text]
    return {
        "strings": {MAKER_FIRST + i: text_of[text] for i, text in enumerate(ranked)},
        "vanilla": {raw: alias[text] for raw, text in vanilla_ids.items()},
    }


def picture_name(key: str, media: str) -> str:
    """The garage picture's name for a car package key (<kind>.<game>.<media>): "dsfforza_<media>", with the kind before the media for a police
    version or a variant (register.lua's hudEntry makes the same name)."""
    kind = key.split(".", maxsplit=1)[0]
    return f"dsfforza_{'' if kind == 'forza' else kind + '_'}{media.lower()}"


def write_makers_lua(path: Path, vanilla: dict[str, str]) -> None:
    lines = [
        "-- Written by dsff car_manager (src/dsfforza/build/car_gui.py); do not edit.",
        "-- vanilla ManufacturerName -> the string ID that puts the garage's makers in alphabetical order.",
        "return {",
    ]
    lines += [f'\t["{raw}"] = "{new}",' for raw, new in sorted(vanilla.items())]
    lines += ["}", ""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8", newline="\n")


def _gui():
    from dsfforza.game import gui_assets

    return gui_assets


def languages(game: Path) -> list[str]:
    root = game / LOCALE
    if not root.exists():
        return []
    return sorted(p.name for p in root.iterdir() if (p / "global.fchunk").exists())


_STRINGS_CACHE: dict[tuple[str, int, int], dict[int, str]] = {}
_FONT_STATE_CACHE: dict[tuple[str, int, int], tuple[frozenset[int], bool]] = {}


def _stat_key(path: Path) -> tuple[str, int, int]:
    st = path.stat()
    return (os.path.normcase(str(path.resolve())), st.st_size, st.st_mtime_ns)


def _read_strings_cached(path: Path) -> dict[int, str]:
    key = _stat_key(path)
    hit = _STRINGS_CACHE.get(key)
    if hit is not None:
        return hit
    data = _gui().read_strings(path)
    if len(_STRINGS_CACHE) >= 64:
        _STRINGS_CACHE.clear()
    _STRINGS_CACHE[key] = data
    return data


def font_state(fonts: Path) -> tuple[set[int], bool]:
    """(the vehicles_font's glyph codes, whether the font holds an emblem texture: the
    texture UID dsfcars.asi [hud] card_emblem binds, gui_assets.FORZA_LOGO_UID)."""
    g = _gui()
    from dsfforza.formats.vehicle_mesh import child, payload

    key = _stat_key(fonts)
    hit = _FONT_STATE_CACHE.get(key)
    if hit is not None:
        return set(hit[0]), hit[1]
    with fonts.open("rb") as stream:
        root = chnk.read_chunk(stream, 0)
        _, pk = g.font_package(root)
        codes = frozenset(g.read_glyphs(payload(stream, child(child(pk, "NONR"), "FNTD"))))
        drsp = child(child(pk, "MDXN"), "DRSP")
        uids = {payload(stream, child(t, "UIDC"))[:8] for t in drsp.children if t.tag == "TEXC"}
    has_emblem = g.FORZA_LOGO_UID in uids
    if len(_FONT_STATE_CACHE) >= 16:
        _FONT_STATE_CACHE.clear()
    _FONT_STATE_CACHE[key] = (codes, has_emblem)
    return set(codes), has_emblem


class Strings:
    """New string IDs, reusing one that already has the same text in our range."""

    def __init__(self, existing: dict[int, str], used: set[int]):
        g = _gui()
        self.first, self.limit = g.FIRST_STRING_ID, g.GLYPH_STRING_BASE
        self.by_text = {t: i for i, t in sorted(existing.items(), reverse=True) if self.first <= i < self.limit}
        self.used = set(used)
        self.new: dict[int, str] = {}
        self.next = self.first

    def id_of(self, text: str) -> str:
        if text not in self.by_text:
            while self.next in self.used:
                self.next += 1
            if self.next >= self.limit:
                raise SystemExit(f"no free string ID below {self.limit}")
            self.by_text[text] = self.next
            self.used.add(self.next)
            self.new[self.next] = text
        return f"ID:{self.by_text[text]}"


def _renamed_plate(folder: Path, model: str) -> Path:
    """A renamed car's nameplate (the SFPD fork's name table): drawn from the new name beside the package's plate.png, which shows
    Forza's (plate.renamed.png, redrawn when the name changes: its text is in plate.renamed.txt)."""
    from dsfforza.build import dsfcar

    path, text = folder / "plate.renamed.png", folder / "plate.renamed.txt"
    if not path.exists() or not text.exists() or text.read_text(encoding="utf-8") != model:
        path.write_bytes(dsfcar._png_bytes(_gui().nameplate(model)))
        text.write_text(model, encoding="utf-8")
    return path


def _image(data: bytes, kind: str):
    """A glyph image; `kind` places it in the cell as gui_assets.glyph_y does (a badge on
    the cell's bottom, a plate centred on PLATE_CENTRE_Y)."""
    from dsfforza.formats import xds

    w, h, px = xds.png_rgba(data)
    image = _gui().Image(w, h, px)
    image.kind = kind
    return image


def _plan_entries(
    cars: list[dict],
    strings: dict[int, str],
    used_codes: set[int],
    used_strings: set[int],
    *,
    emblem: set[int] | dict[int, int],
):
    """Plan HUD entries, glyph paths, new strings and picture paths without decoding images."""
    g = _gui()
    makes, models = g.vanilla_codes(strings)
    norm_models = g.normalized_models(models)
    names = Strings(strings, used_strings)
    code = max([g.WIDE_FIRST - 1, *(c for c in used_codes if c >= g.WIDE_FIRST)]) + 1
    badge_codes: dict[str, int] = {}
    plate_codes: dict[tuple[str, bytes], int] = {}
    glyph_paths: dict[int, tuple[str, Path]] = {}
    picture_paths: dict[str, Path] = {}
    hud: dict[int, dict] = {}
    makers_of: dict[int, str] = {}  # car ID -> its maker text (alphabetical_makers, the SFPD fork)
    emblem_map = emblem if isinstance(emblem, dict) else dict.fromkeys(emblem, 1)
    for car in sorted(cars, key=lambda c: c["id"]):
        n, folder = car["manifest"]["names"], Path(car["folder"])
        media = car["manifest"].get("source", {}).get("media") or car["key"].rsplit(".", 1)[-1]
        group, model = n["maker_group"].upper(), n["model"].upper()
        entry: dict = {}
        if group in makes:
            entry["Manufacturer"], entry["ManufacturerName"] = makes[group]
        else:
            entry["ManufacturerName"] = names.id_of(group)
        if group not in makes or group in g.MISPLACED_BADGES:
            if group not in badge_codes and (folder / "badge.png").exists():
                badge_codes[group], code = code, code + 1
                glyph_paths[badge_codes[group]] = ("badge", folder / "badge.png")
            if group in badge_codes:
                entry["ManufacturerGlyph"] = badge_codes[group]
        vanilla = g.stock_model(models, group, model, norm_models)
        path = folder / "plate.png"
        # The stock family's plate only for a package without a plate of its own (the SFPD fork: packages from before
        # plate_source carry the full model name too, and every Corvette would show the one "Corvette").
        if vanilla is None and not path.is_file() and not n.get("renamed_from"):
            vanilla = g.stock_model(models, group, (n.get("family") or "").upper(), norm_models)
        if vanilla:
            entry["Model"], entry["ModelName"] = vanilla
        else:
            entry["ModelName"] = names.id_of(model)
            # The name table's name (the SFPD fork): the package's plate.png shows Forza's, unless the build knew the name already
            # (its plate then has the car's badge or its maker's typeface).
            old = n.get("renamed_from")
            source = car["manifest"].get("source", {})
            logo = (
                source.get("pipeline") == "dsfforza"
                and source.get("plate_source") == "emblem"
                and source.get("game") == "HP"
            )
            if old and not logo and (old.upper() != model or "plate_source" not in source):
                path = _renamed_plate(folder, model)
            if path.is_file():
                key = (model, path.read_bytes())
                if key not in plate_codes:
                    plate_codes[key], code = code, code + 1
                    glyph_paths[plate_codes[key]] = ("plate", path)
                entry["ModelGlyph"] = plate_codes[key]
        if (folder / "picture.dds").exists():
            # a police version or a variant has a picture of its own (picture_name): the civilian car it is made from keeps its own
            name = picture_name(car["key"], media)
            picture_paths[name] = folder / "picture.dds"
            entry["Picture1"] = name
        slot = emblem_map.get(car["id"])
        if slot:
            entry[g.EMBLEM_FIELD] = slot
        hud[car["id"]] = entry
        makers_of[car["id"]] = group
    if code > 0xD800:
        raise SystemExit(f"16-bit glyph codes run into the UTF-16 surrogate range ({code:#x})")
    maker_map = alphabetical_makers(hud, makers_of, strings, used_strings)
    new_strings = dict(names.new)
    new_strings.update(maker_map.pop("strings"))
    new_strings.update(g.glyph_strings(badge_codes.values()))  # the maker list's badges (mod_hud)
    return hud, glyph_paths, new_strings, picture_paths, maker_map


def plan(
    cars: list[dict],
    strings: dict[int, str],
    used_codes: set[int],
    used_strings: set[int],
    *,
    emblem: set[int] | dict[int, int],
):
    """({id: hud.lua entry}, {code: glyph Image}, {string ID: text}, {picture name: DDS}).
    `emblem`: the IDs (or {id: 1-based slot}) whose garage card shows an emblem (GarageEmblem)."""
    hud, glyph_paths, new_strings, picture_paths, maker_map = _plan_entries(
        cars, strings, used_codes, used_strings, emblem=emblem
    )
    glyphs = {code: _image(path.read_bytes(), kind) for code, (kind, path) in glyph_paths.items()}
    pictures = {name: path.read_bytes() for name, path in picture_paths.items()}
    return hud, glyphs, new_strings, pictures, maker_map


def format_hud_lua(header: list[str], hud: dict[int, dict]) -> str:
    lines = [*header, "return {"]
    for i, entry in sorted(hud.items()):
        fields = ", ".join(f"{k} = {v!r}" if isinstance(v, int) else f'{k} = "{v}"' for k, v in entry.items())
        lines.append(f"\t[{i}] = {{ {fields} }},")
    lines += ["}", ""]
    return "\n".join(lines)


def write_hud_lua(path: Path, hud: dict[int, dict]) -> None:
    text = format_hud_lua(
        [
            "-- Written by dsff car_manager (src/dsfforza/build/car_gui.py); do not edit.",
            "-- vehicleStats overrides of the enabled car packages, as hud.lua's: pictures, badges and",
            "-- plates from dsfcars\\generated\\ (opened in place of the game's by dsfcars.asi).",
        ],
        hud,
    )
    _fs.write_atomic(path, text.encode("utf-8"))


REDIRECT_HEADER = "# written by dsff car_manager: game file|replacement (game folder relative)"


def _traffic_redirects(game: Path) -> list[tuple[Path, Path]]:
    """The traffic settings' copy of the AI file (build/traffic.py), when there is one: it lives
    outside GENERATED, so a GUI generation keeps it, and goes in the same redirect list."""
    from dsfforza.build import traffic

    return [(traffic.AI_FILE, traffic.AI_COPY)] if (Path(game) / traffic.AI_COPY).exists() else []


def set_redirect(game: Path, game_file: Path, replacement: Path | None) -> None:
    """One line of the redirect list: `game_file` opened as `replacement` (None: the line goes).
    The list is removed when nothing is left in it and no GUI copy needs it."""
    path = Path(game) / GENERATED / REDIRECT
    key = str(game_file).replace("/", "\\").lower()
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else [REDIRECT_HEADER]
    kept = [line for line in lines if line.split("|", 1)[0].strip().lower() != key]
    if replacement is not None:
        kept.append(f"{game_file}|{replacement}".replace("/", "\\"))
    if not [line for line in kept if line.strip() and not line.startswith("#")]:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(kept) + "\n", encoding="utf-8", newline="\n")


def _rel_to_game(game: Path, path: Path) -> str:
    try:
        return str(path.resolve().relative_to(game.resolve())).replace("/", "\\")
    except ValueError:
        return str(path).replace("/", "\\")


def _escape_runtime_string(text: str) -> str:
    out = []
    for ch in text:
        cp = ord(ch)
        if ch == "\\":
            out.append("\\\\")
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        elif cp < 0x20 or cp == 0x7F or 0x100 <= cp <= 0xFFFF:
            out.append(f"\\u{cp:04X}")
        else:
            out.append(ch)
    return "".join(out)


def _write_pictures_list(game: Path, picture_paths: dict[str, Path]) -> None:
    path = game / PICTURES_LIST
    if not picture_paths:
        path.unlink(missing_ok=True)
        return
    lines = ["# written by dsff car_manager: <picture_name> <dds_path> (game folder relative)"]
    lines += [f"{name} {_rel_to_game(game, dds)}" for name, dds in sorted(picture_paths.items())]
    _fs.write_atomic(path, "\n".join(lines) + "\n")


def _write_strings_list(game: Path, new_strings: dict[int, str]) -> None:
    path = game / STRINGS_LIST
    if not new_strings:
        path.unlink(missing_ok=True)
        return
    lines = ["# written by dsff car_manager: <string_id> <utf8_text> (\\uXXXX escapes supported)"]
    lines += [f"{sid} {_escape_runtime_string(text)}" for sid, text in sorted(new_strings.items())]
    _fs.write_atomic(path, "\n".join(lines) + "\n")


def _write_glyphs_list(game: Path, glyph_paths: dict[int, tuple[str, Path]], emblem_paths: list[Path]) -> None:
    path = game / GLYPHS_LIST
    if not glyph_paths and not emblem_paths:
        path.unlink(missing_ok=True)
        return
    lines = [
        "# written by dsff car_manager: glyph <code> <badge|plate> <png_path> / emblem <dds_path> / emblem_slot <n> <dds_path>"
    ]
    for code, (kind, png) in sorted(glyph_paths.items()):
        lines.append(f"glyph {code} {kind} {_rel_to_game(game, png)}")
    for idx, emb_path in enumerate(emblem_paths):
        rel = _rel_to_game(game, emb_path)
        lines.append(f"emblem {rel}" if idx == 0 else f"emblem_slot {idx + 1} {rel}")
    _fs.write_atomic(path, "\n".join(lines) + "\n")


def clear(game: Path) -> None:
    """No generated files or runtime GUI lists: the redirect list, the copies, the runtime lists
    and packages_hud.lua go (the traffic copy's line stays, when there is one)."""
    import shutil

    game = Path(game)
    shutil.rmtree(game / GENERATED, ignore_errors=True)
    for rel in (HUD_LUA, MAKERS_LUA, PICTURES_LIST, STRINGS_LIST, GLYPHS_LIST):  # (MAKERS_LUA: the SFPD fork's)
        (game / rel).unlink(missing_ok=True)
    for compat in (game / GLYPHS_LIST.parent).glob(EMBLEM_COMPAT_GLOB):
        compat.unlink(missing_ok=True)
    for a, b in _traffic_redirects(game):
        set_redirect(game, a, b)


def emblems(cars: list[dict]) -> dict[int, bytes]:
    """{car ID: its package's garage card emblem texture}, for the cars whose package carries a
    good one (dsfcar.EMBLEM in the car's folder, as the manager installed it)."""
    from dsfforza.build import dsfcar

    out = {}
    for car in cars:
        try:
            data = (Path(car["folder"]) / dsfcar.EMBLEM).read_bytes()
        except OSError:
            continue
        if not dsfcar.emblem_problems(data):
            out[car["id"]] = data
    return out


def _select_emblems(
    cars: list[dict], *, has_emblem: bool, multi: bool, hires: bool, log
) -> tuple[dict[int, int], dict[bytes, bytes], list[Path], list[bytes]]:
    from dsfforza.build import dsfcar

    g = _gui()
    own = emblems(cars)
    if has_emblem:
        return dict.fromkeys(own, 1), {}, [], []
    if not own:
        return {}, {}, [], []
    by_payload: dict[bytes, list[int]] = {}
    for cid, data in sorted(own.items()):
        by_payload.setdefault(data, []).append(cid)
    # Most-common emblem first (slot 1 at CARD_SF_BOX for single-emblem / older-plugin compat);
    # lowest car ID breaks ties deterministically.
    ranked = sorted(by_payload.items(), key=lambda kv: (-len(kv[1]), kv[1][0]))
    limit = g.MAX_EMBLEMS if multi else 1
    chosen = ranked[:limit]
    car_by_id = {c["id"]: c for c in cars}
    slots: dict[int, int] = {}
    paths: list[Path] = []
    payloads: list[bytes] = []
    for idx, (data, cids) in enumerate(chosen, start=1):
        for cid in cids:
            slots[cid] = idx
        paths.append(Path(car_by_id[cids[0]]["folder"]) / dsfcar.EMBLEM)
        payloads.append(data)
    dropped = len(own) - len(slots)
    if dropped:
        log(f"{dropped} cars carry another garage card emblem: they keep the SF disc")
    atlas = (
        g.pack_emblem_atlas(payloads, hires=hires)
        if (hires or len(payloads) > 1 or _is_tile_emblem(payloads[0]))
        else payloads[0]
    )
    return slots, {g.FORZA_LOGO_UID: atlas}, paths, payloads


def _is_tile_emblem(data: bytes) -> bool:
    from dsfforza.build import dsfcar

    try:
        w, h, _, _ = dsfcar.dds_info(data)
    except (ValueError, OSError):
        return False
    return (w, h) == _gui().EMBLEM_TILE_SIZE


def _prepare_runtime_emblem_paths(
    game: Path, emblem_paths: list[Path], emblem_payloads: list[bytes], *, hires: bool
) -> list[Path]:
    """Return paths to list in glyphs.txt; for older plugins lacking hud.hires_emblem, downscale
    any 412x292 tile into a cached legacy 512x256 emblem_compat_<slot>.dds under dsfcars/cars/."""
    g = _gui()
    cars_dir = game / GLYPHS_LIST.parent
    keep: set[Path] = set()
    out: list[Path] = []
    for idx, (src_path, data) in enumerate(zip(emblem_paths, emblem_payloads, strict=True), start=1):
        if not hires and _is_tile_emblem(data):
            compat = cars_dir / f"emblem_compat_{idx}.dds"
            _fs.write_atomic(compat, g.emblem_to_legacy_dds(data))
            out.append(compat)
            keep.add(compat)
        else:
            out.append(src_path)
    if cars_dir.is_dir():
        for stale in cars_dir.glob(EMBLEM_COMPAT_GLOB):
            if stale not in keep:
                stale.unlink(missing_ok=True)
    return out


def _commit_generated_dir(game: Path, staged: Path | None) -> None:
    import shutil

    out = game / GENERATED
    if staged is None:
        shutil.rmtree(out, ignore_errors=True)
        return
    old = out.with_name(out.name + ".old")
    shutil.rmtree(old, ignore_errors=True)
    if out.exists():
        out.replace(old)
    staged.replace(out)
    shutil.rmtree(old, ignore_errors=True)


def _write_runtime_lists(
    game: Path,
    *,
    rt_pictures: bool,
    rt_strings: bool,
    rt_fonts: bool,
    picture_paths: dict[str, Path],
    new_strings: dict[int, str],
    glyph_paths: dict[int, tuple[str, Path]],
    emblem_paths: list[Path],
) -> list[str]:
    runtime_parts: list[str] = []
    if rt_pictures:
        _write_pictures_list(game, picture_paths)
        runtime_parts.append("gui.sp")
    else:
        (game / PICTURES_LIST).unlink(missing_ok=True)
    if rt_strings:
        _write_strings_list(game, new_strings)
        runtime_parts.append("strings")
    else:
        (game / STRINGS_LIST).unlink(missing_ok=True)
    if rt_fonts:
        _write_glyphs_list(game, glyph_paths, emblem_paths)
        runtime_parts.append("Fonts.fchunk")
    else:
        (game / GLYPHS_LIST).unlink(missing_ok=True)
    return runtime_parts


def _stage_legacy_files(
    game: Path,
    base: Path,
    langs: list[str],
    *,
    pictures: dict[str, bytes],
    glyphs: dict,
    textures: dict[bytes, bytes],
    new_strings: dict[int, str],
    report: dict,
) -> tuple[Path | None, list[tuple[Path, Path]]]:
    import shutil

    g = _gui()
    traffic = _traffic_redirects(game)
    if not (pictures or glyphs or textures or new_strings or traffic):
        return None, []
    out = game / GENERATED
    staged = out.with_name(out.name + ".new")
    shutil.rmtree(staged, ignore_errors=True)
    staged.mkdir(parents=True)
    redirects: list[tuple[Path, Path]] = []
    try:
        if pictures:
            report["gui"] = g.add_pictures(base / GUI, staged / "gui.sp", pictures, root_limit=GUI_ROOT_LIMIT)
            redirects.append((GUI, GENERATED / "gui.sp"))
        if glyphs or textures:
            report["fonts"] = g.add_glyphs(base / FONTS, staged / "Fonts.fchunk", glyphs, textures)
            redirects.append((FONTS, GENERATED / "Fonts.fchunk"))
        if new_strings:
            for lang in langs:
                rel = LOCALE / lang / "global.fchunk"
                (staged / rel).parent.mkdir(parents=True, exist_ok=True)
                g.add_strings(base / rel, staged / rel, new_strings)
                redirects.append((rel, GENERATED / rel))
        lines = [REDIRECT_HEADER]
        lines += [f"{a}|{b}".replace("/", "\\") for a, b in redirects + traffic]
        (staged / REDIRECT).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    except BaseException:
        shutil.rmtree(staged, ignore_errors=True)
        raise
    return staged, redirects


def generate(
    game: Path,
    cars: list[dict],
    base: Path | None = None,
    log=print,
    *,
    capabilities: set[str] | None = None,
) -> dict:
    """Write GUI data for `cars` ([{id, key, manifest, folder}], the enabled packages) and
    packages_hud.lua. Returns a report.

    When `capabilities` advertises `archive.gui_pictures`, `locale.strings` and/or `hud.fonts`,
    the matching assets are written as lightweight runtime lists under `dsfcars\\cars\\` for
    `dsfcars.asi` instead of copying `gui.sp`, `Locale\\*\\global.fchunk` or `Fonts.fchunk`
    under `dsfcars\\generated\\`. Missing capabilities fall back cleanly to legacy generated
    copies and `redirect.txt`."""
    g = _gui()
    game = Path(game)
    base = Path(base) if base else game
    if not cars:
        clear(game)
        return {"cars": 0}
    g.require_vanilla_stats()  # before anything is written (issue #544)
    caps = capabilities or set()
    rt_pictures = CAP_GUI_PICTURES in caps
    rt_strings = CAP_LOCALE_STRINGS in caps
    rt_fonts = CAP_HUD_FONTS in caps
    multi_emblem = CAP_MULTI_EMBLEM in caps
    hires_emblem = CAP_HIRES_EMBLEM in caps

    langs = languages(base)
    strings_by_lang = {lang: _read_strings_cached(base / LOCALE / lang / "global.fchunk") for lang in langs}
    base_lang = ("English" if "English" in langs else langs[0]) if langs else None
    strings = strings_by_lang[base_lang] if base_lang is not None else {}
    used_strings: set[int] = set()
    for lang_strings in strings_by_lang.values():
        used_strings |= lang_strings.keys()
    codes, has_emblem = font_state(base / FONTS)
    shown, textures, emblem_paths, emblem_payloads = _select_emblems(
        cars, has_emblem=has_emblem, multi=multi_emblem, hires=hires_emblem, log=log
    )
    if rt_fonts:
        emblem_paths = _prepare_runtime_emblem_paths(game, emblem_paths, emblem_payloads, hires=hires_emblem)
    elif (game / GLYPHS_LIST.parent).is_dir():
        for stale in (game / GLYPHS_LIST.parent).glob(EMBLEM_COMPAT_GLOB):
            stale.unlink(missing_ok=True)

    if rt_pictures or rt_fonts:
        hud, glyph_paths, new_strings, picture_paths, maker_map = _plan_entries(
            cars, strings, codes, used_strings, emblem=shown
        )
        glyphs = {} if rt_fonts else {c: _image(p.read_bytes(), k) for c, (k, p) in glyph_paths.items()}
        pictures = {} if rt_pictures else {n: p.read_bytes() for n, p in picture_paths.items()}
    else:
        hud, glyphs, new_strings, pictures, maker_map = plan(cars, strings, codes, used_strings, emblem=shown)
        glyph_paths, picture_paths = {}, {}

    n_pictures = len(picture_paths) if rt_pictures else len(pictures)
    n_glyphs = len(glyph_paths) if rt_fonts else len(glyphs)
    report: dict = {
        "cars": len(cars),
        "glyphs": n_glyphs,
        "strings": len(new_strings),
        "emblem": bool(textures),
        "emblems": len(emblem_paths),
    }

    runtime_parts = _write_runtime_lists(
        game,
        rt_pictures=rt_pictures,
        rt_strings=rt_strings,
        rt_fonts=rt_fonts,
        picture_paths=picture_paths,
        new_strings=new_strings,
        glyph_paths=glyph_paths,
        emblem_paths=emblem_paths,
    )
    staged, redirects = _stage_legacy_files(
        game,
        base,
        langs,
        pictures={} if rt_pictures else pictures,
        glyphs={} if rt_fonts else glyphs,
        textures={} if rt_fonts else textures,
        new_strings={} if rt_strings else new_strings,
        report=report,
    )
    _commit_generated_dir(game, staged)
    write_hud_lua(game / HUD_LUA, hud)
    write_makers_lua(game / MAKERS_LUA, maker_map["vanilla"])
    report["redirects"] = [str(a) for a, _ in redirects]
    if runtime_parts:
        report["runtime"] = runtime_parts
    via = f" (runtime: {', '.join(runtime_parts)})" if runtime_parts else ""
    emblem_note = (
        f", {len(emblem_paths)} garage card emblems"
        if len(emblem_paths) > 1
        else (", the garage card emblem" if textures else "")
    )
    log(
        f"generated: {n_pictures} pictures, {n_glyphs} glyphs, {len(new_strings)} strings "
        f"({len(langs)} languages){emblem_note} for {len(cars)} cars{via}"
    )
    return report
