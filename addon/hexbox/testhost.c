/* Offline test host for the SMB4 hex colour box (no game involved). Run from a folder that holds our version.dll,
 * with SMB4HEXBOX_DIR set to an empty temp folder. It imports version.dll like the game does, prints the hex->stored
 * tables, plants a picker "Chosen Color" widget + 10 u32 copies of its committed value + decoys (a swatch, an
 * unaligned look-alike, grey UI values), then drives the box (WM_HOTKEY / edit text / IDOK) and hex.now.
 * tests/run.py checks the output and the log. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "hexcolour.h"

static void status(HWND st, const char *tag) {
    char b[400];
    GetWindowTextA(st, b, sizeof b);
    printf("%s %s\n", tag, b);
}

static void widget(uint8_t *m, float r, float g, float b) {
    volatile uint32_t *u = (volatile uint32_t *)m;
    u[0] = 0x47; u[1] = 0x42c80000; u[2] = 0; u[3] = 0;   /* .., 100.0f, 8 zero bytes */
    volatile float *f = (volatile float *)(m + 16);
    f[0] = r; f[1] = g; f[2] = b; f[3] = 1.0f;
}

static void hexbox(const wchar_t *dir) {
    printf("lin");
    for (int c = 0; c < 256; c++) printf(" %d", hc_linear(c));
    printf("\nshown");
    for (int c = 0; c < 256; c++) printf(" %d", hc_shown(c));
    printf("\n");
    uint8_t *m = (uint8_t *)VirtualAlloc(NULL, 1 << 16, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    widget(m + 0x100, 0.40812f, 0.10655f, 0.88781f);   /* H5 pick -> committed 0xFF681BE2 */
    widget(m + 0x200, 0.40812f, 0.10655f, 0.88781f);   /* its triple-buffered UI copy */
    widget(m + 0x300, 0.2f, 0.3f, 0.6f);               /* stale hover, never committed (0 copies) */
    widget(m + 0x400, 12 / 255.0f, 58 / 255.0f, 0);    /* a swatch (quantised): ignored */
    volatile uint32_t *u = (volatile uint32_t *)m;
    for (int i = 0; i < 10; i++) u[(0x1000 + i * 0x40) / 4] = 0xFF681BE2;   /* the committed pick's copies */
    for (int i = 0; i < 5; i++) u[(0x3000 + i * 0x40) / 4] = 0xFF0C3A00;    /* the swatch's copies */
    volatile uint8_t *odd = m + 0x5001;                                       /* unaligned look-alike */
    odd[0] = 0xE2; odd[1] = 0x1B; odd[2] = 0x68; odd[3] = 0xFF;
    /* H6 in game: grey UI widgets that are always there, with 2..40 copies (0xFF7F7F7F x18, 0xFF111111 x9) */
    widget(m + 0x500, 0.5f, 0.5f, 0.5f);
    widget(m + 0x600, 0.0667f, 0.0667f, 0.0667f);
    for (int i = 0; i < 18; i++) u[(0x6000 + i * 0x40) / 4] = 0xFF7F7F7F;
    for (int i = 0; i < 9; i++) u[(0x7000 + i * 0x40) / 4] = 0xFF111111;

    HWND hw = NULL;
    for (int i = 0; i < 60 && !(hw = FindWindowW(L"smb4hexbox", NULL)); i++) Sleep(50);
    printf("hexbox %s\n", hw ? "found" : "missing");
    if (!hw) return;
    SendMessageW(hw, WM_HOTKEY, 1, 0);
    printf("hexvisible %d", IsWindowVisible(hw));
    SendMessageW(hw, WM_HOTKEY, 1, 0);   /* the hotkey toggles: hide again (keep the test off the screen) */
    printf(" %d\n", IsWindowVisible(hw));
    HWND ed = GetDlgItem(hw, 101), st = GetDlgItem(hw, 102);
    SetWindowTextA(ed, "#12345G");
    SendMessageW(hw, WM_COMMAND, IDOK, 0);
    status(st, "status1");

    wchar_t p[MAX_PATH];
    swprintf(p, MAX_PATH, L"%ls\\hex.now", dir);
    HANDLE f = CreateFileW(p, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, 0, NULL);
    DWORD w;
    WriteFile(f, "#1E5AA8", 7, &w, NULL);
    CloseHandle(f);
    for (int i = 0; i < 100 && GetFileAttributesW(p) != INVALID_FILE_ATTRIBUTES; i++) Sleep(50);
    Sleep(300);
    status(st, "status2");
    int hits = 0, sw = 0;
    for (int i = 0; i < 10; i++) hits += u[(0x1000 + i * 0x40) / 4] == 0xFF031A64;
    for (int i = 0; i < 5; i++) sw += u[(0x3000 + i * 0x40) / 4] == 0xFF0C3A00;
    printf("hexcopies %d swatch %d unaligned %d\n", hits, sw, odd[0] == 0xE2 && odd[3] == 0xFF);

    SetWindowTextA(ed, "1e5aa8");   /* again: the pick is gone now -> refused, nothing written */
    SendMessageW(hw, WM_COMMAND, IDOK, 0);
    status(st, "status3");

    /* a GREY pick made while the box is open: new since the last look -> chosen although grey */
    widget(m + 0x100, 0.3f, 0.3f, 0.3f);   /* Chosen Color now = the new pick -> 0xFF4C4C4C */
    for (int i = 0; i < 7; i++) u[(0x8000 + i * 0x40) / 4] = 0xFF4C4C4C;
    SetWindowTextA(ed, "#C8102E");
    SendMessageW(hw, WM_COMMAND, IDOK, 0);
    status(st, "status4");
    int g4 = 0, grey = 0;
    for (int i = 0; i < 7; i++) g4 += u[(0x8000 + i * 0x40) / 4] == 0xFF930107;
    for (int i = 0; i < 18; i++) grey += u[(0x6000 + i * 0x40) / 4] == 0xFF7F7F7F;
    for (int i = 0; i < 9; i++) grey += u[(0x7000 + i * 0x40) / 4] == 0xFF111111;
    printf("greypick %d greys %d\n", g4, grey);

    /* H10 in game: a very bright pick that the game already holds 59 times (above the band) -> refused, named */
    widget(m + 0x100, 1.0f, 0.2357f, 0.0f);   /* Chosen Color = 0xFFFF3C00 */
    for (int i = 0; i < 59; i++) u[(0x9000 + i * 0x40) / 4] = 0xFFFF3C00;
    SetWindowTextA(ed, "#C8102E");
    SendMessageW(hw, WM_COMMAND, IDOK, 0);
    status(st, "status5");
    int c5 = 0;
    for (int i = 0; i < 59; i++) c5 += u[(0x9000 + i * 0x40) / 4] == 0xFFFF3C00;
    printf("common %d\n", c5);
}

int main(void) {
    wchar_t dir[MAX_PATH];
    GetEnvironmentVariableW(L"SMB4HEXBOX_DIR", dir, MAX_PATH);
    DWORD h = 0;
    DWORD n = GetFileVersionInfoSizeA("C:\\Windows\\System32\\kernel32.dll", &h);   /* through the proxy */
    printf("versize %lu\n", n);
    hexbox(dir);
    printf("done\n");
    return 0;
}
