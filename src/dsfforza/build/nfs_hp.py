"""Hot Pursuit (2010) cars no Forza game has, built like Forza cars (research/nfs-hp.md).

The model is Hot Pursuit's (convert/nfs_hp.py). What Hot Pursuit does not have in Forza's terms (engine curve, suspension, gearing, engine sound)
comes from the closest Forza car of the user's own discs: a copy of its game database in which that car has this one's name, power, torque,
weight, top speed and measures (`car_database`), so handling, stats, price and rating are worked out as for any other car.
"""

from __future__ import annotations

import argparse
import math
import re
import shutil
import sqlite3
from dataclasses import replace
from pathlib import Path

from dsfforza import REPO
from dsfforza.build import car_package, dsfcar, fh4, port_batch, port_car
from dsfforza.convert import engine_sound, nfs_hp, paint
from dsfforza.convert import forza_materials as fm
from dsfforza.convert.nfs_hp import Spec
from dsfforza.custom import gallardo

GAME = "HP"
SPOOL = 1  # the car's ID in its package; the car manager gives it its own
STEAM = "Need for Speed Hot Pursuit"

BLACK, WHITE, SILVER, GREY = (12, 12, 14), (236, 236, 236), (168, 171, 175), (74, 78, 84)
SOBER = (BLACK, WHITE, SILVER, GREY, (16, 28, 54), (92, 14, 22), (112, 96, 72), (54, 66, 58))
# the Balboni's own, measured on it in Hot Pursuit (custom/gallardo.py)
# Hot Pursuit's many small textures share one sheet: on 1024 x 1024 most of its artwork was drawn as flat colours (ART_MIN_SCALE_SHARE)
ATLAS_SIZE = (2048, 1024)
SAME_COLOUR = 16  # two paints this near (of 255 a channel) are one
BALBONI = tuple(rgb for rgb, _, _ in gallardo.CARS["LAM_GallardoLP5502VB_09"]["colours"])
SUPER_SNAKE = (
    (250, 250, 250),
    (194, 198, 198),
    (5, 5, 5),
    (88, 89, 89),
    (220, 1, 1),
)  # FM4's of the GT500 (2010) but the blues: its stripes are blue

