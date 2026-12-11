/* hexbox_core.h: the in-game hex colour box (H6, 2026-12-04), shared by the public hex box add-on (hexbox.c) and
 * other add-ons. The includer provides: logf_(fmt, ...) (log line), g_freq (QueryPerformanceFrequency),
 * <windows.h> with _WIN32_WINNT >= 0x0A00, <math.h>, <stdio.h>, <string.h>, <stdint.h>. Optional HEX_OPEN = the
 * CreateFileW to use for hex.now. Nothing here comes from the exe: the picker widget layout and the copies were found
 * by looking at the running game's data (H5). */
#ifndef SMB4_HEXBOX_CORE_H
#define SMB4_HEXBOX_CORE_H
/* ---------------------------------------------------------------- hex colour box (H6, 2026-12-04)
 * Route proven in H5: the player makes a normal pick in PICK A COLOR (middle-click a palette swatch, click in the
 * field). The picker's "Chosen Color" widget keeps the pick as linear floats (unquantised); the committed pick is
 * u32 ARGB = floor(float*255) in ~10 private-heap copies. Replacing every copy with the hex target's stored bytes
 * makes the reopened palette show it, and BACK > YES saves it exactly.
 * Only game DATA in committed MEM_PRIVATE PAGE_READWRITE memory is read/written (same rule as poke). */
#include "hexcolour.h"
#ifndef HEX_OPEN
#define HEX_OPEN CreateFileW
#endif

#define HEX_CLASS L"smb4hexbox"
#define HEX_HOTKEY_TEXT "Ctrl+Shift+H"
#define ID_HEXEDIT 101
#define ID_HEXSTATUS 102
#define HEX_MAXCAND 32
#define HEX_MAXADDR 64
#define HEX_MINCOPIES 2   /* H5: 10 copies; fewer than 2 is not a committed pick */
#define HEX_MAXCOPIES 40  /* more than this: the value is too common to be only the pick: refuse */

typedef struct {
    uint32_t u32;      /* committed value = floor(widget floats * 255) */
    int widgets;       /* widget copies holding these floats (triple-buffered UI copies) */
    int copies;        /* aligned u32 copies in the heap */
    uint64_t addr[HEX_MAXADDR];
} HexCand;

static HWND g_hexwnd, g_hexedit, g_hexstatus;
static SRWLOCK g_hexlock = SRWLOCK_INIT;
static uint8_t g_hbuf[1 << 20];       /* own read buffer, in our image: never part of the search */
static HexCand g_hc[HEX_MAXCAND];
static int g_nhc, g_hexquant;
static char g_hexmsg[400];
static ULONG_PTR g_hstk_lo, g_hstk_hi;   /* calling thread's stack: excluded */
static ULONG_PTR g_own[4][2];             /* the add-on's other threads' stacks (stale locals): excluded too */
static volatile LONG g_nown;

/* call once at the start of every add-on thread that may run hex_apply (its locals hold old pick values) */
static void hex_own_thread(void) {
    LONG i = InterlockedIncrement(&g_nown) - 1;
    if (i < 4) GetCurrentThreadStackLimits(&g_own[i][0], &g_own[i][1]);
}

static int hex_own_stack(ULONG_PTR lo, ULONG_PTR hi) {
    if (lo < g_hstk_hi && hi > g_hstk_lo) return 1;
    for (LONG i = 0; i < g_nown && i < 4; i++)
        if (lo < g_own[i][1] && hi > g_own[i][0]) return 1;
    return 0;
}

static const uint8_t HEX_WIDGET[12] = {0, 0, 0xc8, 0x42, 0, 0, 0, 0, 0, 0, 0, 0};   /* 100.0f, 8 zero bytes */

