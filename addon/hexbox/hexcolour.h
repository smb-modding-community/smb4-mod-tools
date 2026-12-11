/* hexcolour.h: sRGB hex <-> the game's stored colour bytes (H1/H2, 2026-12-03).
 * The save and the committed pick hold LINEAR bytes (u32 ARGB); the UI shows the sRGB encode of them.
 * Mirror in Python: tools/smb4/hexcolour.py (tests/run.py compares all 256 values). */
#ifndef SMB4_HEXCOLOUR_H
#define SMB4_HEXCOLOUR_H
#include <math.h>
#include <stdint.h>

static double hc_dec(double s) { return s <= 0.04045 ? s / 12.92 : pow((s + 0.055) / 1.055, 2.4); }
static double hc_enc(double l) { return l <= 0.0031308 ? l * 12.92 : 1.055 * pow(l, 1.0 / 2.4) - 0.055; }

/* sRGB byte the game shows for a stored linear byte */
static int hc_shown(int lin) {
    int v = (int)floor(hc_enc(lin / 255.0) * 255.0 + 0.5);
    return v < 0 ? 0 : v > 255 ? 255 : v;
}

/* linear byte to store for a wanted sRGB byte: floor or ceil of the exact value, whichever the game shows
 * closer to the wanted value (ties: the lower one) */
static int hc_linear(int srgb) {
    double x = hc_dec(srgb / 255.0) * 255.0;
    int f = (int)floor(x);
    if (f >= 255) return 255;
    double df = fabs(hc_enc(f / 255.0) * 255.0 - srgb), dc = fabs(hc_enc((f + 1) / 255.0) * 255.0 - srgb);
    return dc < df ? f + 1 : f;
}

/* "#1E5AA8", "1e5aa8", "0x1E5AA8", "#F00" -> 0xRRGGBB; -1 if not a colour */
static long hc_parse(const char *s) {
    while (*s == ' ' || *s == '\t') s++;
    if (*s == '#') s++;
    else if (s[0] == '0' && (s[1] == 'x' || s[1] == 'X')) s += 2;
    char d[6];
    int n = 0;
    for (; *s && *s != ' ' && *s != '\t' && *s != '\r' && *s != '\n'; s++) {
        char c = *s;
        if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F')) || n == 6) return -1;
        d[n++] = c;
    }
    while (*s == ' ' || *s == '\t' || *s == '\r' || *s == '\n') s++;
    if (*s || (n != 6 && n != 3)) return -1;
    long v = 0;
    for (int i = 0; i < 6; i++) {
        char c = n == 3 ? d[i / 2] : d[i];
        v = v * 16 + (c <= '9' ? c - '0' : (c | 32) - 'a' + 10);
    }
    return v;
}

/* 0xRRGGBB (sRGB) -> u32 ARGB as the game stores it (alpha FF, linear bytes) */
static uint32_t hc_stored(long rgb) {
    return 0xFF000000u | (uint32_t)hc_linear((int)(rgb >> 16) & 255) << 16 |
           (uint32_t)hc_linear((int)(rgb >> 8) & 255) << 8 | (uint32_t)hc_linear((int)rgb & 255);
}

/* stored u32 ARGB -> 0xRRGGBB the game shows */
static long hc_display(uint32_t argb) {
    return (long)hc_shown((argb >> 16) & 255) << 16 | (long)hc_shown((argb >> 8) & 255) << 8 | hc_shown(argb & 255);
}
#endif