# hp id, media, make, model, year, the Forza car its other figures are of, kW, Nm, kg, mph
CARS = {
    s.media.lower(): s
    for s in (
        # Carbon Motors gave 300 hp and 420 lb-ft (BMW's 3.0 turbodiesel), 4,000 lb and 155 mph
        Spec(
            383155,
            "CAR_E7_13",
            "Carbon Motors",
            "E7",
            2013,
            "BMW_135iCoupe_09",
            224,
            569,
            1814,
            155,
            SOBER,
            (0, 0, 0.47, 0.98),
            built_in_lights=True,
            paints_of="",
        ),
        Spec(
            321070,
            "POR_911Targa4S_10",
            "Porsche",
            "911 Targa 4S",
            2010,
            "POR_997Turbo_07",
            283,
            420,
            1555,
            185,
            ((173, 174, 178),),
            cabin="POR_997Turbo_07",
        ),
        Spec(
            380845,
            "POR_911TurboSCab_10",
            "Porsche",
            "911 Turbo S Cabriolet",
            2010,
            "POR_997Turbo_07",
            390,
            700,
            1670,
            195,
            ((74, 56, 48),),
            cabin="POR_997Turbo_07",
            open_top=True,
        ),
        Spec(
            383432,
            "POR_918Concept_10",
            "Porsche",
            "918 Spyder Concept",
            2010,
            "POR_CarreraGT_03",
            528,
            750,
            1490,
            199,
            ((178, 179, 176),),
            paints_of="",
        ),
        Spec(
            118196,
            "POR_BoxsterSpyder_10",
            "Porsche",
            "Boxster Spyder",
            2010,
            "POR_BoxsterS_10",
            235,
            370,
            1275,
            166,
            ((183, 186, 181),),
            stripes=True,
            cabin="POR_BoxsterS_10",
            open_top=True,
        ),
        Spec(
            118984,
            "AUD_R8Spyder_11",
            "Audi",
            "R8 Spyder 5.2 FSI",
            2011,
            "aud_r8v10_10",
            386,
            530,
            1720,
            194,
            ((92, 62, 44),),
            cabin="aud_r8v10_10",
            open_top=True,
        ),
        Spec(
            1065045,
            "BEN_SupersportsConv_10",
            "Bentley",
            "Continental Supersports Convertible",
            2010,
            "BEN_ContinentalSS_10",
            463,
            800,
            2395,
            202,
            ((204, 5, 26),),
            cabin="BEN_ContinentalSS_10",
            open_top=True,
        ),
        Spec(
            172756,
            "BMW_M6Convertible_07",
            "BMW",
            "M6 Convertible",
            2007,
            "BMW_M6_10",
            373,
            520,
            2005,
            190,
            ((112, 23, 23),),
            cabin="BMW_M6_10",
            open_top=True,
        ),
        Spec(
            380071,
            "BUG_VeyronGrandSport_09",
            "Bugatti",
            "Veyron 16.4 Grand Sport",
            2009,
            "BUG_Veyron_09",
            736,
            1250,
            1990,
            253,
            ((245, 242, 236),),
            cabin="BUG_Veyron_09",
            open_top=True,
            second=(frozenset({0x9BC23677, 0x62E26F08, 0xEF359DDC}), (14, 14, 15)),
        ),
        Spec(
            380673,
            "PAG_ZondaCinqueRoadster_09",
            "Pagani",
            "Zonda Cinque Roadster",
            2009,
            "PAG_ZondaCinque_09",
            499,
            780,
            1260,
            217,
            ((247, 244, 227),),
            cabin="PAG_ZondaCinque_09",
            open_top=True,
        ),
        Spec(
            383026,
            "AST_DBSVolante_09",
            "Aston Martin",
            "DBS Volante",
            2009,
            "AST_DBS_09",
            380,
            570,
            1810,
            191,
            ((185, 185, 177),),
            cabin="AST_DBS_09",
            open_top=True,
        ),
        Spec(
            1065326,
            "DOD_ViperSRT10Conv_10",
            "Dodge",
            "Viper SRT10 Convertible",
            2010,
            "DOD_ViperSRT10ACR_08",
            447,
            760,
            1556,
            202,
            ((96, 98, 102),),
            cabin="DOD_ViperSRT10ACR_08",
            open_top=True,
        ),
        Spec(
            172321,
            "LAM_GallardoLP5604_08",
            "Lamborghini",
            "Gallardo LP 560-4",
            2008,
            "LAM_GallardoLP570_11",
            412,
            540,
            1560,
            202,
            ((252, 253, 255),),
            cabin="LAM_GallardoLP570_11",
        ),
        Spec(
            380415,
            "LAM_GallardoLP5502VB_09",
            "Lamborghini",
            "Gallardo LP 550-2 Valentino Balboni",
            2009,
            "LAM_GallardoLP570_11",
            405,
            540,
            1530,
            199,
            BALBONI,
            cabin="LAM_GallardoLP570_11",
            rear_drive=True,
            stripes=True,
        ),
        Spec(
            380329,
            "FOR_ShelbyGT500Super_10",
            "Ford",
            "Shelby GT500 Super Snake",
            2010,
            "FOR_ShelbyGT500_10",
            559,
            881,
            1789,
            205,
            SUPER_SNAKE,
            cabin="FOR_ShelbyGT500_10",
            stripes=True,
            paints_of="",
        ),
        Spec(
            383249,
            "LAM_GallardoLP560Spyder_09",
            "Lamborghini",
            "Gallardo LP 560-4 Spyder",
            2009,
            "LAM_GallardoLP570_11",
            412,
            540,
            1700,
            201,
            ((252, 253, 255),),
            cabin="LAM_GallardoLP570_11",
            open_top=True,
        ),
        Spec(
            380544,
            "MAS_GranCabrio_10",
            "Maserati",
            "GranCabrio",
            2010,
            "MAS_GranTurismoS_10",
            323,
            490,
            1980,
            176,
            ((104, 112, 122),),
            cabin="MAS_GranTurismoS_10",
            open_top=True,
        ),
        Spec(
            1065371,
            "LAM_MurcielagoLP650_10",
            "Lamborghini",
            "Murcielago LP 650-4 Roadster",
            2010,
            "LAM_LP6704SV_10",
            478,
            660,
            1870,
            205,
            ((84, 88, 94),),
            stripes=True,
            cabin="LAM_LP6704SV_10",
            open_top=True,
            paints_of="",
        ),
        Spec(
            380931,
            "NIS_370ZRoadster_10",
            "Nissan",
            "370Z Roadster",
            2010,
            "NIS_370Z_10",
            248,
            366,
            1586,
            155,
            ((44, 20, 28),),
            cabin="NIS_370Z_10",
            open_top=True,
        ),
        Spec(
            172502,
            "MER_SLR722_06",
            "Mercedes-Benz",
            "SLR McLaren 722 Edition",
            2006,
            "MER_SLR_05",
            478,
            820,
            1693,
            209,
            ((92, 96, 102),),
            cabin="MER_SLR_05",
        ),
        Spec(
            383198,
            "JAG_XKR_09",
            "Jaguar",
            "XKR",
            2009,
            "JAG_XKRS_09",
            375,
            625,
            1753,
            174,
            ((10, 10, 10),),
            cabin="JAG_XKRS_12",
        ),
        Spec(
            380372,
            "FOR_InterceptorConcept_10",
            "Ford",
            "Police Interceptor Concept",
            2010,
            "FOR_TaurusSHO_10",
            272,
            475,
            1891,
            148,
            ((12, 12, 14),),
            cabin="FOR_TaurusSHO_10",
            light_bar=((-0.65, 1.515, -0.32), (0.65, 1.7, 0.1)),
            paints_of="",
        ),
    )
}