/* walk committed private RW memory; fn sees `valid` start offsets (chunks overlap by 64 bytes, never counted twice) */
typedef void (*hex_fn)(uint8_t *at, SIZE_T got, SIZE_T valid);
static void hex_walk(hex_fn fn) {
    HANDLE self = GetCurrentProcess();
    MEMORY_BASIC_INFORMATION mbi;
    uint8_t *p = NULL;
    const SIZE_T step = sizeof g_hbuf - 64;
    while (VirtualQuery(p, &mbi, sizeof mbi) == sizeof mbi) {
        uint8_t *rb = (uint8_t *)mbi.BaseAddress, *next = rb + mbi.RegionSize;
        if (mbi.State == MEM_COMMIT && mbi.Type == MEM_PRIVATE && mbi.Protect == PAGE_READWRITE &&
            !hex_own_stack((ULONG_PTR)rb, (ULONG_PTR)next)) {
            for (uint8_t *q = rb; q < next; q += step) {
                SIZE_T want = (SIZE_T)(next - q) < sizeof g_hbuf ? (SIZE_T)(next - q) : sizeof g_hbuf, got = 0;
                if (!ReadProcessMemory(self, q, g_hbuf, want, &got) || !got) continue;
                fn(q, got, q + step < next ? (got < step ? got : step) : got);
            }
        }
        if (next <= p) break;
        p = next;
    }
}

static int hex_quantised(float f) {
    float x = f * 255.0f;
    return fabsf(x - floorf(x + 0.5f)) < 0.002f;
}

static uint8_t hex_byte(float f) {
    int v = (int)floorf(f * 255.0f);
    return (uint8_t)(v < 0 ? 0 : v > 255 ? 255 : v);
}

static void hex_widget_fn(uint8_t *at, SIZE_T got, SIZE_T valid) {
    (void)at;
    for (SIZE_T i = 0; i + 28 <= got && i < valid; i += 4) {
        if (g_hbuf[i + 2] != 0xc8 || memcmp(g_hbuf + i, HEX_WIDGET, 12)) continue;
        float c[4];
        memcpy(c, g_hbuf + i + 12, 16);
        int ok = 1;
        for (int k = 0; k < 4; k++) ok &= c[k] >= 0.0f && c[k] <= 1.0f;
        if (!ok || c[3] < 0.999f) continue;   /* not a colour, or not opaque */
        if (hex_quantised(c[0]) && hex_quantised(c[1]) && hex_quantised(c[2])) { g_hexquant++; continue; }   /* swatch */
        uint32_t u = 0xFF000000u | (uint32_t)hex_byte(c[0]) << 16 | (uint32_t)hex_byte(c[1]) << 8 | hex_byte(c[2]);
        int j = 0;
        while (j < g_nhc && g_hc[j].u32 != u) j++;
        if (j == g_nhc) {
            if (g_nhc == HEX_MAXCAND) continue;
            memset(&g_hc[j], 0, sizeof g_hc[j]);
            g_hc[j].u32 = u;
            g_nhc++;
        }
        g_hc[j].widgets++;
    }
}

static void hex_copies_fn(uint8_t *at, SIZE_T got, SIZE_T valid) {
    for (SIZE_T i = 0; i + 4 <= got && i < valid; i += 4) {
        uint32_t v;
        memcpy(&v, g_hbuf + i, 4);
        if (v >> 24 != 0xFF) continue;
        for (int j = 0; j < g_nhc; j++) {
            if (g_hc[j].u32 != v) continue;
            if (g_hc[j].copies < HEX_MAXADDR) g_hc[j].addr[g_hc[j].copies] = (uint64_t)(at + i);
            g_hc[j].copies++;
        }
    }
}

/* write `to` over one u32 copy if it still holds `from` and sits in private RW heap; 1 = written */
static int hex_write(uint64_t addr, uint32_t from, uint32_t to) {
    MEMORY_BASIC_INFORMATION mbi;
    if (VirtualQuery((void *)addr, &mbi, sizeof mbi) != sizeof mbi || mbi.State != MEM_COMMIT ||
        mbi.Type != MEM_PRIVATE || mbi.Protect != PAGE_READWRITE || addr + 4 > (uint64_t)mbi.BaseAddress + mbi.RegionSize)
        return 0;
    uint32_t cur = 0;
    SIZE_T n = 0;
    if (!ReadProcessMemory(GetCurrentProcess(), (void *)addr, &cur, 4, &n) || n != 4 || cur != from) return 0;
    return WriteProcessMemory(GetCurrentProcess(), (void *)addr, &to, 4, &n) && n == 4;
}

