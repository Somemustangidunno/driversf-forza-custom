"""The two custom Gallardos (LP 560-4 and LP 550-2 Valentino Balboni) as car packages: DSF's own LP 560-4 cloned with resource IDs of
its own, no front plate, handling fitted with the Forza LP 570-4's data set to each car's figures, and on the Balboni a white centre
stripe and colours of its own. The engine sound stays the vanilla car's.

    uv run python -m dsfforza.custom.gallardo --out out/build-custom      # needs the FH1 disc's gamedb, like every handling fit
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import shutil
from pathlib import Path

from dsfforza.build import (
    car_package,
    clone_vehicle,
    dsfcar,
    handling,
    handling_dsf,
    handling_sim,
    port_batch,
    port_car,
)
from dsfforza.build.port_car import uid_prefix
from dsfforza.convert import dsf_materials, police
from dsfforza.custom import police_gallardo, stripe
from dsfforza.custom.pools import POLICE
from dsfforza.formats.chnk import child, find, read_chunk, write_chunk
from dsfforza.formats.vo3d import VO3D
from dsfforza.game import gui_assets, nfs_logos

SOURCE = 212  # DSF's own LP 560-4
BASE_MEDIA = (
    "LAM_GallardoLP570_11"  # FH1's Superleggera: the same V10 and chassis family, its data set to each car's figures
)
HOLDER_ROOM = 0.04  # m
CARS = {
    "LAM_GallardoLP5604_08": {
        "spool": 926,
        "year": 2008,
        "model": "GALLARDO LP 560-4",
        "display": "Lamborghini Gallardo LP 560-4 (2008)",
        "handling": {"kw": 412.0, "mass": 1560.0, "drive": "AWD", "mph": 210.0, "grip": 1.0},
        # its records in Hot Pursuit, as the Balboni's
        "colours": [
            ((235, 235, 235), True, None),  # the one the game shows it in
            ((52, 93, 151), True, None),
            ((108, 111, 114), True, None),
            ((234, 234, 226), True, None),
            ((207, 129, 0), True, None),
            ((9, 9, 9), True, None),
            ((235, 171, 2), True, None),
        ],
    },
    "LAM_GallardoLP5502VB_09": {
        "spool": 927,
        "year": 2009,
        "model": "GALLARDO LP 550-2 VALENTINO BALBONI",
        "display": "Lamborghini Gallardo LP 550-2 Valentino Balboni (2009)",
        "handling": {"kw": 404.0, "mass": 1540.0, "drive": "RWD", "mph": 207.0, "grip": 1.03},
        # Its own colours for the vanilla six: (paint, metallic, the stripe's narrow band). The paints are the car's records in Need for
        # Speed: Hot Pursuit (game/nfs_paints.py), and the purple the user asked for. The bands were measured in the user's video of the
        # car in that game (2026-12-27; the band against the white beside it, in the same light).
        "colours": [
            ((235, 171, 2), True, (211, 192, 173)),  # Yellow Midas, the one the game shows it in
            ((142, 176, 51), True, (219, 204, 191)),  # Verde Ithaca
            ((45, 66, 136), True, (205, 180, 161)),  # Blu Caelum
            ((9, 9, 9), True, (243, 238, 237)),  # Nero Noctis
            ((127, 131, 134), True, (214, 210, 213)),  # Grigio Thalasso
            ((234, 234, 226), True, (202, 177, 161)),  # Balloon White
            ((207, 129, 0), True, (202, 176, 157)),  # Arancio Borealis
            ((235, 235, 235), True, (202, 177, 161)),  # Bianco Monocerus
            ((84, 30, 112), True, (205, 180, 161)),  # purple
        ],
        "stripe": True,  # the white centre stripe (stripe.py)
        "stripe_skip_z": [
            (-0.98, -0.58)
        ],  # the open vent between the roof and the engine glass (dark detail, the paint shader's)
    },
}


def fit_handling(dsf: Path, media: str, spec: dict, year: int) -> tuple[dict, dict]:
    """(VO3D params, garage bars): the vanilla car as the host, the Forza LP 570-4's data with `spec`'s power, mass, drive and speed."""
    dbs = handling_dsf.default_dbs()
    base_car = handling.load_forza(BASE_MEDIA, dbs)
    scale = spec["kw"] / base_car.peak_power[0]
    car = dataclasses.replace(
        base_car,
        media=media,
        mass=spec["mass"],
        drive=spec["drive"],
        rear_split=1.0 if spec["drive"] == "RWD" else base_car.rear_split,
        curve_nm=[t * scale for t in base_car.curve_nm],
        top_speed_mph=spec["mph"],
    )
    specs = handling_dsf.Specs(spec["mass"], spec["kw"], car.peak_torque[0], spec["drive"], year)
    real_specs = handling_dsf.specs_from_forza
    handling_dsf.specs_from_forza = lambda *_a, **_k: specs  # the car is in no gamedb: its own figures
    try:
        host = handling.load_host(dsf, SOURCE)
        fleet = handling_dsf.load_fleet()
        order, _same = handling_dsf.ranked_hosts(BASE_MEDIA)
        ranking = [SOURCE] + [i for i in order if i != SOURCE]
        ctx = handling_dsf.context(
            SOURCE, media, fleet, ranking, base=dict(host.vo3d.params), car=car, dbs=dbs, same_model=False
        )
        new, _changes = handling_dsf.build(ctx, feel="medoid")
    finally:
        handling_dsf.specs_from_forza = real_specs
    params = {**host.vo3d.params, **new}
    for pid in (368, 369):
        if pid in params:
            params[pid] *= spec["grip"]
    bars = handling_dsf.stat_bars(params, specs)
    params, _top = handling_sim.fit_top_speed(params, spec["mph"])
    return params, bars


def set_colours(stream, full, colours) -> int:
    """The car's palette: (sRGB paint, metallic, the stripe's band) each, shaded as a port's factory colours are."""
    from dsfforza.convert import paint

    rows = [
        paint.ForzaColour(i, rgb, metallic, "custom", {}, striped=band is not None, stripe=band)
        for i, (rgb, metallic, band) in enumerate(colours, 1)
    ]
    return paint.install(stream, full, rows)["installed"] if rows else 0