# The cars that are police cars too, and how each is painted (police.KINDS) and pooled (tools/batches/police.txt's sections)
POLICE = {"car_e7_13": ("regular", "sports", "saloon"), "for_interceptorconcept_10": ("regular", "regular", "saloon")}
POLICE_ONLY = frozenset(
    {"for_interceptorconcept_10"}
)  # a police car by design, and the Taurus it is made from is there already


REAR_DRIVE = 2  # DriveTypeID, and the powertrain of a mid-engined car that drives its rear wheels (the 458 Italia's)


def _set_eye(db: sqlite3.Connection, cid: int, spec: Spec, body: list) -> None:
    """The place the cockpit camera hangs from (CarPartPositions 9, between the driver's hands): the cabin's car's, moved with the cabin.
    With Hot Pursuit's own cabin there is none: the converter takes the steering wheel's middle."""
    where = "FROM CarPartPositions WHERE PartId = 9 AND Ordinal = "
    source, place = _cabin_folder(spec), None
    if source is not None:
        other = sqlite3.connect(f"file:{(source.parent / 'gamedb.slt').as_posix()}?mode=ro", uri=True)
        try:
            for one, media in ((db, spec.media if spec.cabin == spec.base else spec.cabin), (other, spec.cabin)):
                query = f"SELECT PartPosX, PartPosY, PartPosZ {where}(SELECT Id FROM Data_Car WHERE lower(MediaName) = lower(?))"
                place = place or one.execute(query, (media,)).fetchone()
        finally:
            other.close()
    if place is None:
        db.execute(f"DELETE {where}?", (cid,))
        return
    _, y, z = nfs_hp.cabin_shift(source, spec.cabin, body)
    values = (place[0], place[1] + float(y), place[2] - float(z), cid)  # (the table's z points ahead, the body's back)
    db.execute(
        "UPDATE CarPartPositions SET PartPosX = ?, PartPosY = ?, PartPosZ = ? WHERE PartId = 9 AND Ordinal = ?", values
    )