/* one search: fills g_hc (Chosen values + their heap copies) and logs them */
static void hex_search(void) {
    GetCurrentThreadStackLimits(&g_hstk_lo, &g_hstk_hi);
    g_nhc = 0;
    g_hexquant = 0;
    LARGE_INTEGER a, b;
    QueryPerformanceCounter(&a);
    hex_walk(hex_widget_fn);
    if (g_nhc) hex_walk(hex_copies_fn);
    QueryPerformanceCounter(&b);
    logf_("HEX search: %d picker value(s), %d swatch widgets, %.2f s", g_nhc, g_hexquant,
          (double)(b.QuadPart - a.QuadPart) / (double)g_freq.QuadPart);
    for (int j = 0; j < g_nhc; j++)
        if (g_hc[j].copies)   /* values with no copies are hover leftovers: only counted */
            logf_("  pick 0x%08X (shown #%06lX): %d widget(s), %d heap copies", g_hc[j].u32, hc_display(g_hc[j].u32),
                  g_hc[j].widgets, g_hc[j].copies);
}

/* "last look": values that had heap copies at the previous search (box shown, or the last Enter) */
static uint32_t g_snap[HEX_MAXCAND];
static int g_nsnap, g_hassnap;

static void hex_take_snap(void) {
    g_nsnap = 0;
    for (int j = 0; j < g_nhc; j++)
        if (g_hc[j].copies) g_snap[g_nsnap++] = g_hc[j].u32;
    g_hassnap = 1;
}

static int hex_in_snap(uint32_t v) {
    for (int i = 0; i < g_nsnap; i++)
        if (g_snap[i] == v) return 1;
    return 0;
}

static int hex_grey(uint32_t v) {
    int r = (v >> 16) & 255, g = (v >> 8) & 255, b = v & 255;
    return r == g && g == b;
}

static void hex_look(void) {   /* box shown: remember what is there before the player's pick */
    AcquireSRWLockExclusive(&g_hexlock);
    logf_("HEX look (box shown)");
    hex_search();
    hex_take_snap();
    ReleaseSRWLockExclusive(&g_hexlock);
}