def remove_front_plate(stream, vehc) -> int:
    """The vanilla front plate (plates.host_plates' rule: shared-atlas material, UV0 centroid on the plate, here at the front:
    DSF +z) collapsed: its vertices moved onto their own centre, so its triangles draw nothing. Returns the vertices moved."""
    import struct

    import numpy as np

    from dsfforza.convert.dsf_common import SHARED_ATLAS_MATERIALS
    from dsfforza.convert.plates import PLATE_UV
    from dsfforza.formats import vehicle_mesh as vm

    drsp = child(child(vehc, "MDXN"), "DRSP")
    vbs, ibs, subs = {}, {}, []
    for e in drsp.children:
        if e.tag == "VXCK":
            hd = clone_vehicle.read_leaf(stream, child(e, "VXHD"))
            count, stride = struct.unpack_from("<II", hd, 8)
            data_entry = child(e, "VXDT")
            vbs[hd[:8]] = (vm.parse_vdcl(clone_vehicle.read_leaf(stream, child(e, "VDCL"))), stride, count, data_entry)
        elif e.tag == "IXCK":
            ibs[clone_vehicle.read_leaf(stream, child(e, "IXHD"))[:8]] = clone_vehicle.read_leaf(
                stream, child(e, "IXDT")
            )
        elif e.tag == "SBMC":
            d = clone_vehicle.read_leaf(stream, child(e, "SBBH"))
            subs.append(
                (
                    d[8:16],
                    d[16:24],
                    struct.unpack_from("<I", d, 0x20)[0],
                    d[0x30:0x38],
                    *struct.unpack_from("<II", d, 0x38),
                )
            )
    u0, v0, u1, v1 = PLATE_UV
    picked: dict[bytes, set] = {}
    for material, vb_uid, base, ib_uid, first, count in subs:
        if material not in SHARED_ATLAS_MATERIALS or vb_uid not in vbs or ib_uid not in ibs:
            continue
        elements, stride, _, data_entry = vbs[vb_uid]
        data = clone_vehicle.read_leaf(stream, data_entry)
        pos_e = elements[0]
        uv_e = next((x for x in elements if x.semantic == 8), None)
        if uv_e is None:
            continue
        pfmt, _ = vm.COMPONENT_TYPES[pos_e.type]
        ufmt, _ = vm.COMPONENT_TYPES[uv_e.type]
        idx = (
            np.frombuffer(ibs[ib_uid], dtype="<u2", count=count, offset=first * 2).astype(np.int64).reshape(-1, 3)
            + base
        )
        for tri in idx:
            uv = [struct.unpack_from(f"<{uv_e.components}{ufmt}", data, i * stride + uv_e.offset)[:2] for i in tri]
            cu, cv = sum(a for a, _ in uv) / 3, sum(b for _, b in uv) / 3
            if not (u0 - 0.005 < cu < u1 + 0.005 and v0 - 0.005 < cv < v1 + 0.003):
                continue
            z = (
                sum(struct.unpack_from(f"<{pos_e.components}{pfmt}", data, i * stride + pos_e.offset)[2] for i in tri)
                / 3
            )
            if z > 0:  # the front
                picked.setdefault(vb_uid, set()).update(int(i) for i in tri)
    holder = _plate_holder(vbs, ibs, subs, picked, stream)
    for vb_uid, verts in holder.items():
        picked.setdefault(vb_uid, set()).update(verts)
    moved = 0
    for vb_uid, verts in picked.items():
        elements, stride, _, data_entry = vbs[vb_uid]
        pos_e = elements[0]
        pfmt, _ = vm.COMPONENT_TYPES[pos_e.type]
        buf = bytearray(clone_vehicle.read_leaf(stream, data_entry))
        pts = np.array(
            [struct.unpack_from(f"<{pos_e.components}{pfmt}", buf, i * stride + pos_e.offset) for i in verts], float
        )
        centre = [int(round(x)) for x in pts.mean(axis=0)]
        # the crushed position too (semantic 12, absolute, f16 m): collapsed only where intact, the plate came back when damaged
        dmg = next((x for x in elements if x.semantic == 12), None)
        for i in verts:
            struct.pack_into(f"<{pos_e.components}{pfmt}", buf, i * stride + pos_e.offset, *centre)
            if dmg is not None:
                w = struct.unpack_from("<4e", buf, i * stride + dmg.offset)[3]
                struct.pack_into(
                    "<4e", buf, i * stride + dmg.offset, centre[0] / 4096, centre[1] / 4096, centre[2] / 4096, w
                )
        data_entry.payload = bytes(buf)
        moved += len(verts)
    return moved