def car_database(base: Path, spec: Spec, dims, box, sections: list, out: Path) -> Path:
    """A copy of the game database in which spec.base is this car."""
    shutil.copyfile(base, out)
    db = sqlite3.connect(out)
    try:
        db.row_factory = sqlite3.Row
        car = db.execute("SELECT * FROM Data_Car WHERE lower(MediaName) = lower(?)", (spec.base,)).fetchone()
        if car is None:
            raise ValueError(f"{spec.media}: {spec.base} is not in {base}")
        cid = car["Id"]
        ratio = spec.kw * 10 / car["SimPeakPower"]
        seconds = 1.9 * (spec.kg / 1000) / (spec.kw / 100) ** 0.72 + 0.6  # 0-60 mph: only the garage's stat
        for column, value in {
            "MediaName": spec.media,
            "Year": spec.year,
            "SimPeakPower": spec.kw * 10,
            "SimPeakTorque": spec.nm / 100,
            "CurbWeight": spec.kg / 100,
            "TopSpeed-mph": spec.mph,
            "Time:0-60-sec": seconds,
            "BaseCost": car["BaseCost"] * ratio,
        }.items():
            db.execute(f'UPDATE Data_Car SET "{column}" = ? WHERE Id = ?', (value, cid))
        _set_eye(db, cid, spec, sections)
        if spec.rear_drive:
            db.execute(
                "UPDATE Data_Car SET DriveTypeID = ?, PowertrainID = ? WHERE Id = ?", (REAR_DRIVE, REAR_DRIVE, cid)
            )
            db.execute(
                "UPDATE List_UpgradeDrivetrain SET PowertrainId = ? WHERE Ordinal = ? AND IsStock = 1",
                (REAR_DRIVE, cid),
            )
        body = db.execute(
            "SELECT CarBodyID FROM List_UpgradeCarBody WHERE Ordinal = ? AND IsStock = 1", (cid,)
        ).fetchone()[0]
        db.execute("UPDATE List_UpgradeCarBodyWeight SET Mass = ? WHERE CarBodyId = ? AND IsStock = 1", (spec.kg, body))
        low, high = box
        for column, value in {
            "ModelWheelbase": dims.wheelbase,
            "ModelFrontTrackOuter": dims.track_outer,
            "ModelRearTrackOuter": dims.rear_track_outer or dims.track_outer,
            "BottomCenterWheelbasePosZ": dims.mid_z,
            **{f"PristineBoundingBoxMin{a}": float(v) for a, v in zip("XYZ", low, strict=True)},
            **{f"PristineBoundingBoxMax{a}": float(v) for a, v in zip("XYZ", high, strict=True)},
        }.items():
            db.execute(f"UPDATE Data_CarBody SET {column} = ? WHERE Id = ?", (value, body))
        db.commit()
    finally:
        db.close()
    return out


def _steam_libraries() -> list[Path]:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            steam = Path(winreg.QueryValueEx(key, "SteamPath")[0])
    except OSError:
        return []
    text = ""
    for name in ("steamapps/libraryfolders.vdf", "config/libraryfolders.vdf"):
        if (steam / name).is_file():
            text += (steam / name).read_text(encoding="utf-8", errors="replace")
    return [Path(p.replace("\\\\", "\\")) for p in [str(steam), *re.findall(r'"path"\s+"([^"]+)"', text)]]


def game_folder(given: Path | None = None) -> Path | None:
    """Hot Pursuit (2010): the given folder, else Steam's libraries."""
    if given is not None:
        return Path(given) if (Path(given) / "VEHICLES").is_dir() else None
    folders = (library / "steamapps" / "common" / STEAM for library in _steam_libraries())
    return next((f for f in folders if (f / "VEHICLES").is_dir()), None)


def remastered_folder() -> Path | None:
    """Hot Pursuit Remastered: in Steam's libraries, or a folder of a library's drive (another shop's copy)."""
    libraries = _steam_libraries()
    for place in [*(x / "steamapps" / "common" for x in libraries), *dict.fromkeys(Path(x.anchor) for x in libraries)]:
        for folder in place.glob("*Hot Pursuit*Remastered*") if place.is_dir() else ():
            if (folder / "VEHICLES").is_dir():
                return folder
    return None