/* the whole action; result text in g_hexmsg (also logged). Returns copies replaced, or -1 (refused). */
static int hex_apply(const char *text) {
    AcquireSRWLockExclusive(&g_hexlock);
    int ret = -1;
    long rgb = hc_parse(text);
    logf_("HEX request \"%.40s\"", text);
    if (rgb < 0) {
        snprintf(g_hexmsg, sizeof g_hexmsg, "Type a colour like #1E5AA8 (6 hex digits), then press Enter.");
        goto done;
    }
    uint32_t target = hc_stored(rgb);
    long shows = hc_display(target);
    logf_("HEX #%06lX -> stored 0x%08X (shown #%06lX)", rgb, target, shows);
    hex_search();
    /* H6 in game: the UI always holds ~6 GREY values in this widget layout with 2..40 u32 copies, so "in band" alone
     * is not the pick. 1) values new since the last look (box shown / last Enter); 2) of those (or, if none is
     * new, of all in band) the non-grey ones. Exactly one left = the pick. */
    int band[HEX_MAXCAND], nb = 0, fresh[HEX_MAXCAND], nf = 0, maxc = 0, how = 0;
    for (int j = 0; j < g_nhc; j++) {
        if (g_hc[j].copies > maxc) maxc = g_hc[j].copies;
        if (g_hc[j].copies < HEX_MINCOPIES || g_hc[j].copies > HEX_MAXCOPIES) continue;
        band[nb++] = j;
        if (g_hassnap && !hex_in_snap(g_hc[j].u32)) fresh[nf++] = j;
    }
    int *set = nf ? fresh : band, ns = nf ? nf : nb, good = -1, ngood = 0;
    if (ns == 1) { good = set[0]; ngood = 1; how = nf ? 1 : 0; }
    else {
        for (int i = 0; i < ns; i++)
            if (!hex_grey(g_hc[set[i]].u32)) { good = set[i]; ngood++; }
        how = 2;
    }
    /* H10 in game: a very bright pick (0xFFFF3C00) already had 59 copies: above the band, so never "the pick". If a
     * non-grey value above the band is new since the last look, that is the player's pick: say so. */
    int common = -1;
    for (int j = 0; j < g_nhc; j++)
        if (g_hc[j].copies > HEX_MAXCOPIES && g_hassnap && !hex_in_snap(g_hc[j].u32) && !hex_grey(g_hc[j].u32))
            common = j;
    logf_("HEX in band %d, new since last look %d (%s), chosen %s", nb, nf, g_hassnap ? "have a look" : "no look yet",
          ngood == 1 ? (how == 1 ? "the new one" : how == 2 ? "the only non-grey" : "the only one") : "none");
    hex_take_snap();
    if (!g_nhc) {
        snprintf(g_hexmsg, sizeof g_hexmsg, "No colour pick found. In the team's Color Palette, middle-click a swatch, "
                 "click any colour in PICK A COLOR, then press Enter here.");
    } else if (ngood > 1) {
        snprintf(g_hexmsg, sizeof g_hexmsg, "Can't tell which colour is your pick (%d candidates). Keep this box open, "
                 "make the pick again in PICK A COLOR, then press Enter.", ngood);
    } else if (!ngood && !nb && maxc > HEX_MAXCOPIES) {
        snprintf(g_hexmsg, sizeof g_hexmsg, "Refused: the picked value is in memory %d times (too common to be only "
                 "the pick). Pick a slightly different colour and try again.", maxc);
    } else if (!ngood && common >= 0) {
        snprintf(g_hexmsg, sizeof g_hexmsg, "Your pick (#%06lX) is in game memory %d times: too common to change "
                 "safely. Keep this box open, pick a slightly different shade, then press Enter.",
                 hc_display(g_hc[common].u32), g_hc[common].copies);
    } else if (!ngood) {
        snprintf(g_hexmsg, sizeof g_hexmsg, "No pick found that is safe to change. Keep this box open, click a colour "
                 "in PICK A COLOR (it closes), then press Enter. A very bright colour (like pure orange) can be too "
                 "common in game memory: then pick a slightly different shade. Already replaced? Reopen the palette "
                 "and save.");
    } else if (target == g_hc[good].u32) {
        snprintf(g_hexmsg, sizeof g_hexmsg, "The pick already is #%06lX. Nothing to do.", shows);
        ret = 0;
    } else {
        HexCand *c = &g_hc[good];
        int n = 0, tried = c->copies < HEX_MAXADDR ? c->copies : HEX_MAXADDR;
        for (int i = 0; i < tried; i++) {
            int ok = hex_write(c->addr[i], c->u32, target);
            n += ok;
            logf_("  0x%llx %s", (unsigned long long)c->addr[i], ok ? "replaced" : "skipped (changed or not heap)");
        }
        if (n)
            snprintf(g_hexmsg, sizeof g_hexmsg, "Replaced %d of %d copies of the pick (#%06lX) with #%06lX (the game "
                     "shows #%06lX). Close and reopen the palette to check, then BACK > YES to save.", n, tried,
                     hc_display(c->u32), rgb, shows);
        else
            snprintf(g_hexmsg, sizeof g_hexmsg, "Refused: the pick's copies changed while writing. Try again.");
        ret = n ? n : -1;
    }
done:
    logf_("HEX result: %s", g_hexmsg);
    ReleaseSRWLockExclusive(&g_hexlock);
    return ret;
}

static void hex_from_window(void) {
    char text[64];
    GetWindowTextA(g_hexedit, text, sizeof text);
    SetWindowTextA(g_hexstatus, "Searching game memory...");
    UpdateWindow(g_hexstatus);
    hex_apply(text);
    SetWindowTextA(g_hexstatus, g_hexmsg);
}

