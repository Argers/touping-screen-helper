/* dex_launcher.c — 原生 Android_Dex 带动启动器
 * ============================================================
 * 取代原来的 PyInstaller onefile 版 dex_launcher.exe。
 * onefile 运行时会解压到 %TEMP%\_MEIxxxxxx，退出时若子进程
 * 仍占用目录中的文件句柄，就会弹出
 *   "Failed to remove temporary directory: ...\_MEIxxxxxx"
 * 本程序为原生 Win32 exe，无解压、无临时目录，弹窗从机制上消失。
 *
 * 逻辑与 dex_launcher.py 完全一致：
 *   1) IFEO 作为 Debugger 调用时，argv[1]=真实 Android_Dex.exe 路径，
 *      argv[2:]=原参数；手动双击(argv<2)时用默认安装路径。
 *   2) 守护未运行则静默启动「投屏联动守护.exe --autostart」。
 *   3) 防递归：把真实 exe 的同目录副本命名为 Android_Dex_Run.exe
 *      后启动（IFEO 只 hook 固定文件名 Android_Dex.exe）。
 *   4) 所有子进程以 DETACHED_PROCESS + bInheritHandles=FALSE 启动，
 *      完全脱离本进程，不继承任何句柄。
 *
 * 编译（MinGW-W64）：
 *   gcc -municode -O2 -s -o dex_launcher.exe dex_launcher.c -lshlwapi
 */
#define UNICODE
#define _UNICODE
#include <windows.h>
#include <shlwapi.h>
#include <tlhelp32.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <wchar.h>

#pragma comment(lib, "shlwapi.lib")

/* 中文名用 \u 转义，避免源文件编码歧义 */
#define WATCH_NAME  L"\u6295\u5c4f\u8054\u52a8\u5b88\u62a4.exe"   /* 投屏联动守护.exe */
#define ALIAS_NAME  L"Android_Dex_Run.exe"
#define DEFAULT_EXE L"D:\\Program Files\\Android_Dex_Windows\\Android_Dex.exe"
#define LOG_NAME    L"dex_launcher.log"

/* ---------- 简易日志：写到 exe 同目录，方便排错 ---------- */
static void dbg(const wchar_t *fmt, ...)
{
    wchar_t path[MAX_PATH];
    GetModuleFileNameW(NULL, path, MAX_PATH);
    PathRemoveFileSpecW(path);
    wcscat(path, L"\\");
    wcscat(path, LOG_NAME);

    FILE *f = _wfopen(path, L"a");
    if (!f) return;

    SYSTEMTIME st;
    GetLocalTime(&st);
    fwprintf(f, L"[%02d:%02d:%02d] ", st.wHour, st.wMinute, st.wSecond);

    va_list ap;
    va_start(ap, fmt);
    vfwprintf(f, fmt, ap);
    va_end(ap);

    fwprintf(f, L"\n");
    fclose(f);
}

/* ---------- 安全拼接宽字符串 ---------- */
static void wcat(wchar_t *dst, size_t cap, const wchar_t *src)
{
    size_t dl = wcsnlen(dst, cap);
    if (dl >= cap - 1) return;
    wcsncpy(dst + dl, src, cap - dl - 1);
    dst[cap - 1] = L'\0';
}

/* 用 Toolhelp32Snapshot 枚举进程名判断守护是否在运行。
   不碰 Mutex（避免与守护单实例锁竞争），不依赖 tasklist 文本，
   中文进程名用宽字符精确匹配，可靠。守护退出后自然检测不到。 */
#define WATCH_NAME L"\u6295\u5c4f\u8054\u52a8\u5b88\u62a4.exe"   /* 投屏联动守护.exe */

static BOOL watch_running(void)
{
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    if (snap == INVALID_HANDLE_VALUE) return FALSE;
    PROCESSENTRY32W pe;
    pe.dwSize = sizeof(pe);
    BOOL found = FALSE;
    if (Process32FirstW(snap, &pe)) {
        do {
            if (_wcsicmp(pe.szExeFile, WATCH_NAME) == 0) {
                found = TRUE;
                break;
            }
        } while (Process32NextW(snap, &pe));
    }
    CloseHandle(snap);
    return found;
}

/* ---------- 启动一个进程，不等待、不继承句柄 ---------- */
/* flags: 守护传 CREATE_NO_WINDOW（隐藏）；引擎传 0（正常 GUI 启动，
   与旧版 Popen 完全一致，避免 DETACHED 让 Flutter 引擎秒退） */
