"""Tkinter GUI for VitaPKGDecryptor."""

from __future__ import annotations

import os
import queue
import sys
import threading
import traceback
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import __version__
from .core import JobError, Options, decrypt_package

# Palette
BG = "#eef2f8"
CARD = "#ffffff"
BORDER = "#d7dfec"
TEXT = "#101828"
MUTED = "#667085"
ACCENT = "#2563eb"
ACCENT_HOVER = "#1d4ed8"
ACCENT_DISABLED = "#9db7e8"
HEADER_BG = "#101828"
HEADER_SUB = "#a9b7cc"
LOG_BG = "#0b1220"
LOG_FG = "#dce7f7"
ENTRY_BG = "#f8fafc"
UI_FONT = ("Microsoft YaHei UI", 10)
UI_FONT_BOLD = ("Microsoft YaHei UI", 10, "bold")
UI_FONT_SMALL = ("Microsoft YaHei UI", 9)
MONO_FONT = ("Consolas", 10)


def _clean_path(text: str) -> str:
    value = (text or "").strip()
    if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
        value = value[1:-1]
    return value


class App:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.queue: "queue.Queue[tuple]" = queue.Queue()
        self.running = False
        self.last_out_root: Path | None = None

        root.title(f"PS Vita PKG 解密工具 v{__version__}")
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self._on_close)

        self.pkg_var = tk.StringVar()
        self.zrif_var = tk.StringVar()
        self.out_var = tk.StringVar()
        self.keep_raw_var = tk.BooleanVar(value=False)
        self.compress_var = tk.BooleanVar(value=False)
        self.authid_var = tk.BooleanVar(value=False)
        self.vpk_var = tk.BooleanVar(value=False)
        self.headbin_var = tk.BooleanVar(value=False)
        self.status_var = tk.StringVar(value="就绪")

        self._configure_styles()
        self._build_ui()
        self._fit_window()
        self.root.after(80, self._poll_queue)

    def _fit_window(self) -> None:
        self.root.update_idletasks()
        screen_w, screen_h = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        width = max(980, self.root.winfo_reqwidth())
        height = max(840, self.root.winfo_reqheight() + 8)
        width = min(width, max(900, screen_w - 40))
        height = min(height, max(720, screen_h - 80))
        self.root.minsize(min(900, width), min(720, height))
        x = max(0, (screen_w - width) // 2)
        y = max(0, (screen_h - height) // 2 - 15)
        self.root.geometry(f"{width}x{height}+{x}+{y}")

    # ------------------------------------------------------------------ style
    def _configure_styles(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "Blue.Horizontal.TProgressbar",
            troughcolor="#dbe3ef",
            background=ACCENT,
            darkcolor=ACCENT,
            lightcolor=ACCENT,
            bordercolor="#dbe3ef",
            thickness=8,
        )

    # --------------------------------------------------------------------- UI
    def _build_ui(self) -> None:
        # Header
        header = tk.Frame(self.root, bg=HEADER_BG, height=96)
        header.pack(fill="x")
        header.pack_propagate(False)
        header_left = tk.Frame(header, bg=HEADER_BG)
        header_left.pack(side="left", padx=24, pady=16)
        tk.Label(
            header_left,
            text="PS Vita PKG 解密工具",
            bg=HEADER_BG,
            fg="#ffffff",
            font=("Microsoft YaHei UI", 19, "bold"),
        ).pack(anchor="w")
        tk.Label(
            header_left,
            text="pkg2zip + psvdec  ·  自动解密全部 SELF / BIN 与插件  ·  输出可安装文件夹",
            bg=HEADER_BG,
            fg=HEADER_SUB,
            font=UI_FONT_SMALL,
        ).pack(anchor="w", pady=(3, 0))
        tk.Label(
            header,
            text=f"v{__version__}",
            bg="#18263d",
            fg="#8ab4ff",
            font=("Consolas", 9, "bold"),
            padx=10,
            pady=4,
        ).pack(side="right", padx=24, pady=24)

        main = tk.Frame(self.root, bg=BG)
        main.pack(fill="both", expand=True, padx=22, pady=(16, 12))

        # Input card
        input_card = tk.Frame(main, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        input_card.pack(fill="x")
        inp = tk.Frame(input_card, bg=CARD)
        inp.pack(fill="x", padx=18, pady=14)
        inp.columnconfigure(1, weight=1)

        tk.Label(inp, text="PKG 文件", bg=CARD, fg=TEXT, font=UI_FONT_BOLD).grid(
            row=0, column=0, sticky="w", padx=(0, 12), pady=6
        )
        self.pkg_entry = self._make_entry(inp, self.pkg_var, mono=False)
        self.pkg_entry.grid(row=0, column=1, sticky="ew", pady=6, ipady=5)
        self._make_browse_button(inp, "浏览...", self._browse_pkg).grid(
            row=0, column=2, padx=(10, 0), pady=6
        )

        tk.Label(inp, text="zRIF 密钥", bg=CARD, fg=TEXT, font=UI_FONT_BOLD).grid(
            row=1, column=0, sticky="w", padx=(0, 12), pady=6
        )
        self.zrif_entry = self._make_entry(inp, self.zrif_var, mono=True)
        self.zrif_entry.grid(row=1, column=1, columnspan=2, sticky="ew", pady=6, ipady=5)
        self.zrif_entry.bind("<Return>", lambda _event: self._start_decrypt())

        tk.Label(inp, text="输出目录", bg=CARD, fg=TEXT, font=UI_FONT_BOLD).grid(
            row=2, column=0, sticky="w", padx=(0, 12), pady=6
        )
        self.out_entry = self._make_entry(inp, self.out_var, mono=False)
        self.out_entry.grid(row=2, column=1, sticky="ew", pady=6, ipady=5)
        self._make_browse_button(inp, "浏览...", self._browse_out).grid(
            row=2, column=2, padx=(10, 0), pady=6
        )

        # Options card
        options_card = tk.Frame(main, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        options_card.pack(fill="x", pady=(12, 0))
        opt = tk.Frame(options_card, bg=CARD)
        opt.pack(fill="x", padx=18, pady=12)
        tk.Label(opt, text="解密选项", bg=CARD, fg=TEXT, font=UI_FONT_BOLD).pack(anchor="w")
        note = (
            "默认行为：自动扫描并去掉全部 SELF 的 NPDRM 后重签为可启动 fSELF —— 包括 eboot.bin、"
            "其他 *.bin、*.suprx / *.skprx / *.prx / *.self 插件以及无扩展名的 SELF（按 SCE 魔数识别）。"
        )
        tk.Label(
            opt,
            text=note,
            bg=CARD,
            fg="#0f766e",
            font=UI_FONT_SMALL,
            justify="left",
            wraplength=880,
        ).pack(anchor="w", pady=(4, 8))

        self._make_check(opt, "额外导出明文 ELF 副本（用于 Mod / 逆向；体积约翻倍）", self.keep_raw_var)
        self._make_check(opt, "压缩输出的 fSELF（体积更小，vita-make-fself -c）", self.compress_var)
        self._make_check(
            opt,
            "修补 eboot.bin 的 Authority ID（启动崩溃时勾选；Unity 游戏会自动识别并修补）",
            self.authid_var,
        )
        self._make_check(opt, "同时生成 VPK（VitaShell 可直接安装；耗时更长）", self.vpk_var)
        self._make_check(
            opt, "复制 head.bin（直接拷入 ux0:app 后 Refresh LiveArea 时使用）", self.headbin_var
        )

        # Status / progress
        status_row = tk.Frame(main, bg=BG)
        status_row.pack(fill="x", pady=(12, 6))
        tk.Label(status_row, text="处理进度", bg=BG, fg=TEXT, font=UI_FONT_BOLD).pack(side="left")
        self.status_label = tk.Label(status_row, textvariable=self.status_var, bg=BG, fg=MUTED, font=UI_FONT_SMALL)
        self.status_label.pack(side="left", padx=(10, 0))
        self.progress = ttk.Progressbar(
            status_row, mode="indeterminate", style="Blue.Horizontal.TProgressbar", length=220
        )
        self.progress.pack(side="right", fill="x", expand=True, padx=(20, 0))

        # Log
        log_frame = tk.Frame(main, bg=LOG_BG, highlightbackground="#1e293b", highlightthickness=1)
        log_frame.pack(fill="both", expand=True)
        self.log_text = tk.Text(
            log_frame,
            bg=LOG_BG,
            fg=LOG_FG,
            insertbackground=LOG_FG,
            selectbackground="#254a86",
            selectforeground="#ffffff",
            relief="flat",
            bd=0,
            wrap="word",
            height=11,
            font=("Consolas", 9),
            padx=12,
            pady=10,
            state="disabled",
        )
        scroll = tk.Scrollbar(log_frame, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=scroll.set)
        self.log_text.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.log_text.tag_configure("ok", foreground="#4ade80")
        self.log_text.tag_configure("warn", foreground="#fbbf24")
        self.log_text.tag_configure("err", foreground="#f87171")
        self.log_text.tag_configure("stage", foreground="#93c5fd")
        self.log_text.tag_configure("muted", foreground="#94a3b8")
        self._make_text_menu(self.log_text, editable=False)
        self._append_log("欢迎使用。请选择 PKG、粘贴 zRIF，并确认输出目录后点击「开始解密」。", tag="muted")
        self._append_log("提示：本工具只处理你合法持有并拥有有效授权的游戏；不内置任何游戏或密钥。", tag="muted")

        # Bottom bar
        bottom = tk.Frame(self.root, bg=BG)
        bottom.pack(fill="x", padx=22, pady=(4, 14))
        tk.Label(
            bottom,
            text="输出文件夹可直接复制到已破解的 PS Vita，用 VitaShell 安装；详细说明见随附 README。",
            bg=BG,
            fg=MUTED,
            font=UI_FONT_SMALL,
        ).pack(side="left")
        self.start_btn = tk.Button(
            bottom,
            text="开始解密",
            command=self._start_decrypt,
            bg=ACCENT,
            fg="#ffffff",
            activebackground=ACCENT_HOVER,
            activeforeground="#ffffff",
            disabledforeground="#e8efff",
            relief="flat",
            bd=0,
            padx=26,
            pady=9,
            font=UI_FONT_BOLD,
            cursor="hand2",
        )
        self.start_btn.pack(side="right")
        self.open_btn = tk.Button(
            bottom,
            text="打开输出目录",
            command=self._open_output,
            bg="#e2e8f0",
            fg=TEXT,
            activebackground="#cbd5e1",
            activeforeground=TEXT,
            disabledforeground="#94a3b8",
            relief="flat",
            bd=0,
            padx=16,
            pady=9,
            font=UI_FONT,
            cursor="hand2",
            state="disabled",
        )
        self.open_btn.pack(side="right", padx=(0, 10))

    def _make_entry(self, parent: tk.Widget, variable: tk.StringVar, mono: bool) -> tk.Entry:
        entry = tk.Entry(
            parent,
            textvariable=variable,
            font=MONO_FONT if mono else UI_FONT,
            bg=ENTRY_BG,
            fg=TEXT,
            insertbackground=TEXT,
            relief="flat",
            highlightthickness=1,
            highlightbackground="#cbd5e1",
            highlightcolor=ACCENT,
            bd=0,
        )
        entry.configure(highlightthickness=1)
        self._make_entry_menu(entry)
        return entry

    def _make_browse_button(self, parent: tk.Widget, text: str, command) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg="#e8edf6",
            fg=TEXT,
            activebackground="#d5deee",
            activeforeground=TEXT,
            relief="flat",
            bd=0,
            padx=14,
            pady=7,
            font=UI_FONT,
            cursor="hand2",
        )

    def _make_check(self, parent: tk.Widget, text: str, variable: tk.BooleanVar) -> None:
        check = tk.Checkbutton(
            parent,
            text=text,
            variable=variable,
            bg=CARD,
            fg=TEXT,
            activebackground=CARD,
            activeforeground=TEXT,
            selectcolor="#ffffff",
            highlightthickness=0,
            bd=0,
            anchor="w",
            font=UI_FONT,
            padx=0,
            pady=2,
            cursor="hand2",
        )
        check.pack(anchor="w")

    def _make_entry_menu(self, entry: tk.Entry) -> None:
        menu = tk.Menu(entry, tearoff=0)
        menu.add_command(label="剪切", command=lambda: entry.event_generate("<<Cut>>"))
        menu.add_command(label="复制", command=lambda: entry.event_generate("<<Copy>>"))
        menu.add_command(label="粘贴", command=lambda: entry.event_generate("<<Paste>>"))
        menu.add_separator()
        menu.add_command(label="全选", command=lambda: (entry.selection_range(0, "end"), entry.icursor("end")))
        entry.bind("<Button-3>", lambda event: self._popup_menu(menu, event))
        entry.bind("<Control-a>", self._select_all_entry)

    def _make_text_menu(self, widget: tk.Text, editable: bool) -> None:
        menu = tk.Menu(widget, tearoff=0)
        menu.add_command(label="复制", command=lambda: widget.event_generate("<<Copy>>"))
        menu.add_command(label="全选", command=lambda: widget.tag_add("sel", "1.0", "end"))
        widget.bind("<Button-3>", lambda event: self._popup_menu(menu, event))

    @staticmethod
    def _popup_menu(menu: tk.Menu, event) -> None:
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    @staticmethod
    def _select_all_entry(event):
        event.widget.selection_range(0, "end")
        event.widget.icursor("end")
        return "break"

    # ---------------------------------------------------------------- actions
    def _browse_pkg(self) -> None:
        initial = Path(_clean_path(self.pkg_var.get())).parent if self.pkg_var.get().strip() else Path.home()
        path = filedialog.askopenfilename(
            parent=self.root,
            title="选择 PS Vita PKG 文件",
            initialdir=str(initial) if initial.exists() else str(Path.home()),
            filetypes=[("PS Vita PKG", "*.pkg"), ("所有文件", "*.*")],
        )
        if not path:
            return
        self.pkg_var.set(path)
        if not self.out_var.get().strip():
            self.out_var.set(str(Path(path).parent / "Decrypted"))

    def _browse_out(self) -> None:
        initial = self.out_var.get().strip() or (
            str(Path(_clean_path(self.pkg_var.get())).parent) if self.pkg_var.get().strip() else str(Path.home())
        )
        path = filedialog.askdirectory(
            parent=self.root,
            title="选择输出目录",
            initialdir=initial if Path(initial).exists() else str(Path.home()),
            mustexist=False,
        )
        if path:
            self.out_var.set(path)

    def _set_running(self, running: bool) -> None:
        self.running = running
        if running:
            self.start_btn.config(state="disabled", bg=ACCENT_DISABLED, text="正在解密...", cursor="watch")
            self.open_btn.config(state="disabled", bg="#e2e8f0", fg="#94a3b8", cursor="")
            self.progress.start(12)
            self.status_var.set("正在处理，请稍候...")
            self.status_label.config(fg=ACCENT)
        else:
            self.start_btn.config(state="normal", bg=ACCENT, text="开始解密", cursor="hand2")
            self.progress.stop()

    def _start_decrypt(self) -> None:
        if self.running:
            return
        pkg_text = _clean_path(self.pkg_var.get())
        zrif = "".join(self.zrif_var.get().split())
        out_text = _clean_path(self.out_var.get())
        if not pkg_text:
            messagebox.showwarning("缺少输入", "请先选择 PKG 文件。", parent=self.root)
            return
        pkg = Path(pkg_text).expanduser()
        if not pkg.is_file():
            messagebox.showwarning("找不到 PKG", f"找不到文件：\n{pkg}", parent=self.root)
            return
        if not zrif:
            messagebox.showwarning("缺少 zRIF", "请粘贴该 PKG 对应的 zRIF 密钥。", parent=self.root)
            self.zrif_entry.focus_set()
            return
        if not out_text:
            out_text = str(pkg.resolve().parent / "Decrypted")
            self.out_var.set(out_text)
        out_root = Path(out_text).expanduser()
        try:
            out_root.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            messagebox.showerror("输出目录不可用", f"无法创建或写入输出目录：\n{out_root}\n\n{exc}", parent=self.root)
            return
        options = Options(
            keep_raw_elf=bool(self.keep_raw_var.get()),
            compress_fself=bool(self.compress_var.get()),
            force_authid_patch=bool(self.authid_var.get()),
            make_vpk=bool(self.vpk_var.get()),
            copy_head_bin=bool(self.headbin_var.get()),
        )
        self.last_out_root = out_root.resolve()
        self._set_running(True)
        self._clear_log()
        self._append_log(f"PKG：{pkg}", tag="muted")
        self._append_log(f"输出：{self.last_out_root}", tag="muted")
        self._append_log("zRIF：已提供（共 %d 个字符）" % len(zrif), tag="muted")
        self._append_log("")
        worker = threading.Thread(
            target=self._worker,
            args=(pkg, zrif, self.last_out_root, options),
            daemon=True,
        )
        worker.start()

    def _worker(self, pkg: Path, zrif: str, out_root: Path, options: Options) -> None:
        try:
            results = decrypt_package(
                pkg,
                zrif,
                out_root,
                options,
                log=lambda message: self.queue.put(("log", message)),
            )
            self.queue.put(("done", results))
        except JobError as exc:
            self.queue.put(("error", str(exc)))
        except Exception as exc:  # unexpected programming/environment error
            self.queue.put(("error", f"未预期的错误：{exc}\n\n{traceback.format_exc()}"))

    # ------------------------------------------------------------------- log
    def _append_log(self, text: str, tag: str | None = None) -> None:
        self.log_text.configure(state="normal")
        if tag is None:
            stripped = text.lstrip()
            if stripped.startswith("✓"):
                tag = "ok"
            elif stripped.startswith("!"):
                tag = "warn"
            elif stripped.startswith("✗") or "失败" in stripped:
                tag = "err"
            elif stripped.startswith("阶段") or stripped.startswith("====="):
                tag = "stage"
        if text.endswith("\n"):
            self.log_text.insert("end", text, tag or ())
        else:
            self.log_text.insert("end", text + "\n", tag or ())
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _clear_log(self) -> None:
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    def _poll_queue(self) -> None:
        try:
            while True:
                try:
                    kind, payload = self.queue.get_nowait()
                except queue.Empty:
                    break
                if kind == "log":
                    self._append_log(payload)
                elif kind == "done":
                    self._on_done(payload)
                elif kind == "error":
                    self._on_error(payload)
        finally:
            self.root.after(80, self._poll_queue)

    def _on_done(self, results: list) -> None:
        self._set_running(False)
        self.status_var.set("解密完成")
        self.status_label.config(fg="#15803d")
        self.open_btn.config(state="normal", bg="#dcfce7", fg="#166534", cursor="hand2", activebackground="#bbf7d0")
        if not results:
            self._on_error("没有生成任何输出。")
            return
        lines = []
        warnings = 0
        for result in results:
            lines.append(f"输出文件夹：{result.output_path}")
            if result.vpk_path:
                lines.append(f"VPK：{result.vpk_path}")
            if result.raw_elf_path:
                lines.append(f"明文 ELF 副本：{result.raw_elf_path}")
            lines.append(
                f"SELF：共 {result.self_total} 个，重签 {result.self_rewritten} 个，"
                f"跳过 {result.self_skipped} 个，失败 {result.self_failed} 个"
            )
            warnings += len(result.warnings)
        lines.append("")
        lines.append("安装：将输出文件夹复制到 PS Vita（不要放进 ux0:app），")
        lines.append("在 VitaShell 中对着该文件夹按 △ → More → Install folder → 接受扩展权限。")
        if any(result.vpk_path for result in results):
            lines.append("若生成了 VPK：可在 VitaShell 中直接打开 VPK 安装。")
        if self.headbin_var.get():
            lines.append("已选择复制 head.bin：也可把文件夹放到 ux0:app，再在 VitaShell 按 △ → Refresh LiveArea。")
        message = "\n".join(lines)
        self._append_log("")
        self._append_log("✓ 解密完成", tag="ok")
        if warnings:
            messagebox.showwarning("解密完成（有提示）", message, parent=self.root)
        else:
            messagebox.showinfo("解密完成", message, parent=self.root)

    def _on_error(self, message: str) -> None:
        self._set_running(False)
        self.status_var.set("解密失败")
        self.status_label.config(fg="#b91c1c")
        self._append_log("")
        self._append_log("✗ 解密失败：", tag="err")
        self._append_log(message, tag="err")
        short = message if len(message) <= 1800 else message[:1800] + "\n..."
        messagebox.showerror("解密失败", short, parent=self.root)
        if self.last_out_root and self.last_out_root.exists():
            self.open_btn.config(state="normal", bg="#e2e8f0", fg=TEXT, cursor="hand2", activebackground="#cbd5e1")

    def _open_output(self) -> None:
        if not self.last_out_root:
            return
        target = self.last_out_root
        if not target.exists():
            messagebox.showwarning("目录不存在", f"输出目录不存在：\n{target}", parent=self.root)
            return
        try:
            if os.name == "nt":
                os.startfile(str(target))  # type: ignore[attr-defined]
            else:
                import subprocess

                subprocess.Popen(["xdg-open", str(target)])
        except Exception as exc:
            messagebox.showerror("无法打开目录", str(exc), parent=self.root)

    def _on_close(self) -> None:
        if self.running:
            messagebox.showinfo("正在解密", "解密任务仍在进行，请等待完成后再关闭窗口。", parent=self.root)
            return
        self.root.destroy()


def run_gui() -> int:
    if os.name == "nt":
        try:
            import ctypes

            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    root = tk.Tk()
    App(root)
    root.mainloop()
    return 0