def _plate_holder(vbs, ibs, subs, plate: dict[bytes, set], stream) -> dict[bytes, set]:
    """The board behind the plate, black with the bumper's edge through it once the plate is gone: every connected piece of mesh that lies
    wholly in the plate's own box (HOLDER_ROOM wider). {vertex buffer: its vertices}"""
    import struct

    import numpy as np

    from dsfforza.formats import vehicle_mesh as vm

    def positions(vb_uid) -> np.ndarray:
        elements, stride, count, data_entry = vbs[vb_uid]
        fmt, _ = vm.COMPONENT_TYPES[elements[0].type]
        data = clone_vehicle.read_leaf(stream, data_entry)
        return (
            np.array(
                [struct.unpack_from(f"<3{fmt}", data, i * stride + elements[0].offset) for i in range(count)], float
            )
            / 4096
        )

    if not plate:
        return {}
    places = {uid: positions(uid) for uid in {vb for _, vb, *_ in subs if vb in vbs}}
    corners = np.concatenate([places[uid][sorted(verts)] for uid, verts in plate.items()])
    low, high = corners.min(0) - HOLDER_ROOM, corners.max(0) + HOLDER_ROOM
    out: dict[bytes, set] = {}
    for _, vb_uid, base, ib_uid, first, count in subs:
        if vb_uid not in vbs or ib_uid not in ibs:
            continue
        at = places[vb_uid]
        tris = np.frombuffer(ibs[ib_uid], "<u2", count, first * 2).astype(np.int64).reshape(-1, 3) + base
        # pieces by place: a mesh's corners are doubled where its normals break
        spot = np.unique(at[np.unique(tris)].round(4), axis=0, return_inverse=True)[1].reshape(-1)
        name = dict(zip(np.unique(tris).tolist(), spot.tolist(), strict=True))
        piece = list(range(len(spot)))

        def root(i: int, piece=piece) -> int:
            while piece[i] != i:
                piece[i] = piece[piece[i]]
                i = piece[i]
            return i

        for a, b, c in tris.tolist():
            piece[root(name[a])] = root(name[b])
            piece[root(name[b])] = root(name[c])
        members: dict[int, set] = {}
        for i, n in name.items():
            members.setdefault(root(n), set()).add(i)
        for verts in members.values():
            points = at[sorted(verts)]
            if (points > low).all() and (points < high).all():
                out.setdefault(vb_uid, set()).update(verts)
    return out