def game_emblem(game: Path, spec: Spec) -> bytes | None:
    """The garage card's logo of the game the car is from: the Remastered's where that has the car too (and the player has it), else
    Hot Pursuit's (the E7 and the SLR 722 are only in the 2010 game)."""
    from dsfforza.game import gui_assets as gui
    from dsfforza.game import nfs_logos

    again = remastered_folder()
    logo = None
    if again is not None and (again / "VEHICLES" / f"VEH_{spec.car}_MS.BIN").is_file():
        logo = nfs_logos.game_logo(again, remastered=True)
    if logo is None:
        logo = nfs_logos.game_logo(game, remastered=False)
    if logo is None:
        return None
    return gui.picture_dds(gui.forza_emblem_tile(gui.Image.from_array(logo)), fh4.template())


def factory_colours(spec: Spec) -> list[paint.ForzaColour]:
    """The colour Hot Pursuit shows the car in, then the factory colours of its Forza sister (Spec.paints_of): none is made up, and none is
    from Hot Pursuit's "custom colour". Of a two-tone car (Spec.second) the first is plain; the sister's have the second colour."""
    media = spec.paints_of if spec.paints_of is not None else spec.cabin or spec.base
    sister = []
    for game in ("fm4", "fh1") if media else ():
        folder = REPO / "out" / "cache" / game / media
        if folder.is_dir() and (gamedb := paint.find_gamedb(folder)):
            sister = sister or paint.forza_colours(gamedb, media)
    first = []
    for rgb in spec.colours:
        near = min(sister, key=lambda c: math.dist(c.rgb, rgb), default=None)
        if near is not None and math.dist(near.rgb, rgb) < SAME_COLOUR:
            sister.remove(near)
            first.append(near)
        else:
            first.append(paint.ForzaColour(0, rgb, metallic=True, colour_class=""))
    if spec.second is not None:
        second = spec.second[1]
        first = [replace(c, striped=True) for c in first]
        sister = [
            replace(c, striped=True, stripe=second if math.dist(c.rgb, second) >= SAME_COLOUR else None) for c in sister
        ]
    return [replace(c, sequence=i) for i, c in enumerate(first + sister)]


def _cabin_folder(spec: Spec) -> Path | None:
    """The base car's extracted Forza files, for its cockpit; None when it is not wanted or not here (Hot Pursuit's cabin stays)."""
    if not spec.cabin:
        return None
    folders = (REPO / "out" / "cache" / game / spec.cabin for game in ("fm4", "fh1"))
    return next((f for f in folders if (f / "nodamage_lod0.xds").is_file()), None)


def prepare(args, spec: Spec, game: Path, base_db: Path, work: Path, log=print, *, police: bool = False):
    """(port_car.PreparedCar, the sheet its atlas is)"""
    folder = work / spec.media
    folder.mkdir(parents=True, exist_ok=True)
    car, dims, sheet = nfs_hp.read_car(
        game, folder, spec, police=police, cabin_from=_cabin_folder(spec), colours=factory_colours(spec)
    )
    points = [v.position for s in car.body for v in s.lod0_vertices]
    box = [min(p[i] for p in points) for i in range(3)], [max(p[i] for p in points) for i in range(3)]
    gamedb = car_database(base_db, spec, dims, box, car.body, folder / "gamedb.slt")
    path = game / "VEHICLES" / f"VEH_{spec.car}_MS.BIN"
    source = port_car.Source(GAME, "Hot Pursuit", str(path), path.stat().st_size, 1, "car")
    host, sound, choice, info = port_car._pick_hosts(
        args, spec.media, "FM4", folder, gamedb, [], log, car=car, dims=dims
    )
    return port_car.PreparedCar(spec.media, source, folder, car, dims, gamedb, host, sound, choice, info=info), sheet


