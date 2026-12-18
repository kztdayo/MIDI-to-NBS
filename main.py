# python -m PyInstaller --onefile --noconsole --clean --name Midi2Nbs --icon icon.ico --add-data "icon.ico;." main.py

import os
import re
import subprocess
import sys
import threading
import webbrowser
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import converter
from converter import ConvertError, Options
from i18n import LANGS, Translator, enable_dpi_awareness, ui_scale

APP_VERSION = "1.0.0"
AUTHOR = "kztdayo"
AUTHOR_URL = "https://github.com/kztdayo/MIDI-to-NBS"
ERROR_COLOR = "#c00000"

STRINGS = {
    "ja": {
        "window_title": "Midi2Nbs V{version}",
        "input_label": "入力 MIDI ファイル:",
        "browse": "参照...",
        "range_box": "音域",
        "range_vanilla": "バニラ範囲に折り返す（F#3〜F#5）",
        "range_extended": "拡張範囲のまま使う（0〜87）",
        "option_box": "オプション",
        "tps_label": "tick/秒:",
        "tps_hint": "20 = 通常、10 = レッドストーン再生用",
        "layers_label": "レイヤー上限（チャンネルあたり）:",
        "no_drums": "ドラム（チャンネル10）を除外する",
        "no_velocity": "ベロシティを無視して全音 100% にする",
        "title_label": "曲名（空欄ならファイル名）:",
        "author_label": "作者:",
        "name_label": "出力ファイル名（空欄なら入力と同じ名前）:",
        "save_to": "保存先:",
        "same_as_input": "（入力 MIDI と同じフォルダ）",
        "reset": "リセット",
        "open_folder": "フォルダを開く",
        "convert": "変換",
        "converting_btn": "変換中…",
        "input_error_title": "入力エラー",
        "input_error_none": "入力 MIDI ファイルを指定してください",
        "input_error_missing": "入力ファイルが見つかりません:\n{path}",
        "input_error_tps": "tick/秒には数値を入力してください",
        "input_error_layers": "レイヤー上限には整数を入力してください",
        "overwrite_title": "上書きの確認",
        "overwrite_msg": "同名のファイルが既にあります。上書きしますか？\n{path}",
        "preparing": "準備中…",
        "step_parse": "MIDI を読み込み中…",
        "step_notes": "音符を変換中…",
        "step_layers": "レイヤーに分配中…",
        "step_write": "NBS を書き出し中…",
        "saved": "保存しました",
        "result": "ノート数: {notes} / レイヤー数: {layers}\n曲長: {ticks} tick（{seconds:.1f} 秒）",
        "dropped": "レイヤー上限を超えたため破棄した音: {count}（上限 {limit}）",
        "failed_status": "変換に失敗しました",
        "failed_title": "失敗",
        "failed_msg": "変換に失敗しました:\n{message}",
        "unexpected": "予期しないエラー（{kind}）: {message}",
        "choose_input_title": "MIDI ファイルを選択",
        "choose_dir_title": "保存先を選択",
        "midi_files": "MIDI ファイル",
        "all_files": "すべてのファイル",
        "menu_lang": "言語",
        "menu_help": "ヘルプ",
        "menu_author": "作者: {name}（GitHub を開く）",
        "menu_about": "Midi2Nbs について",
        "about_msg": ("Midi2Nbs V{version}\n\n"
                      "標準 MIDI ファイル（.mid）を Open Note Block Studio v5 形式（.nbs）に変換します。\n"
                      "ノートボット・Note Block Studio 用の譜面データを作るための個人制作ツールです。"),
    },
    "en": {
        "window_title": "Midi2Nbs V{version}",
        "input_label": "Input MIDI file:",
        "browse": "Browse...",
        "range_box": "Pitch range",
        "range_vanilla": "Fold into the vanilla range (F#3–F#5)",
        "range_extended": "Keep the extended range (0–87)",
        "option_box": "Options",
        "tps_label": "Ticks per second:",
        "tps_hint": "20 = normal, 10 = for redstone playback",
        "layers_label": "Layer limit (per channel):",
        "no_drums": "Exclude drums (channel 10)",
        "no_velocity": "Ignore velocity (all notes at 100%)",
        "title_label": "Song title (blank = file name):",
        "author_label": "Author:",
        "name_label": "Output file name (blank = same as input):",
        "save_to": "Save to:",
        "same_as_input": "(same folder as the input MIDI)",
        "reset": "Reset",
        "open_folder": "Open folder",
        "convert": "Convert",
        "converting_btn": "Converting…",
        "input_error_title": "Input error",
        "input_error_none": "Please specify an input MIDI file.",
        "input_error_missing": "Input file not found:\n{path}",
        "input_error_tps": "Please enter a number for ticks per second.",
        "input_error_layers": "Please enter an integer for the layer limit.",
        "overwrite_title": "Confirm overwrite",
        "overwrite_msg": "A file with the same name already exists. Overwrite it?\n{path}",
        "preparing": "Preparing…",
        "step_parse": "Reading MIDI…",
        "step_notes": "Converting notes…",
        "step_layers": "Assigning layers…",
        "step_write": "Writing NBS…",
        "saved": "Saved",
        "result": "Notes: {notes} / Layers: {layers}\nLength: {ticks} ticks ({seconds:.1f} s)",
        "dropped": "Notes dropped by the layer limit: {count} (limit {limit})",
        "failed_status": "Conversion failed",
        "failed_title": "Error",
        "failed_msg": "Conversion failed:\n{message}",
        "unexpected": "Unexpected error ({kind}): {message}",
        "choose_input_title": "Select a MIDI file",
        "choose_dir_title": "Select save folder",
        "midi_files": "MIDI files",
        "all_files": "All files",
        "menu_lang": "Language",
        "menu_help": "Help",
        "menu_author": "Author: {name} (open GitHub)",
        "menu_about": "About Midi2Nbs",
        "about_msg": ("Midi2Nbs V{version}\n\n"
                      "Converts standard MIDI files (.mid) to Open Note Block Studio v5 (.nbs).\n"
                      "A personal tool for making score data for note bots and Note Block Studio."),
    },
}

