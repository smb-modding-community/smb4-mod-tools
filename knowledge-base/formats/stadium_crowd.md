# Park crowd (`StadiumNNExtras.agx`)

Library: `tools/smb4/crowd.py` (`Crowd`, `edit`, `read_seats`); smb4mm op `crowd`
([../../mod-manager/mod_json_reference.md](../../mod-manager/mod_json_reference.md)). Facts from Motor Yard (Stadium05), build 17068112,
2026-12-03. Status: ✅ in game 2026-12-03 (placing fans with the `crowd` op in a custom park's new stands, with and
without the rest of the park's crowd: fans sit in the new rows, none float, no crash).

## Where the crowd lives 🔬
- Not in the stand meshes (`StandSeating*` strips are empty seats). Every park 00-23 has
  `assets/scenes/baseball/StadiumNN/export/StadiumNNExtras.agx` in its own archive `StadiumNN` (~20-22 MB; also
  animation clips, 31 cameras). The level `.plv` files hold no crowd data.
- `BaseballCrowdStadium` (1 object): `mSeats` = PArray<Seat>, `mLightCullVolumes` = PArray<LightCullVolume>.

## `Seat`, 100 bytes (Motor Yard: 14,467) 🔬
| Offset | Member | Meaning |
|---|---|---|
| 0 | `mPosition` Vector3 (16 B, w = 0) | game frame: metres, z up, home plate = origin, 0° = RF line (same as park meshes/physics) |
| 16 | `mFacingDirection` Vector3 (16 B) | flat unit vector (z = 0) pointing **away** from the field (the seat's back) |
| 32 | `mLocalWorld` Matrix4 (64 B) | all zero in the file (filled at run time ❓) |
| 96 | `mLightCullVolumeIndex` u32 | index of an 8 m cube that contains the seat |

- Position = the row's **tread height** (Motor Yard z steps 0.5 + 0.444·k, the riser), ~0.43 m behind the tread's
  front edge; the seat pan (+0.26 m) spans 0.24-0.74 m further back. Seats are 0.673 m apart along a row.
- Seat order is not grouped by volume or section.

## `LightCullVolume`, 32 bytes (Motor Yard: 417) 🔬
- `mBoundsMin`, `mBoundsMax` (Vector3, 16 B each). All are 8 × 8 × 8 m cubes on one grid (Motor Yard origin
  -59.84, -60.3, -0.5); 1-74 seats each; every seat lies inside its own cube. Purpose ❓ (name: light culling).

## More seats 🔬 (2026-12-04, offline only)
- `crowd.grow(b, seats=N, cubes=M)`: appends parked Seat slots + parking-cube volumes, updates the owner counts
  (BaseballCrowdStadium m_count u32 at packed bytes 0 / 5 + the pointer fixups' element counts). Motor Yard
  14,467 -> 34,467 seats proven offline; the game's own largest park has 19,980 (Battery Bay). smb4mm: crowd op
  `"capacity": N`. ❓ in game.
- The same `StadiumNNExtras.agx` holds the park's 31 cinematic cameras (check 2 of that page; `smb4/parkcams.py`).

## Editing (smb4mm `crowd` op) 🔬
- Counts never change (cluster stays the same size): removed seats are **parked** at z = -500 m (one parking cube),
  added seats take parked slots. Max seats = the park's own count (Motor Yard 14,467).
- Cubes are rebuilt after every edit: 8 m cells of the seats in use, on the grid origin (1 m steps) needing the
  fewest cubes (Motor Yard's own seats: 371 ≤ 417); unused cubes = the parking cube.
- Seat spots for a Blender park: `tools/blender/park_blockout.py` writes `<blend>_seats.json` (x, y, z, back_x,
  back_y, stand) along every seat strip with the rule above (a test blockout: 10,990 seats; exact on the exported
  treads).
- In game ✅ (2026-12-03, Exhibition, Day/Fair): every placed seat showed a fan (3,221 in the new rows looked
  full); fans mostly home colours with some away; parked seats invisible; no crash or slowdown seen.
- Open ❓: does attendance thin the crowd in other modes (franchise)? does home/away colouring depend on seat order?