def _pack_of(media: str) -> str:
    """The FM4 DLC pack file a car is in, "" for a car of the discs."""
    from dsfforza.build import fm4_dlc, forza_roster

    for package in fm4_dlc.packages(game="FM4"):
        for source in forza_roster.scan_dlc(package):
            if source.kind == "car" and Path(source.path).stem.lower() == media.lower():
                return source.package
    return ""


def convert(
    stream,
    entries,
    spec: Spec,
    game: Path,
    base_db: Path,
    isos: list[Path],
    work: Path,
    dsf: Path,
    log=print,
    *,
    kind=None,
):
    """(the car's three entries, its report); `kind`: a police version (police.KINDS)."""
    options = ["--dsf", str(dsf), "--out", str(work / "unused.sp"), "--car", spec.media]
    options += ["--vehicle-buffer", "--damage", "hull", "--glass-links", "--no-chase-cabin"]
    args = port_car.build_parser().parse_args(options)
    args.police = kind
    args.plain_atlas_size = ATLAS_SIZE
    prep, sheet = prepare(args, spec, game, base_db, work, log, police=kind is not None)
    plan, why = port_car.forza_sound_plan(
        args,
        stream,
        entries,
        spec.base,
        "FM4",
        prep.folder,
        base_db,
        isos,
        None,
        log,
        _pack_of(spec.base),
        info=prep.info,
    )
    if plan is not None:  # its own bank, not the base car's: both may be in the game at once
        plan.media, plan.game = spec.media, GAME.lower()
        plan.namespace = engine_sound.car_namespace(plan.game, plan.media, plan.kind)
    limits = port_car.build_limits(stream, entries, args)
    with fm.scene_atlas(prep.folder, nfs_hp.SIZE, nfs_hp.SIZE, sheet.raw):
        return port_car.build_car(
            stream,
            entries,
            prep.host,
            SPOOL,
            prep.car,
            prep.dims,
            args,
            *limits,
            log,
            gamedb=prep.gamedb,
            sound=prep.sound,
            forza_sound=plan,
            forza_sound_report=why,
            game="FM4",
            info=prep.info,
        ), prep


def images(archive: Path, spec: Spec, game: Path, isos: list[Path], backdrop, png: Path) -> dict[str, bytes]:
    from dsfforza.game import gui_assets as gui
    from dsfforza.game import nfs_logos

    emblem = nfs_hp.badge(game, spec)
    if emblem is not None:
        logo = gui.Image(*emblem.size, bytearray(emblem.tobytes()))
    else:
        ui = gui.ForzaUI.of(isos)
        logo = gui.logo_image(ui, spec.make) or gui.maker_badge(spec.make)
    stock = gui.stock_badge(spec.make.upper())  # DSF's own badge on the picture, as the other cars of the maker have
    badge = gui.badge_glyph(logo)
    plate = nfs_logos.nameplate(spec.media, spec.model) or gui.nameplate(spec.model)
    plate.kind = "plate"
    picture = gui.finish_picture(gui.render_car(archive, SPOOL), stock or badge, plate, backdrop, fh4.template(), png)
    images = {dsfcar.BADGE: dsfcar._png_bytes(badge), dsfcar.PLATE: dsfcar._png_bytes(plate), dsfcar.PICTURE: picture}
    emblem = game_emblem(game, spec)
    return images | {dsfcar.EMBLEM: emblem} if emblem is not None else images


