/* SMB4 hex colour box: an OFFLINE-ONLY add-on for Super Mega Baseball 4, loaded as a proxy version.dll.
 *
 * What it does, and nothing else:
 *   1. Proxy: exports the 17 version.dll functions; each jumps to the real System32\version.dll.
 *   2. Hex colour box: Ctrl+Shift+H opens a small window over the game. Make a normal pick in the team's
 *      PICK A COLOR screen, type a hex colour (#1E5AA8) and press Enter: the box replaces that pick in the game's
 *      memory (data only), so saving the team stores exactly that colour.
 *   3. A short log in <game exe folder>\smb4hexbox\hexbox.txt (what it found and replaced).
 *
 * It never changes the game's files or code, reads nothing from the exe, hooks nothing.
 * OFFLINE ONLY: delete version.dll (and the smb4hexbox folder) before any online or ranked play.
 * Build: python -I tools/hexbox.py build   (zig cc, x86_64-windows-gnu)
 */
#define WIN32_LEAN_AND_MEAN
#define _WIN32_WINNT 0x0A00   /* GetCurrentThreadStackLimits */
#include <windows.h>
#include <math.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define HEXBOX_VERSION "1.0.0"

/* ---------------------------------------------------------------- proxy */
#define VERSION_FUNCS(X) \
    X(GetFileVersionInfoA) X(GetFileVersionInfoByHandle) X(GetFileVersionInfoExA) X(GetFileVersionInfoExW) \
    X(GetFileVersionInfoSizeA) X(GetFileVersionInfoSizeExA) X(GetFileVersionInfoSizeExW) X(GetFileVersionInfoSizeW) \
    X(GetFileVersionInfoW) X(VerFindFileA) X(VerFindFileW) X(VerInstallFileA) X(VerInstallFileW) \
    X(VerLanguageNameA) X(VerLanguageNameW) X(VerQueryValueA) X(VerQueryValueW)

#define DECL_PTR(n) void *p_##n;
VERSION_FUNCS(DECL_PTR)

/* each stub_X: jmp [p_X]; the .def file exports X = stub_X */
#define STUB(n) ".globl stub_" #n "\nstub_" #n ":\n  jmp *p_" #n "(%rip)\n"
__asm__(".text\n" VERSION_FUNCS(STUB));

static HMODULE g_real;

static void load_real(void) {
    wchar_t sys[MAX_PATH], path[MAX_PATH];
    UINT n = GetSystemDirectoryW(sys, MAX_PATH);
    if (!n || n > MAX_PATH - 20) return;
    swprintf(path, MAX_PATH, L"%ls\\version.dll", sys);
    g_real = LoadLibraryW(path);
    if (!g_real) return;
#define RESOLVE(n) p_##n = (void *)GetProcAddress(g_real, #n);
    VERSION_FUNCS(RESOLVE)
}

/* ---------------------------------------------------------------- log */
static HANDLE g_log = INVALID_HANDLE_VALUE;
static SRWLOCK g_lock = SRWLOCK_INIT;
static LARGE_INTEGER g_t0, g_freq;
static wchar_t g_dir[MAX_PATH];
static volatile LONG g_stop;

static void logf_(const char *fmt, ...) {
    if (g_log == INVALID_HANDLE_VALUE) return;
    char buf[1200];
    LARGE_INTEGER now;
    QueryPerformanceCounter(&now);
    int k = snprintf(buf, sizeof buf, "%9.3f ", (double)(now.QuadPart - g_t0.QuadPart) / (double)g_freq.QuadPart);
    va_list ap;
    va_start(ap, fmt);
    int m = vsnprintf(buf + k, sizeof buf - k - 2, fmt, ap);
    va_end(ap);
    if (m < 0) m = 0;
    if (m > (int)(sizeof buf - k - 3)) m = (int)(sizeof buf - k - 3);
    k += m;
    buf[k++] = '\r';
    buf[k++] = '\n';
    DWORD w;
    AcquireSRWLockExclusive(&g_lock);
    WriteFile(g_log, buf, (DWORD)k, &w, NULL);
    ReleaseSRWLockExclusive(&g_lock);
}

/* ---------------------------------------------------------------- the box */
#include "hexbox_core.h"

/* hex.now in the working folder: same action as the box (tools/hexbox.py hex RRGGBB; offline tests) */
static DWORD WINAPI worker(LPVOID arg) {
    (void)arg;
    hex_own_thread();
    wchar_t hexp[MAX_PATH];
    swprintf(hexp, MAX_PATH, L"%ls\\hex.now", g_dir);
    while (!g_stop) {
        Sleep(500);
        if (GetFileAttributesW(hexp) != INVALID_FILE_ATTRIBUTES) hex_file(hexp);
    }
    return 0;
}

/* ---------------------------------------------------------------- entry */
static void start(HINSTANCE inst) {
    QueryPerformanceFrequency(&g_freq);
    QueryPerformanceCounter(&g_t0);
    /* working folder = <exe folder>\smb4hexbox */
    if (!GetEnvironmentVariableW(L"SMB4HEXBOX_DIR", g_dir, MAX_PATH)) {   /* override: offline tests */
        DWORD n = GetModuleFileNameW(NULL, g_dir, MAX_PATH);
        wchar_t *slash = wcsrchr(g_dir, L'\\');
        if (!n || n >= MAX_PATH - 12 || !slash) return;
        wcscpy(slash + 1, L"smb4hexbox");
    }
    CreateDirectoryW(g_dir, NULL);
    wchar_t path[MAX_PATH];
    swprintf(path, MAX_PATH, L"%ls\\hexbox.txt", g_dir);
    g_log = CreateFileW(path, GENERIC_WRITE, FILE_SHARE_READ, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    logf_("SMB4 hex colour box %s loaded (offline only); real version.dll %s", HEXBOX_VERSION, g_real ? "ok" : "MISSING");
    CloseHandle(CreateThread(NULL, 0, worker, NULL, 0, NULL));
    CloseHandle(CreateThread(NULL, 0, hex_ui, inst, 0, NULL));
}

BOOL WINAPI DllMain(HINSTANCE h, DWORD reason, LPVOID reserved) {
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(h);
        load_real();
        start(h);
    } else if (reason == DLL_PROCESS_DETACH) {
        g_stop = 1;
        if (reserved) logf_("game closed");
        else if (g_hexwnd) PostMessageW(g_hexwnd, WM_CLOSE, 0, 0);
    }
    return TRUE;
}