static BOOL spawn(const wchar_t *exe, const wchar_t *args, const wchar_t *cwd, DWORD flags)
{
    wchar_t cmd[8192];
    cmd[0] = L'\0';
    wcscat(cmd, L"\"");
    wcat(cmd, 8192, exe);
    wcscat(cmd, L"\"");
    if (args && args[0]) {
        wcscat(cmd, L" ");
        wcat(cmd, 8192, args);
    }

    STARTUPINFOW si;
    PROCESS_INFORMATION pi;
    ZeroMemory(&si, sizeof(si));
    si.cb = sizeof(si);
    ZeroMemory(&pi, sizeof(pi));

    BOOL ok = CreateProcessW(
        NULL,                                   /* lpApplicationName: 从命令行解析 */
        cmd,                                    /* lpCommandLine（可写缓冲） */
        NULL, NULL,                             /* 默认安全属性 */
        FALSE,                                  /* bInheritHandles = FALSE：关键 */
        flags,                                  /* 由调用方决定：守护隐藏 / 引擎正常 */
        NULL,                                   /* 继承环境变量 */
        cwd,                                    /* 工作目录 */
        &si, &pi);

    if (ok) {
        /* 立即关闭句柄，绝不 WaitForSingleObject —— 子进程完全独立 */
        CloseHandle(pi.hThread);
        CloseHandle(pi.hProcess);
    } else {
        dbg(L"CreateProcessW FAILED err=%lu cmd=%s", GetLastError(), cmd);
    }
    return ok;
}

int wmain(int argc, wchar_t **argv)
{
    /* 自身所在目录 = BASE（IFEO 指向工作区，故 BASE=工作区，
       守护与 tools\adb.exe 都在那里，路径关系与 Python 版一致） */
    wchar_t self[MAX_PATH];
    GetModuleFileNameW(NULL, self, MAX_PATH);
    wchar_t base[MAX_PATH];
    wcsncpy(base, self, MAX_PATH);
    base[MAX_PATH - 1] = L'\0';
    PathRemoveFileSpecW(base);

    const wchar_t *real = (argc >= 2) ? argv[1] : DEFAULT_EXE;
    dbg(L"=== launch start, argc=%d, real=%s", argc, real);

    /* ---- 1) 启动守护（未运行时） ----
       用守护的窗口类判断，不用 Mutex——避免与守护自身单实例锁竞争，
       也不会把“卡在解压阶段、还没有窗口的僵尸进程”误判为已在运行。
       spawn 后等待窗口真正出现（最多约 10 秒），确保紧接着的下一次
       启动能识别到守护已运行，不再重复拉起。 */
    if (!watch_running()) {
        wchar_t watch[MAX_PATH];
        watch[0] = L'\0';
        wcat(watch, MAX_PATH, base);
        wcscat(watch, L"\\");
        wcat(watch, MAX_PATH, WATCH_NAME);
        if (PathFileExistsW(watch)) {
            spawn(watch, L"--autostart", base, CREATE_NO_WINDOW);
            dbg(L"watch spawn requested: %s", watch);
            for (int i = 0; i < 50 && !watch_running(); ++i) {
                Sleep(200);
            }
            dbg(L"watch window ready=%d", (int)watch_running());
        } else {
            dbg(L"watch NOT found: %s", watch);
        }
    } else {
        dbg(L"watch already running (window found)");
    }

    /* ---- 2) 防递归：同目录改名副本后启动真实引擎 ---- */
    wchar_t workdir[MAX_PATH];
    wcsncpy(workdir, real, MAX_PATH);
    workdir[MAX_PATH - 1] = L'\0';
    PathRemoveFileSpecW(workdir);

    wchar_t alias[MAX_PATH];
    alias[0] = L'\0';
    wcat(alias, MAX_PATH, workdir);
    wcscat(alias, L"\\");
    wcat(alias, MAX_PATH, ALIAS_NAME);

    if (!PathFileExistsW(real)) {
        dbg(L"real exe NOT found: %s", real);
        return 1;
    }

    const wchar_t *target = alias;
    if (PathFileExistsW(alias)) {
        /* 副本已存在：直接复用。即使正被引擎占用也能再次启动新进程，
           绝不能回退到原 Android_Dex.exe —— 那会再次触发 IFEO 造成递归。 */
        dbg(L"alias exists, reuse: %s", alias);
    } else if (!CopyFileW(real, alias, FALSE)) {
        dbg(L"CopyFileW FAILED err=%lu, fallback to original", GetLastError());
        target = real;
    }

    /* 拼接 argv[2:] 为命令行参数串，逐项加引号以保留空格 */
    wchar_t params[4096];
    params[0] = L'\0';
    for (int i = 2; i < argc; ++i) {
        if (i > 2) wcscat(params, L" ");
        wcscat(params, L"\"");
        wcat(params, 4096, argv[i]);
        wcscat(params, L"\"");
    }

    spawn(target, params, workdir, 0);   /* 引擎正常启动，无 DETACHED，与旧版一致 */
    dbg(L"real launched: %s %s", target, params);
    dbg(L"=== launch done (no temp dir to clean)");
    return 0;
}