def build(dsf: Path, out: Path, game: Path, base_db: Path, isos: list[Path], names=None, log=print) -> list[Path]:
    """The packages of the cars (all, or `names`) in `out`/packages; a car of POLICE gives two."""
    from dsfforza.formats.chnk import read_chunk, write_chunk
    from dsfforza.game import gui_assets as gui

    folder, work = out / "packages", out / "work"
    folder.mkdir(parents=True, exist_ok=True)
    backdrop = gui.vanilla_backdrop()
    made = []
    for media, spec in CARS.items():
        if names and media not in {n.lower() for n in names}:
            continue
        versions = [None] if media not in POLICE_ONLY else []
        for police in [*versions, POLICE[media]] if media in POLICE else versions:
            kind = police[0] if police else None
            here = work / ("police" if kind else "civilian") / spec.media
            shutil.rmtree(here, ignore_errors=True)
            here.mkdir(parents=True)
            lines: list[str] = []
            with dsf.open("rb") as stream:
                root = read_chunk(stream, 0)
                (clones, report), prep = convert(
                    stream, root.entries, spec, game, base_db, isos, here, dsf, lines.append, kind=kind
                )
                chunk, archive = here / "car.chnk", here / "car.sp"
                with chunk.open("wb") as handle:
                    write_chunk(handle, stream, clones, root.version)
                vsct = port_car.vsct_spec_from_dict(report.get("vsct"))
                port_car.clone_vehicle.register_clones(stream, root.entries, clones, prep.host, SPOOL, vsct=vsct)
                memo: dict = {}
                version = port_car.vehicle_spool.output_version(root.entries, memo, merged=True)
                with archive.open("wb") as handle:
                    write_chunk(handle, stream, root.entries, version, memo)
            (here / "log.txt").write_text("\n".join(lines), encoding="utf-8")
            ok, text = port_car.run_lint(archive, SPOOL, dsf, prep.host, plain_glass=port_batch.plain_glass(report))
            if not ok:
                raise ValueError(f"{spec.media}: {text}")
            category_id = car_package.POLICE_CATEGORY if kind else None
            model_id, car_sp = car_package.make_bytes(chunk, None, prep.host, dsf, category_id, vsct_override=vsct)
            garage = {"handling": report.get("handling") or {}, "vehicle_stats": report.get("vehicle_stats")}
            manifest = {
                "format": dsfcar.FORMAT,
                "format_version": dsfcar.FORMAT_VERSION,
                "key": dsfcar.key_of(GAME, spec.media, bool(kind)),
                "version": 1,
                "car": {"file": dsfcar.CAR, "sha256": "", "model_id": model_id, "host": prep.host},
                "names": {
                    "display": spec.display + (" Police" if kind else ""),
                    "make": spec.make.upper(),
                    "model": spec.model.upper(),
                    "year": spec.year,
                    "maker_group": spec.make.upper(),
                },
                "garage": dsfcar._garage_manifest_fields(garage),
                "requires": [*dsfcar.PIPELINE_REQUIRES, *dsfcar.shader_requirements(car_sp)],
                "source": {"pipeline": "dsfforza", "game": GAME, "media": spec.media, "plate_source": "text"},
                **({"police": kind} if kind else {}),
            }
            path = folder / f"{manifest['key']}{dsfcar.SUFFIX}"
            path = dsfcar.write(
                path, manifest, car_sp, images(archive, spec, game, isos, backdrop, here / "garage.png")
            )
            if problems := dsfcar.validate(path):
                raise ValueError(f"{path.name}: {problems}")
            sound = (report.get("forza_sound") or {}).get("ok")
            log(f"{path.name}: {path.stat().st_size / 1e6:.1f} MB, sound {'its own' if sound else 'the host'}")
            made.append(path)
    return made


def main(argv: list[str] | None = None) -> int:
    from dsfforza.game import game_paths

    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--game", type=Path, help="Hot Pursuit's folder (default: Steam's)")
    parser.add_argument("--db", type=Path, required=True, help="FM4's game database, with its DLC (gamedb.slt)")
    parser.add_argument("--iso", type=Path, action="append", default=[], help="FM4's discs, for the engine sounds")
    parser.add_argument("--car", action="append", help="only this one (its media name)")
    parser.add_argument("--out", type=Path, default=REPO / "out" / "build-hp")
    args = parser.parse_args(argv)
    game = game_folder(args.game)
    if game is None:
        parser.error("Hot Pursuit (2010) not found: give --game")
    build(game_paths.vanilla(game_paths.game_archive(), quiet=True), args.out, game, args.db, args.iso, args.car)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