def chunk(dsf: Path, media: str, spec: dict, params: dict, path: Path, *, cop: bool = False) -> dict:
    """The car's three VEHC entries written to `path`; what was done, for the log. `cop`: its police version (custom/police_gallardo.py)."""
    with dsf.open("rb") as stream:
        root = read_chunk(stream, 0)
        clones = clone_vehicle.make_clones(stream, root.entries, SOURCE, spec["spool"], None)
        clone_vehicle.renew_uids(stream, clones, uid_prefix("renew", media + ("_police" if cop else ""), spec["spool"]))
        leaf = child(find(clones[0].children or [], "NONR"), "VO3D")
        vo3d = VO3D.parse(clone_vehicle.read_leaf(stream, leaf))
        vo3d.params.update(params)
        leaf.payload = vo3d.build()
        colours = [(police.BLACK, False, None)] if cop else spec.get("colours", ())
        done = {"colours": set_colours(stream, clones[0], colours)}
        done["plate"] = sum(remove_front_plate(stream, v) for v in clones)
        if cop:
            sources = dsf_materials.plate_sources(stream, root.entries)
            if sources is None:
                raise ValueError("the shared paint texture is not in the archive: no white doors")
            prefix = uid_prefix("police", media, spec["spool"])[:4]
            done["police"] = police_gallardo.apply(stream, clones, sources["atlas"], prefix)
            notes: list[str] = []
            port_car.police_boost(stream, clones[0], notes.append, spec["handling"]["mph"], media, POLICE[media][0])
            done["boost"] = " ".join(notes).strip()
        elif spec.get("stripe"):
            sources = dsf_materials.plate_sources(stream, root.entries)
            if sources is None:
                raise ValueError("the shared paint texture is not in the archive: no stripe")
            stripe.begin(sources["atlas"])
            prefix = uid_prefix("stripe", media, spec["spool"])[:4]
            counter = [0]

            def new_uid() -> bytes:
                counter[0] += 1
                return clone_vehicle.vanilla_like_uid(prefix, counter[0])

            # each entry's own Lights material is the accent material's template, the exterior's for the interior entry (both LOD1 programs)
            own = [dsf_materials._find_lights_template(stream, child(child(v, "MDXN"), "DRSP")) for v in clones]
            accents = [(own[0], False), (own[2], True), (own[2], True)]
            done["stripe"] = [
                stripe.add_stripe(stream, v, new_uid, skip_z=spec["stripe_skip_z"], accent=a)
                for v, a in zip(clones, accents, strict=True)
            ]
        with path.open("wb") as out:
            write_chunk(out, stream, clones, root.version)
    return done


