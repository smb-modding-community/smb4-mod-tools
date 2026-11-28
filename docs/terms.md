# EA terms and SMB4 modding (F1, checked 2026-11-27) — not legal advice

SMB4 is published by EA Sports, so EA's terms apply. Sources: EA User Agreement (https://www.ea.com/legal/user-agreement,
"Last Updated: May 14, 2026") and EA's content policy (https://help.ea.com/en/articles/security-and-rules/ea-content-policy/,
read via search excerpts; the page itself timed out).

## What the terms say
- **No SMB4 mod guidelines exist** (none found). EA's content policy: in general EA doesn't allow modifications;
  it publishes mod guidelines for certain games only (e.g. The Sims 4, Plants vs. Zombies, C&C Remastered).
  It also names "data mining" assets and putting EA content on file-sharing sites as not allowed.
- **User Agreement §2 (license):** no accessing, copying, modifying or distributing EA content, and no reverse
  engineering or extracting data, "unless expressly authorized by EA or permitted by law".
- **§7.C (anti-cheat):** an "Unauthorized Third-Party Program" includes an add-on/mod that lets users modify the game in
  ways not expressly authorized, or that mines information from it. For online-capable games, EA's monitoring runs from
  launch to exit and may collect game files that were modified. §7.A: tampering with technical protections ends the license.
- **Consequences (§6, §8):** warning, suspension, device ban, or account termination, without refunds.
- **Offline:** no offline exception. Monitoring is tied to *online-capable* games, and SMB4 is one: it connects to EA
  on its own at the title screen ("ONLINE"), even when you only play offline modes. Offline play data is also uploaded
  when the device reconnects (§9).

## What this means for the project
1. **Risk sits with the player's EA account,** mostly when modded files are present while the game is connected.
   "Offline modes only" lowers cheating risk but doesn't make modified files invisible. Safest practice for anyone
   using mods: play modded with the game **disconnected** (Steam offline mode or no network), and `smb4mm restore`
   before connecting. → E1 warning text and F5 guide.
2. **No permission exists to publish tools or mods.** Many EA games have unofficial cosmetic mods on Nexus, but that is
   tolerance, not authorization; EA could ask for takedowns. EA has a "request permission for EA content" route.
3. **Our design already minimizes exposure:** no game files in the repo or in mods (D2 lint, F2 check), mods built from
   the player's own install, non-commercial, cosmetic/offline focus, exe never modified, Denuvo untouched.
4. **Keep private:** the runtime add-on (it is literally an "add-on" that reads game memory) and the exe class map.
5. **Interoperability exceptions** ("permitted by law": e.g. EU Software Directive art. 6, US DMCA §1201(f)) may
   cover some reverse engineering for interoperability; whether they cover this project is a question for a lawyer.

## Decisions for the user (before E2, not before F2-F5)
- ~~Release publicly as-is, ask EA first, or keep private~~ **Decided 2026-11-28: release as-is** (free,
  non-commercial, no game files, clear notice), MIT, as a new public GitHub repo built from `dist/public`, author
  "JustAShooterGame and other SMB4 modding project contributors". Runtime add-on stays private.
- ~~Whether in-game tests should run disconnected~~ **Decided 2026-11-27: tests keep running online** (user, with
  these findings in view). Still never enter online modes with mods installed; restore after every test.
