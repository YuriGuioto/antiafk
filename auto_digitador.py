import ctypes
from ctypes import wintypes
import threading
import time
import tkinter as tk
from tkinter import messagebox, scrolledtext, ttk

# --- Win32 SendInput (suporta acentos e qualquer caractere Unicode) ---
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
VK_RETURN = 0x0D
VK_TAB = 0x09
VK_F8 = 0x77

ULONG_PTR = ctypes.c_uint64 if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_uint32


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [
        ("type", wintypes.DWORD),
        ("u", _INPUT_UNION),
    ]


user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT
user32.GetAsyncKeyState.argtypes = (ctypes.c_int,)
user32.GetAsyncKeyState.restype = wintypes.SHORT


def send_vk(vk_code: int) -> None:
    """Envia uma tecla virtual (como Enter ou Tab)."""
    inputs = (INPUT * 2)(
        INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=vk_code, wScan=0, dwFlags=0, time=0, dwExtraInfo=0)),
        INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=vk_code, wScan=0, dwFlags=KEYEVENTF_KEYUP, time=0, dwExtraInfo=0)),
    )
    user32.SendInput(2, inputs, ctypes.sizeof(INPUT))


def send_unicode_char(ch: str) -> None:
    """Envia um caractere Unicode (incluindo acentos, cedilha, símbolos)."""
    if ch == "\n":
        send_vk(VK_RETURN)
        return
    if ch == "\t":
        send_vk(VK_TAB)
        return
    if ch == "\r":
        return

    utf16_bytes = ch.encode("utf-16-le")
    for i in range(0, len(utf16_bytes), 2):
        code = int.from_bytes(utf16_bytes[i : i + 2], "little")
        inputs = (INPUT * 2)(
            INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=0, wScan=code, dwFlags=KEYEVENTF_UNICODE, time=0, dwExtraInfo=0)),
            INPUT(
                type=INPUT_KEYBOARD,
                ki=KEYBDINPUT(wVk=0, wScan=code, dwFlags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, time=0, dwExtraInfo=0),
            ),
        )
        user32.SendInput(2, inputs, ctypes.sizeof(INPUT))


def is_f8_pressed() -> bool:
    return bool(user32.GetAsyncKeyState(VK_F8) & 0x8000)