static LRESULT CALLBACK hex_proc(HWND h, UINT m, WPARAM w, LPARAM l) {
    switch (m) {
    case WM_HOTKEY:
        if (IsWindowVisible(h)) { ShowWindow(h, SW_HIDE); return 0; }
        ShowWindow(h, SW_SHOWNORMAL);
        SetForegroundWindow(h);
        SetFocus(g_hexedit);
        SendMessageW(g_hexedit, EM_SETSEL, 0, -1);
        logf_("HEX box shown");
        SetWindowTextA(g_hexstatus, "Looking at game memory...");
        UpdateWindow(g_hexstatus);
        hex_look();
        SetWindowTextA(g_hexstatus, "1. Middle-click a swatch, click any colour in PICK A COLOR.\n"
                       "2. Type the hex here, press Enter.  3. Reopen the palette, BACK > YES.");
        return 0;
    case WM_COMMAND:
        if (LOWORD(w) == IDOK) { hex_from_window(); return 0; }
        if (LOWORD(w) == IDCANCEL) { ShowWindow(h, SW_HIDE); return 0; }
        break;
    case WM_APP:   /* a hex.now request finished on the worker thread */
        SetWindowTextA(g_hexstatus, g_hexmsg);
        return 0;
    case WM_CLOSE:
        ShowWindow(h, SW_HIDE);
        return 0;
    case WM_DESTROY:
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(h, m, w, l);
}

static DWORD WINAPI hex_ui(LPVOID arg) {
    HINSTANCE inst = (HINSTANCE)arg;
    hex_own_thread();
    WNDCLASSW wc = {0};
    wc.lpfnWndProc = hex_proc;
    wc.hInstance = inst;
    wc.hCursor = LoadCursorW(NULL, (LPCWSTR)IDC_ARROW);
    wc.hbrBackground = (HBRUSH)(COLOR_BTNFACE + 1);
    wc.lpszClassName = HEX_CLASS;
    if (!RegisterClassW(&wc)) { logf_("HEX box: RegisterClass failed %lu", GetLastError()); return 0; }
    HWND h = CreateWindowExW(WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_CONTROLPARENT, HEX_CLASS,
                             L"SMB4 hex colour (offline add-on)", WS_POPUP | WS_CAPTION | WS_SYSMENU, 40, 40, 440, 190,
                             NULL, NULL, inst, NULL);
    if (!h) { logf_("HEX box: CreateWindow failed %lu", GetLastError()); return 0; }
    HFONT font = (HFONT)GetStockObject(DEFAULT_GUI_FONT);
    HWND lab = CreateWindowExW(0, L"STATIC", L"Hex colour:", WS_CHILD | WS_VISIBLE, 10, 14, 70, 20, h, NULL, inst, NULL);
    g_hexedit = CreateWindowExW(WS_EX_CLIENTEDGE, L"EDIT", L"#", WS_CHILD | WS_VISIBLE | WS_TABSTOP | ES_AUTOHSCROLL,
                                82, 10, 140, 24, h, (HMENU)(INT_PTR)ID_HEXEDIT, inst, NULL);
    HWND btn = CreateWindowExW(0, L"BUTTON", L"Apply", WS_CHILD | WS_VISIBLE | WS_TABSTOP | BS_DEFPUSHBUTTON, 232, 10,
                               80, 24, h, (HMENU)(INT_PTR)IDOK, inst, NULL);
    g_hexstatus = CreateWindowExW(0, L"STATIC", L"1. Middle-click a swatch, click any colour in PICK A COLOR.\n"
                                  L"2. Type the hex here, press Enter.  3. Reopen the palette, BACK > YES.",
                                  WS_CHILD | WS_VISIBLE, 10, 44, 410, 100, h, (HMENU)(INT_PTR)ID_HEXSTATUS, inst, NULL);
    HWND kids[] = {lab, g_hexedit, btn, g_hexstatus};
    for (int i = 0; i < 4; i++) SendMessageW(kids[i], WM_SETFONT, (WPARAM)font, TRUE);
    g_hexwnd = h;
    BOOL hk = RegisterHotKey(h, 1, MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, 'H');
    logf_("HEX box ready; hotkey " HEX_HOTKEY_TEXT " %s", hk ? "on" : "NOT registered (in use?)");
    MSG msg;
    while (GetMessageW(&msg, NULL, 0, 0) > 0) {
        if (!IsDialogMessageW(h, &msg)) {
            TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
    }
    return 0;
}

/* hex.now in the working folder: same action as the box (smb4addon.py hex <RRGGBB>; offline tests) */
static void hex_file(const wchar_t *path) {
    HANDLE f = HEX_OPEN(path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    if (f == INVALID_HANDLE_VALUE) return;
    static char txt[64];
    DWORD rd = 0;
    ReadFile(f, txt, sizeof txt - 1, &rd, NULL);
    CloseHandle(f);
    DeleteFileW(path);
    txt[rd] = 0;
    hex_apply(txt);
    if (g_hexwnd) PostMessageW(g_hexwnd, WM_APP, 0, 0);
}

#endif