tr = Translator(STRINGS)

# 変換の進み具合(0.0〜1.0)に対応する状態表示
PROGRESS_STEPS = [(0.0, "step_parse"), (0.3, "step_notes"), (0.6, "step_layers"), (0.85, "step_write")]


def clean_name(name: str) -> str:
    """ファイル名に使えない文字を置き換え、拡張子 .nbs が付いていれば外す。"""
    name = re.sub(r'[\\/:*?"<>|]', "_", name).strip().rstrip(".")
    if name.lower().endswith(".nbs"):
        name = name[:-4].rstrip(".")
    return name


def resource_path(relative: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, relative)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(tr("window_title", version=APP_VERSION))
        try:
            self.iconbitmap(resource_path("icon.ico"))
        except tk.TclError:
            pass  # アイコンが読めなくても動作に影響しない
        self.resizable(False, False)
        self.scale = ui_scale(self)

        self.custom_dir = None
        self.last_dir = None
        self.busy = False
        self.var_input = tk.StringVar()
        self.var_range = tk.StringVar(value="vanilla")
        self.var_tps = tk.StringVar(value="20")
        self.var_layers = tk.StringVar(value="8")
        self.var_no_drums = tk.BooleanVar(value=False)
        self.var_no_velocity = tk.BooleanVar(value=False)
        self.var_title = tk.StringVar()
        self.var_author = tk.StringVar()
        self.var_name = tk.StringVar()
        self.var_lang = tk.StringVar(value=tr.lang)
        self.var_path = tk.StringVar()

        style = ttk.Style(self)
        if "vista" in style.theme_names():
            style.theme_use("vista")

        self.bind("<Return>", lambda e: self.start())
        self._build()
        self.refresh_state()

    def px(self, value):
        return round(value * self.scale)

    def _build_menu(self):
        menu = tk.Menu(self)
        lang = tk.Menu(menu, tearoff=False)
        for code, name in LANGS.items():
            lang.add_radiobutton(label=name, value=code, variable=self.var_lang,
                                 command=lambda c=code: self.change_lang(c))
        menu.add_cascade(label=tr("menu_lang"), menu=lang)
        helpm = tk.Menu(menu, tearoff=False)
        helpm.add_command(label=tr("menu_author", name=AUTHOR),
                          command=lambda: webbrowser.open(AUTHOR_URL))
        helpm.add_separator()
        helpm.add_command(label=tr("menu_about"), command=self.show_about)
        menu.add_cascade(label=tr("menu_help"), menu=helpm)
        self.config(menu=menu)

    def _build(self):
        px = self.px
        self._build_menu()

        root = ttk.Frame(self, padding=px(12))
        root.pack(fill="both", expand=True)
        root.columnconfigure(0, weight=1, minsize=px(460))

        ttk.Label(root, text=tr("input_label")).grid(row=0, column=0, sticky="w")
        row = ttk.Frame(root)
        row.grid(row=1, column=0, sticky="ew", pady=(px(3), 0))
        self.input_entry = ttk.Entry(row, textvariable=self.var_input)
        self.input_entry.pack(side="left", fill="x", expand=True)
        ttk.Button(row, text=tr("browse"), command=self.choose_input).pack(side="left", padx=(px(6), 0))

        box = ttk.LabelFrame(root, text=tr("range_box"), padding=(px(10), px(6), px(10), px(8)))
        box.grid(row=2, column=0, sticky="ew", pady=(px(10), 0))
        self.range_btns = []
        for value, key in (("vanilla", "range_vanilla"), ("extended", "range_extended")):
            b = ttk.Radiobutton(box, text=tr(key), value=value, variable=self.var_range)
            b.pack(anchor="w")
            self.range_btns.append(b)

        opt = ttk.LabelFrame(root, text=tr("option_box"), padding=(px(10), px(6), px(10), px(8)))
        opt.grid(row=3, column=0, sticky="ew", pady=(px(10), 0))
        self.option_widgets = []

        row = ttk.Frame(opt)
        row.pack(fill="x")
        ttk.Label(row, text=tr("tps_label")).pack(side="left")
        tps = ttk.Combobox(row, textvariable=self.var_tps, values=["10", "20"], width=6)
        tps.pack(side="left", padx=(px(8), 0))
        ttk.Label(row, text=tr("tps_hint")).pack(side="left", padx=(px(8), 0))
        self.option_widgets.append(tps)

        row = ttk.Frame(opt)
        row.pack(fill="x", pady=(px(6), 0))
        ttk.Label(row, text=tr("layers_label")).pack(side="left")
        layers = ttk.Spinbox(row, textvariable=self.var_layers, from_=1, to=64, width=6)
        layers.pack(side="left", padx=(px(8), 0))
        self.option_widgets.append(layers)

        for var, key in ((self.var_no_drums, "no_drums"), (self.var_no_velocity, "no_velocity")):
            cb = ttk.Checkbutton(opt, text=tr(key), variable=var)
            cb.pack(anchor="w", pady=(px(6), 0))
            self.option_widgets.append(cb)

        row = ttk.Frame(root)
        row.grid(row=4, column=0, sticky="ew", pady=(px(10), 0))
        row.columnconfigure(0, weight=1)
        row.columnconfigure(1, weight=1)
        ttk.Label(row, text=tr("title_label")).grid(row=0, column=0, sticky="w")
        ttk.Label(row, text=tr("author_label")).grid(row=0, column=1, sticky="w", padx=(px(8), 0))
        title = ttk.Entry(row, textvariable=self.var_title)
        title.grid(row=1, column=0, sticky="ew", pady=(px(3), 0))
        author = ttk.Entry(row, textvariable=self.var_author)
        author.grid(row=1, column=1, sticky="ew", padx=(px(8), 0), pady=(px(3), 0))
        self.option_widgets += [title, author]

        ttk.Label(root, text=tr("name_label")).grid(row=5, column=0, sticky="w", pady=(px(10), 0))
        name = ttk.Entry(root, textvariable=self.var_name)
        name.grid(row=6, column=0, sticky="ew", pady=(px(3), 0))
        self.option_widgets.append(name)

        ttk.Label(root, text=tr("save_to")).grid(row=7, column=0, sticky="w", pady=(px(10), 0))
        row = ttk.Frame(root)
        row.grid(row=8, column=0, sticky="ew", pady=(px(3), 0))
        ttk.Entry(row, textvariable=self.var_path, state="readonly").pack(
            side="left", fill="x", expand=True)
        ttk.Button(row, text=tr("browse"), command=self.choose_dir).pack(side="left", padx=(px(6), 0))
        ttk.Button(row, text=tr("reset"), command=self.reset_dir).pack(side="left", padx=(px(6), 0))

        ttk.Separator(root).grid(row=9, column=0, sticky="ew", pady=(px(14), px(10)))

        self.bar = ttk.Progressbar(root, maximum=100, mode="determinate")
        self.bar.grid(row=10, column=0, sticky="ew")
        self.status = ttk.Label(root, text="", justify="left", wraplength=px(460))
        self.status.grid(row=11, column=0, sticky="w", pady=(px(4), 0))

        row = ttk.Frame(root)
        row.grid(row=12, column=0, sticky="ew", pady=(px(8), 0))
        self.go_btn = ttk.Button(row, default="active", command=self.start)
        self.go_btn.pack(side="right", ipadx=px(12))
        self.open_btn = ttk.Button(row, text=tr("open_folder"), command=self.open_folder)

    def change_lang(self, code):
        if self.busy or code == tr.lang:
            self.var_lang.set(tr.lang)
            return
        tr.set(code)
        for w in self.winfo_children():
            w.destroy()
        self.title(tr("window_title", version=APP_VERSION))
        self._build()  # 入力内容は tk の変数に保持されているので、作り直しても残る
        self.refresh_state()

    def show_about(self):
        messagebox.showinfo(tr("menu_about"), tr("about_msg", version=APP_VERSION))

    def refresh_state(self):
        self.update_path_label()
        self.refresh_button()
        self.set_status("")
        self.open_btn.pack_forget()
        self.bar["value"] = 0

    def refresh_button(self):
        state = "disabled" if self.busy else "normal"
        for w in self.range_btns + self.option_widgets:
            w.config(state=state)
        self.go_btn.config(text=tr("converting_btn" if self.busy else "convert"), state=state)

    def set_status(self, text, color=""):
        self.status.config(text=text, foreground=color)

    def update_path_label(self):
        self.var_path.set(self.custom_dir or tr("same_as_input"))

    def choose_input(self):
        current = self.var_input.get().strip()
        initial = os.path.dirname(current) if current else ""
        path = filedialog.askopenfilename(
            title=tr("choose_input_title"),
            initialdir=initial if os.path.isdir(initial) else os.path.expanduser("~"),
            filetypes=[(tr("midi_files"), "*.mid *.midi"), (tr("all_files"), "*.*")])
        if path:
            self.var_input.set(os.path.normpath(path))

    def choose_dir(self):
        initial = self.custom_dir if self.custom_dir and os.path.isdir(self.custom_dir) \
            else os.path.expanduser("~")
        path = filedialog.askdirectory(title=tr("choose_dir_title"), initialdir=initial)
        if path:
            self.custom_dir = os.path.normpath(path)
            self.update_path_label()

    def reset_dir(self):
        self.custom_dir = None
        self.update_path_label()

    def open_folder(self):
        if not self.last_dir:
            return
        try:
            if sys.platform.startswith("win"):
                os.startfile(self.last_dir)
            elif sys.platform == "darwin":
                subprocess.run(["open", self.last_dir])
            else:
                subprocess.run(["xdg-open", self.last_dir])
        except OSError:
            pass  # フォルダを開けなくても変換結果には影響しない

    def input_error(self, key, **kw):
        messagebox.showerror(tr("input_error_title"), tr(key, **kw))

    def start(self):
        if self.busy:
            return
        input_path = self.var_input.get().strip().strip('"')
        if not input_path:
            self.input_error("input_error_none")
            return
        if not os.path.isfile(input_path):
            self.input_error("input_error_missing", path=input_path)
            return
        try:
            tps = float(self.var_tps.get().strip())
        except ValueError:
            self.input_error("input_error_tps")
            return
        try:
            max_layers = int(self.var_layers.get().strip())
        except ValueError:
            self.input_error("input_error_layers")
            return

        options = Options(
            tps=tps,
            extended=self.var_range.get() == "extended",
            no_drums=self.var_no_drums.get(),
            no_velocity=self.var_no_velocity.get(),
            max_layers=max_layers,
            name=self.var_title.get().strip() or None,
            author=self.var_author.get().strip(),
        )
        try:
            options.validate()
        except ConvertError as e:
            messagebox.showerror(tr("input_error_title"), str(e))
            return

        base = clean_name(self.var_name.get()) or os.path.splitext(os.path.basename(input_path))[0]
        out_dir = self.custom_dir or os.path.dirname(os.path.abspath(input_path))
        output_path = os.path.join(out_dir, base + ".nbs")
        if os.path.exists(output_path) and not messagebox.askyesno(
                tr("overwrite_title"), tr("overwrite_msg", path=output_path)):
            return

        self.busy = True
        self.refresh_button()
        self.bar["value"] = 0
        self.open_btn.pack_forget()
        self.set_status(tr("preparing"))

        threading.Thread(target=self.worker, args=(input_path, output_path, options),
                         daemon=True).start()

    def worker(self, input_path, output_path, options):
        def on_progress(p):
            self.after(0, self.show_progress, p)

        try:
            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            result = converter.convert(input_path, output_path, options, on_progress)
            self.after(0, self.on_done, result)
        except (ConvertError, OSError) as e:
            self.after(0, self.on_failed, str(e))
        except Exception as e:  # 想定外のエラーも握りつぶさず、種類を付けて利用者に見せる
            self.after(0, self.on_failed, tr("unexpected", kind=type(e).__name__, message=e))

    def show_progress(self, p):
        self.bar["value"] = p * 100
        key = [k for threshold, k in PROGRESS_STEPS if p >= threshold][-1]
        self.set_status(tr(key))

    def on_done(self, result):
        self.busy = False
        self.last_dir = os.path.dirname(os.path.abspath(result.out_path))
        self.bar["value"] = 100
        lines = [f"{tr('saved')}: {os.path.basename(result.out_path)}",
                 tr("result", notes=result.note_count, layers=result.layer_count,
                    ticks=result.song_length, seconds=result.seconds)]
        if result.dropped:
            lines.append(tr("dropped", count=result.dropped, limit=result.max_layers))
        self.set_status("\n".join(lines))
        self.open_btn.pack(side="left")
        self.refresh_button()

    def on_failed(self, message):
        self.busy = False
        self.bar["value"] = 0
        self.set_status(tr("failed_status"), ERROR_COLOR)
        self.refresh_button()
        messagebox.showerror(tr("failed_title"), tr("failed_msg", message=message))


if __name__ == "__main__":
    enable_dpi_awareness()
    App().mainloop()
