# Stadium lighting, skies and effects

*Contributed by AnthonyPFAVG (public branch `knowledge-base/runtime-research`, 2026-12-09); not yet checked by us.*

Windows Steam 17068112, executable 1.0.67709.0. Research through 2026-12-09.

## Paired scene and sky slots 🔬

All 24 sampled parks have a base package and A, B and C variants. Each scene variant has a matching
`StadiumNNxSky.mt`. Motor Yard (`05`) A is daytime, B night and C sunset. The game offered Day Fair,
Night Cloudy and Evening Fair in the park menu ✅. How modes choose between those presets is open.

Motor Yard sky assets contain a 1024-square BC6 HDR sky cubemap and a 512-square BC6 reflection
cubemap, both mipmapped. The main scene independently contains floodlight meshes, exposure, fog, tone
mapping and baked directional and irradiance data. Replacing sky pixels alone cannot transplant all
lighting. Six directed Motor Yard swaps passed decoded payload comparison for sky and reflections.
A Sakura Hills A to Motor Yard A trial swapped just the visible sky while preserving the destination
reflection map. All 72 sky packages parsed. No live sky-swap comparison was recorded.

To reproduce, follow index order with one raw DEFLATE decoder, identify cubemap headers and compare
each face and mip. Retain target package split points and distinguish intermediate full-flush chunks
from the final terminator. Verify decoded byte identity outside replacement payloads. For a visual
test use the same park and lighting menu slot, compare scene and reflections separately, and restore
between trials. [Archive format](archives.md) · [baked geometry lighting](stadium_visual.md)

## Grading, shaders and particles 🔬

- `Stadium05C` contains `ColorCorrection` and `Fog` records and two 32 × 32 × 32 BGRA grading LUTs
  near the end of the indexed stream. The stock LUTs include an authored grade and an identity ramp.
  The latter crosses a chunk boundary. An offline test applied the grade to both and adjusted bloom
  and fog. Endpoints, alpha, decoded differences and rollback verified offline. Live appearance is open.
- Stock asset packages contain SM 6.0 DXIL in DXBC containers. `PBR_Floodlight` in Motor Yard B has
  identified pixel, vertex and geometry shader candidates. On-disk variants cannot identify the active
  draw. A D3D12 frame capture is needed to match root signature, shader bindings, depth and placement
  relative to tone mapping and HUD before inferring that a replacement will work.
- Daytime Motor Yard has world-space fireworks and steam particles. Firework templates have
  ballistic update and velocity-aligned quads, but their salvos are event-driven. A trial modified
  both daytime copies linked to `CoolingTowerSteam.plvp` and passed package and restore checks.
  The private research does not establish continuous world-space rain. A standalone overlay rendered
  streaks in an offscreen fixture, while the workspace shader recap reports a failed in-game rain
  attempt without identifying the tested route. Keep the particle and overlay results separate.