def pictures(dsf: Path, chunks: dict[str, Path], work: Path) -> dict[str, bytes]:
    """{media: picture.dds} of the cars, drawn as the ports' garage pictures are (gui_assets.build, on these cars alone)."""
    plan = [
        {"chunk": str(path), "chunk_id": CARS[m]["spool"], "spool_id": CARS[m]["spool"], "host": SOURCE}
        for m, path in chunks.items()
    ]
    manifest = work / "manifest.json"
    cars = [{"media": m, "spool_id": CARS[m]["spool"], "game": "DSF"} for m in chunks]
    manifest.write_text(json.dumps({"cars": cars}), encoding="utf-8")
    shards = port_batch.Shards(dsf, plan, work / "shards")
    try:
        gui_assets.build(
            manifest, work / "gui", names={m: CARS[m]["model"] for m in chunks}, archive=shards, jobs=1, root_limit=4000
        )
    finally:
        shards.close()
    with (work / "gui" / "gui.sp").open("rb") as stream:
        root = read_chunk(stream, 0)
        found = {m: gui_assets.find_picture(stream, root, f"dsfforza_{m.lower()}") for m in chunks}
    return {m: dds for m, dds in found.items() if dds}


def build(dsf: Path, out: Path, log=print) -> list[Path]:
    """Both cars' packages, and their police versions', in `out`/packages."""
    folder, work = out / "packages", out / "work"
    folder.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir()
    made, handled = [], {m: fit_handling(dsf, m, spec["handling"], spec["year"]) for m, spec in CARS.items()}
    for cop in (False, True):
        here = work / ("police" if cop else "civilian")
        here.mkdir()
        chunks = {}
        for media, spec in CARS.items():
            chunks[media] = here / f"{media}.chnk"
            log(f"{spec['display']}: {chunk(dsf, media, spec, handled[media][0], chunks[media], cop=cop)}")
        drawn = pictures(dsf, chunks, here)
        made += [package(dsf, folder, m, chunks[m], handled[m][1], drawn.get(m), cop=cop) for m in CARS]
    shutil.rmtree(work, ignore_errors=True)
    return made


def package(dsf: Path, folder: Path, media: str, chnk: Path, garage: dict, picture: bytes | None, *, cop: bool) -> Path:
    """One car's package written to `folder`."""
    spec = CARS[media]
    _, car_sp = car_package.make_bytes(chnk, None, SOURCE, dsf, car_package.POLICE_CATEGORY if cop else None)
    plate = nfs_logos.nameplate(media, spec["model"]) or gui_assets.nameplate(spec["model"])
    images = {dsfcar.PLATE: dsfcar._png_bytes(plate)}
    if picture:
        images[dsfcar.PICTURE] = picture
    manifest = {
        "format": dsfcar.FORMAT,
        "format_version": dsfcar.FORMAT_VERSION,
        "key": dsfcar.key_of("DSF", media, cop),
        "version": 1,
        "car": {"file": dsfcar.CAR, "sha256": "", "model_id": spec["spool"], "host": SOURCE},
        "names": {
            "display": spec["display"] + (" Police" if cop else ""),
            "make": "LAMBORGHINI",
            "model": spec["model"],
            "family": "GALLARDO",
            "year": spec["year"],
            "maker_group": "LAMBORGHINI",
        },
        "garage": {k.lower(): v for k, v in garage.items() if k.lower() in dsfcar.GARAGE_KEYS},
        "requires": [*dsfcar.PIPELINE_REQUIRES, *dsfcar.shader_requirements(car_sp)],
        "source": {"pipeline": "dsfforza", "game": "DSF", "media": media},
        **({"police": POLICE[media][0]} if cop else {}),
    }
    path = dsfcar.write(folder / f"{manifest['key']}{dsfcar.SUFFIX}", manifest, car_sp, images)
    if problems := dsfcar.validate(path):
        raise ValueError(f"{path.name}: {problems}")
    return path


def main(argv: list[str] | None = None) -> int:
    from dsfforza import REPO
    from dsfforza.game import game_paths

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dsf", type=Path, default=None, help="the vanilla dngvehicles.sp (default: the game's)")
    parser.add_argument("--out", type=Path, default=REPO / "out" / "build-custom")
    args = parser.parse_args(argv)
    build(game_paths.vanilla(args.dsf or game_paths.game_archive(), quiet=True), args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
