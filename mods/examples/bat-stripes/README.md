# Bat stripes (example mod)

Dark bands on the wooden bat and a crisper bat-hit sound. Offline play only.

- Texture: `edit` steps darken the player's own `Bat_Wood_ALB` where `masks/stripes.png` is white (the mask is the
  only file shipped). The game tints bat wood per player, so the bands show as darker stripes of that colour.
- Sound: one embedded hit layer gets a high-pass filter and +2 dB, built from the player's own sound.

Install: `smb4mm add <this folder>`, `smb4mm enable bat-stripes`, `smb4mm apply`. Remove: `smb4mm restore`.