# --- Interface Gráfica ---
class AutoDigitadorApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Auto Digitador")
        self.root.geometry("500x430")
        self.root.minsize(440, 380)

        self.stop_event = threading.Event()
        self.worker_thread: threading.Thread | None = None

        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        main = ttk.Frame(self.root, padding=14)
        main.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main, text="Texto para digitar automaticamente:", font=("Segoe UI", 10, "bold")).pack(
            anchor=tk.W, pady=(0, 6)
        )

        self.text_box = scrolledtext.ScrolledText(main, height=8, wrap=tk.WORD, font=("Segoe UI", 10))
        self.text_box.pack(fill=tk.BOTH, expand=True, pady=(0, 10))
        self.text_box.insert("1.0", "Olá! Digitando automaticamente...")

        # Configurações
        cfg_frame = ttk.LabelFrame(main, text="Configurações", padding=10)
        cfg_frame.pack(fill=tk.X, pady=(0, 10))

        row1 = ttk.Frame(cfg_frame)
        row1.pack(fill=tk.X, pady=(0, 6))

        ttk.Label(row1, text="Atraso inicial (s):").pack(side=tk.LEFT)
        self.delay_var = tk.StringVar(value="3")
        self.delay_entry = ttk.Entry(row1, textvariable=self.delay_var, width=6)
        self.delay_entry.pack(side=tk.LEFT, padx=(4, 14))

        ttk.Label(row1, text="Velocidade/tecla (s):").pack(side=tk.LEFT)
        self.char_interval_var = tk.StringVar(value="0.05")
        self.char_interval_entry = ttk.Entry(row1, textvariable=self.char_interval_var, width=6)
        self.char_interval_entry.pack(side=tk.LEFT, padx=(4, 14))

        ttk.Label(row1, text="Pausa/ciclo (s):").pack(side=tk.LEFT)
        self.loop_pause_var = tk.StringVar(value="1.0")
        self.loop_pause_entry = ttk.Entry(row1, textvariable=self.loop_pause_var, width=6)
        self.loop_pause_entry.pack(side=tk.LEFT, padx=(4, 0))

        row2 = ttk.Frame(cfg_frame)
        row2.pack(fill=tk.X)

        self.press_enter_var = tk.BooleanVar(value=True)
        self.press_enter_chk = ttk.Checkbutton(
            row2, text="Pressionar Enter ao final de cada repetição", variable=self.press_enter_var
        )
        self.press_enter_chk.pack(side=tk.LEFT, padx=(0, 14))

        self.topmost_var = tk.BooleanVar(value=True)
        self.topmost_chk = ttk.Checkbutton(
            row2, text="Sempre no topo", variable=self.topmost_var, command=self._toggle_topmost
        )
        self.topmost_chk.pack(side=tk.LEFT)
        self._toggle_topmost()

        # Botões
        btn_frame = ttk.Frame(main)
        btn_frame.pack(fill=tk.X, pady=(2, 8))

        self.start_btn = tk.Button(
            btn_frame,
            text="Iniciar",
            command=self.start_typing,
            bg="#16a34a",
            fg="white",
            activebackground="#15803d",
            activeforeground="white",
            font=("Segoe UI", 10, "bold"),
            relief=tk.FLAT,
            padx=20,
            pady=8,
            cursor="hand2",
        )
        self.start_btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))

        self.stop_btn = tk.Button(
            btn_frame,
            text="Parar (F8)",
            command=self.stop_typing,
            bg="#dc2626",
            fg="white",
            activebackground="#b91c1c",
            activeforeground="white",
            font=("Segoe UI", 10, "bold"),
            relief=tk.FLAT,
            padx=20,
            pady=8,
            state=tk.DISABLED,
            cursor="hand2",
        )
        self.stop_btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(6, 0))

        # Status
        self.status_var = tk.StringVar(value="Pronto. Digite o texto acima e clique em Iniciar.")
        self.status_label = ttk.Label(main, textvariable=self.status_var, foreground="#334155")
        self.status_label.pack(anchor=tk.W)

    def _toggle_topmost(self) -> None:
        self.root.attributes("-topmost", self.topmost_var.get())

    def _set_controls_state(self, running: bool) -> None:
        state = tk.DISABLED if running else tk.NORMAL
        self.text_box.configure(state=state)
        self.delay_entry.configure(state=state)
        self.char_interval_entry.configure(state=state)
        self.loop_pause_entry.configure(state=state)
        self.press_enter_chk.configure(state=state)
        self.start_btn.configure(state=tk.DISABLED if running else tk.NORMAL)
        self.stop_btn.configure(state=tk.NORMAL if running else tk.DISABLED)

    def _set_status(self, message: str) -> None:
        self.root.after(0, lambda: self.status_var.set(message))

    def _sleep_interruptible(self, seconds: float) -> bool:
        """Dorme em pequenos passos verificando stop_event e tecla F8. Retorna False se interrompido."""
        end_time = time.monotonic() + max(0.0, seconds)
        while time.monotonic() < end_time:
            if self.stop_event.is_set() or is_f8_pressed():
                self.stop_event.set()
                return False
            remaining = end_time - time.monotonic()
            time.sleep(min(0.02, max(0.0, remaining)))
        return not (self.stop_event.is_set() or is_f8_pressed())

    def start_typing(self) -> None:
        text = self.text_box.get("1.0", "end-1c")
        if not text:
            messagebox.showwarning("Texto vazio", "Digite algum texto antes de iniciar.")
            return

        try:
            start_delay = float(self.delay_var.get().replace(",", "."))
            char_interval = float(self.char_interval_var.get().replace(",", "."))
            loop_pause = float(self.loop_pause_var.get().replace(",", "."))
            if start_delay < 0 or char_interval < 0 or loop_pause < 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Valores inválidos", "Os tempos devem ser números maiores ou iguais a zero.")
            return

        press_enter = self.press_enter_var.get()

        self.stop_event.clear()
        self._set_controls_state(running=True)

        self.worker_thread = threading.Thread(
            target=self._typing_loop,
            args=(text, start_delay, char_interval, loop_pause, press_enter),
            daemon=True,
        )
        self.worker_thread.start()

    def stop_typing(self) -> None:
        self.stop_event.set()
        self._set_status("Parando...")

    def _typing_loop(
        self,
        text: str,
        start_delay: float,
        char_interval: float,
        loop_pause: float,
        press_enter: bool,
    ) -> None:
        try:
            # Contagem regressiva inicial
            if start_delay > 0:
                end_countdown = time.monotonic() + start_delay
                while True:
                    remaining = end_countdown - time.monotonic()
                    if remaining <= 0:
                        break
                    self._set_status(
                        f"Iniciando em {remaining:.1f}s... Clique onde deseja digitar (F8 para cancelar)"
                    )
                    if not self._sleep_interruptible(min(0.1, remaining)):
                        return

            self._set_status("Digitando... Pressione F8 ou clique em Parar para desativar.")

            while not self.stop_event.is_set():
                for ch in text:
                    if self.stop_event.is_set() or is_f8_pressed():
                        self.stop_event.set()
                        return
                    send_unicode_char(ch)
                    if char_interval > 0 and not self._sleep_interruptible(char_interval):
                        return

                if press_enter:
                    if self.stop_event.is_set() or is_f8_pressed():
                        self.stop_event.set()
                        return
                    send_vk(VK_RETURN)

                if loop_pause > 0 and not self._sleep_interruptible(loop_pause):
                    return
        finally:
            self.root.after(0, self._on_finished)

    def _on_finished(self) -> None:
        self._set_controls_state(running=False)
        self.status_var.set("Desativado. Pronto para iniciar novamente.")

    def _on_close(self) -> None:
        self.stop_event.set()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    AutoDigitadorApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
