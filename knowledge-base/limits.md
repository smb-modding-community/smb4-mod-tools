# Limits: compiled into the exe (no data mod possible)
- ✅ 24 stadium slots (table in the exe, network range `Stadiums::COUNT`). Workaround: slot takeover + menu hot-swap.
  "More parks" = park library: mount any park into one of the 24 slots (archive swap, works from the menus).
- ✅ Fielder depth: compiled presets (`DefensivePositioning/Outfield/{Normal,Deep,Shallow}` + Auto). Keep fences at
  about 300 ft or more, or the outfielders end up behind the wall (seen 2026-11-25 at 245 ft).
- ✅ **Logo components: fixed count** (B3, 2026-11-26). The exe file holds a built-in list of the components' text
  keys (142 Mascot, 64 Prop, 233 Shape, 13 CreatorLogos, the same counts and, for Props/CreatorLogos, the same order
  as `TeamLogoComponents.agx`). Appended components show in the picker with their art (even on a new texture
  cluster), but **hovering one crashes the game** (0xc000001d, illegal instruction). Labels come from that list by
  position: vanilla 'Baloon' shows 'Balloon'.
  Route: replace existing components (e.g. the 13 CreatorLogos slots,
  reachable via saves), not add. smb4mm refuses the `logo` op unless `research_only`.
  ✅ **Replacing a picker component works** (2026-11-28): op `logo_component` puts full-colour art into an existing
  Mascot/Prop/Shape (first layer, team tint off, other layers transparent), pickable in the editor, no crash.
- 🔬 **Stats screens: columns are chosen and filled by code** (2026-11-29). Layouts only have numbered text slots
  (`knowledge-base/formats/gui_layouts.md`); data mods can rename column labels (`Stats/*Header` text keys), not add new stats.
- ❓ Editor slot counts (hairstyles, heads, jerseys) are probably compiled too; replacing existing slots is the route.
- Rules: the exe is never modified; Denuvo and DLC entitlements are never touched. Runtime add-ons are allowed offline
  only, prefer OS-level hooks.
