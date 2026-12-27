# How could other players see your modded looks? (2026-12-26)

**What we know:** the gear rules read the team's and player's options ✅ (in offline games). If both PCs have the same looks installed, both should show them.
✅ Looks-only packs work in an online match for the player who has them (user, 2026-12-23).
**Not proven ❓:** that an opponent's options arrive unchanged on my PC. Without that, no way of sharing works.

**Ruled out by the project's rules:** touching the game's network traffic, Steam or EA services, or a runtime add-on online.
So the game can't pass a look on, and the mod manager can't know who the opponent is. Somebody always has to pick the look before the match.

| Way | What the player does | Cost | Privacy | Strangers' pictures | When it fails |
|---|---|---|---|---|---|
| **Share file** (built) | Sends one file in chat, compares the 8-character code | None | Only the two players | Only from someone you know; nobody checks them | One forgets to update; both use the same stock team |
| **Public catalog, looked up by code** | Uploads once; others type the code | Free on GitHub, but our time | Public for good; the uploader's account shows | Every upload needs a check before it goes live | Backlog of checks; takedowns hit the whole project |
| **League pack** (one file for all teams) | Each owner sends a file to one person; all install the pack | None | The league only | The league's organiser checks | Someone has an older pack; the organiser stops |
| **Small free host** | Presses "send" and "get" | Free tier, then money; an account to run | We would hold IP addresses and uploads | We are responsible: reports, removal, abuse | Host closes or is flooded; downtime on match day |
| **Peer to peer outside the game** | Both open the tool and connect | None, or a relay server | Each sees the other's IP address | From anyone who connects | Routers block it; both must be online first |

**Trademarks:** a club's or maker's logo in a private file is the players' own matter. In a public catalog or on a host we would be the ones
spreading it. **EA terms** ([terms.md](../terms.md)): no permission exists for any mod, looks included. EA's policy names putting its content on file
sharing sites. Our files hold no game files, but a public place is more visible, and the risk stays with each player's account.

## Recommendation
**Keep the share file, and use it for leagues, too:** everybody's files in the league's chat, codes in the match post. No server, no checking of strangers' pictures, nothing to
pay. Look at a catalog only if the test below works and people ask for it.

## Test for two people (friendly match, not ranked)
1. Both: same game build and mod manager version, no add-on. Each picks a **custom** team, not the same one.
2. A gives the team's elbow guards a loud colour (green) and one player another (pink), exports, sends the file. B adds it, enables it, applies. Both run
   `look code <team>`: the codes must be the same.
3. Control, offline: both look at A's team on their own PC, if B has that team. B normally does not, so B sees no change yet.
4. Friendly match, A bats first. Both take a screenshot of the same batter: a team-mate (green) and the one player (pink).
5. **Green and pink on both:** options arrive unchanged; proven. **Green but no pink on B:** team options arrive, player options do not.
   **Nothing on B:** the options change on the way, or the opponent's team is drawn another way.
6. Swap: B exports, A installs, one more inning. Then A's away uniform with a hidden change, to see that per-uniform gear arrives.
7. Note game build, mode, both codes. Afterwards both `restore`, or turn the looks off.
