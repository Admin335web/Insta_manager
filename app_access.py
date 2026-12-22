"""Local credential access. API credentials never enter the web application."""
import ctypes
import os
from pathlib import Path
import re
import tempfile
from ctypes import wintypes

STORE = Path(os.getenv("LOCALAPPDATA", Path.home())) / "InstaStudio-Local-1" / "discovery.dpapi"


class _Blob(ctypes.Structure):
    _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_ubyte))]


def _protect(data, *, encrypt):
    if os.name != "nt":
        raise OSError("Windows is required for this credential store.")
    raw = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    incoming, result = _Blob(len(raw), raw), _Blob()
    lib = ctypes.WinDLL("crypt32", use_last_error=True)
    fn = lib.CryptProtectData if encrypt else lib.CryptUnprotectData
    fn.argtypes = [ctypes.POINTER(_Blob), ctypes.c_void_p, ctypes.c_void_p,
                   ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_Blob)]
    fn.restype = wintypes.BOOL
    free = ctypes.WinDLL("kernel32").LocalFree
    free.argtypes = [ctypes.c_void_p]
    free.restype = ctypes.c_void_p
    # No machine-wide protection flag. Only the current Windows user can decrypt.
    try:
        if not fn(ctypes.byref(incoming), None, None, None, None, 1, ctypes.byref(result)):
            raise OSError("Windows could not protect or open the application credential.")
        return ctypes.string_at(result.pbData, result.cbData)
    finally:
        ctypes.memset(raw, 0, len(data))
        if result.pbData:
            ctypes.memset(result.pbData, 0, result.cbData)
            free(result.pbData)


def valid(value):
    return bool(re.fullmatch(r"sk-[A-Za-z0-9_-]{16,512}", value))


def save(value, path=STORE):
    if not valid(value):
        raise ValueError("Проверьте формат ключа проекта.")
    encrypted = _protect(value.encode("ascii"), encrypt=True)
    if _protect(encrypted, encrypt=False).decode("ascii") != value:
        raise OSError("Windows не удалось проверить сохранение.")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        stream.write(encrypted)
    try:
        os.replace(stream.name, path)
    finally:
        Path(stream.name).unlink(missing_ok=True)


def key():
    if os.name == 'nt' and STORE.is_file():
        try:
            raw = _protect(STORE.read_bytes(), encrypt=False).decode('ascii')
            if valid(raw):
                return raw
        except (ValueError, OSError):
            return ""
    value = os.environ.get("OPENAI_API_KEY", "").strip()
    return value if valid(value) else ""


def connect():
    import tkinter as tk
    from tkinter import ttk

    win = tk.Tk()
    win.title("Инстаграмолог — подключение поиска")
    win.resizable(False, False)
    box = ttk.Frame(win, padding=24)
    box.grid()
    ttk.Label(box, text="Подключить поиск аккаунтов", font=("Segoe UI", 15, "bold")).grid(sticky="w")
    ttk.Label(box, text="Ключ проекта OpenAI с правом записи Responses API.\nХранится в зашифрованном виде в вашем профиле Windows.",
              font=("Segoe UI", 10)).grid(sticky="w", pady=12)
    entry = ttk.Entry(box, width=54, show="•", exportselection=False, font=("Segoe UI", 11))
    entry.grid(sticky="ew")
    status = ttk.Label(box, text="Вставьте ключ и нажмите Enter.", font=("Segoe UI", 10))
    status.grid(sticky="w", pady=(10, 17))

    def submit(event=None):
        data = entry.get().strip()
        if not data:
            return
        try:
            save(data)
        except (OSError, ValueError):
            status.configure(text="Проверьте ключ и доступ к папке локальных данных.")
            return
        entry.delete(0, "end")
        try:
            if win.clipboard_get().strip() == data:
                win.clipboard_clear()
        except tk.TclError:
            pass
        status.configure(text="Ключ сохранён. Можно запускать поиск.")
        entry.state(["disabled"])
        done.configure(text="Закрыть", command=win.destroy)
        win.after(2500, win.destroy)
    done = ttk.Button(box, text="Сохранить", command=submit)
    done.grid(sticky="e")
    win.bind("<Return>", submit)
    win.after(250, entry.focus_force)
    win.mainloop()


if __name__ == "__main__":
    connect()
