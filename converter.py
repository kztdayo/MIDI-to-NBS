"""標準MIDIファイル(.mid)を Open Note Block Studio v5 形式(.nbs)に変換するコア処理。

外部ライブラリは使わない(SMFの解析も自前)。GUI(main.py)とコマンドライン(python converter.py)の
両方から使う。MIDIの音符開始(Note On)だけを読み、時刻・音程・楽器・音量・レイヤーを決めてNBSのノートにする。
"""

import argparse
import math
import os
import struct
import sys
from bisect import bisect_right
from dataclasses import dataclass, field
from typing import Callable, Optional

# ---- NBS バニラ楽器インデックス ----
HARP, BASS, BASS_DRUM, SNARE, CLICK, GUITAR, FLUTE = 0, 1, 2, 3, 4, 5, 6
CHIME, XYLOPHONE, COW_BELL, BIT, BANJO, PLING = 8, 9, 11, 13, 14, 15
VANILLA_INSTRUMENTS = 16

# NBSキー = MIDIノート - 21。バニラ範囲は33〜57(F#3〜F#5)、拡張範囲は0〜87
KEY_OFFSET = 21
VANILLA_KEY_RANGE = (33, 57)
EXTENDED_KEY_RANGE = (0, 87)

# ドラムの固定キー(bass drum / snare / click / cow bell)
DRUM_KEY_BASS_DRUM, DRUM_KEY_SNARE, DRUM_KEY_CLICK, DRUM_KEY_COW_BELL = 45, 50, 54, 57

DRUM_CHANNEL = 9  # MIDIチャンネル10(0始まりで9)
SHORT_MAX = 65535
TEMPO_MAX = 32767  # NBSのテンポ値(tps x 100)の上限

DEFAULT_TEMPO_US = 500000  # 120BPM


class ConvertError(Exception):
    """利用者に見せるべき変換エラー(入力不正・上限超過など)。"""


@dataclass
class Options:
    tps: float = 20.0
    extended: bool = False
    no_drums: bool = False
    no_velocity: bool = False
    max_layers: int = 8
    name: Optional[str] = None
    author: str = ""

    def validate(self):
        if not (self.tps > 0) or math.floor(self.tps * 100 + 0.5) > TEMPO_MAX:
            raise ConvertError(f"tps は 0 より大きく 327 以下で指定してください: {self.tps}")
        if self.max_layers < 1:
            raise ConvertError(f"レイヤー上限は 1 以上で指定してください: {self.max_layers}")


@dataclass(frozen=True)
class Note:
    tick: int
    ch: int
    inst: int
    key: int
    vel: int
    slot: int = 0


@dataclass
class Result:
    out_path: str
    note_count: int
    layer_count: int
    song_length: int  # tick
    tps: float
    dropped: int = 0
    max_layers: int = 8

    @property
    def seconds(self) -> float:
        return self.song_length / self.tps


# ---------------------------------------------------------------- SMF 解析

@dataclass
class MidiData:
    division: int
    # (tick, 優先度, ch, data1, data2)。優先度 0 = プログラムチェンジ, 1 = Note On
    events: list = field(default_factory=list)
    tempos: list = field(default_factory=list)  # (tick, マイクロ秒/四分音符)


def _read_vlq(data: bytes, pos: int):
    value = 0
    for _ in range(4):
        if pos >= len(data):
            raise ConvertError("MIDIファイルが途中で終わっています")
        b = data[pos]
        pos += 1
        value = (value << 7) | (b & 0x7F)
        if not b & 0x80:
            return value, pos
    raise ConvertError("MIDIファイルのデルタタイムが不正です")


def parse_midi(data: bytes) -> MidiData:
    """SMF(形式0/1/2)を読み、プログラムチェンジ・Note On・テンポ変更だけを取り出す。"""
    if len(data) < 14 or data[:4] != b"MThd":
        raise ConvertError("標準MIDIファイル(.mid)ではありません")
    header_len, _fmt, ntrks, division = struct.unpack(">IHHH", data[4:14])
    if header_len < 6:
        raise ConvertError("MIDIヘッダーが不正です")
    if division == 0:
        raise ConvertError("MIDIの分解能(division)が0です")

    midi = MidiData(division=division)
    pos = 8 + header_len
    for _ in range(ntrks):
        # トラック以外のチャンクは読み飛ばす
        while pos + 8 <= len(data) and data[pos:pos + 4] != b"MTrk":
            pos += 8 + struct.unpack(">I", data[pos + 4:pos + 8])[0]
        if pos + 8 > len(data):
            break  # 宣言より少ないトラックしかないファイルは、読めた分だけ使う
        length = struct.unpack(">I", data[pos + 4:pos + 8])[0]
        start = pos + 8
        end = min(start + length, len(data))
        _parse_track(data, start, end, midi)
        pos = start + length
    return midi


def _parse_track(data: bytes, pos: int, end: int, midi: MidiData):
    tick = 0
    status = 0
    while pos < end:
        delta, pos = _read_vlq(data, pos)
        tick += delta
        if pos >= end:
            raise ConvertError("MIDIトラックが途中で終わっています")
        b = data[pos]
        if b == 0xFF:  # メタイベント
            if pos + 1 >= end:
                raise ConvertError("MIDIトラックが途中で終わっています")
            meta_type = data[pos + 1]
            length, pos = _read_vlq(data, pos + 2)
            body = data[pos:pos + length]
            pos += length
            if meta_type == 0x51 and length == 3:
                us = (body[0] << 16) | (body[1] << 8) | body[2]
                if us > 0:
                    midi.tempos.append((tick, us))
            elif meta_type == 0x2F:
                return
            status = 0  # メタ/SysExでランニングステータスは解除される
        elif b in (0xF0, 0xF7):  # SysEx
            length, pos = _read_vlq(data, pos + 1)
            pos += length
            status = 0
        else:
            if b & 0x80:
                status = b
                pos += 1
            elif status == 0:
                raise ConvertError("MIDIトラックのステータスバイトが不正です")
            kind = status & 0xF0
            ch = status & 0x0F
            n = 1 if kind in (0xC0, 0xD0) else 2
            if pos + n > end:
                raise ConvertError("MIDIトラックが途中で終わっています")
            d1 = data[pos]
            d2 = data[pos + 1] if n == 2 else 0
            pos += n
            if kind == 0xC0:
                midi.events.append((tick, 0, ch, d1, 0))
            elif kind == 0x90 and d2 > 0:
                midi.events.append((tick, 1, ch, d1, d2))
            # ベロシティ0のNote On、Note Off、その他は無視(ノートブロックに長さはない)


class TimeMap:
    """MIDI tick → 秒。PPQ(テンポ変更を反映)とSMPTE両対応。"""

    SMPTE_FPS = {24: 24.0, 25: 25.0, 29: 29.97, 30: 30.0}

    def __init__(self, division: int, tempos: list):
        self.smpte = bool(division & 0x8000)
        if self.smpte:
            fps = 256 - (division >> 8)
            if fps not in self.SMPTE_FPS:
                raise ConvertError(f"未対応のSMPTEフレームレートです: {fps}")
            self.ticks_per_second = self.SMPTE_FPS[fps] * (division & 0xFF)
            return
        self.resolution = division

        # tick順に並べ、同tickは後のものを採用(Pythonのソートは安定)
        points = [(0, DEFAULT_TEMPO_US)]
        for tick, us in sorted(tempos, key=lambda t: t[0]):
            if points[-1][0] == tick:
                points[-1] = (tick, us)
            else:
                points.append((tick, us))
        self.ticks = [p[0] for p in points]
        self.us = [p[1] for p in points]
        self.base = [0.0]
        for i in range(1, len(points)):
            self.base.append(self.base[-1]
                             + (self.ticks[i] - self.ticks[i - 1]) * self.us[i - 1] / self.resolution)

    def seconds(self, tick: int) -> float:
        if self.smpte:
            return tick / self.ticks_per_second
        i = bisect_right(self.ticks, tick) - 1
        return (self.base[i] + (tick - self.ticks[i]) * self.us[i] / self.resolution) / 1_000_000.0


# ---------------------------------------------------------------- 音符の変換規則

def _round(x: float) -> int:
    """四捨五入(0.5は切り上げ)。Pythonのround()は偶数丸めなので使わない。"""
    return math.floor(x + 0.5)


def fold_key(key: int, extended: bool) -> int:
    """NBSキーを指定範囲に12半音単位で折り返す。"""
    lo, hi = EXTENDED_KEY_RANGE if extended else VANILLA_KEY_RANGE
    while key < lo:
        key += 12
    while key > hi:
        key -= 12
    return key


def gm_to_instrument(program: int) -> int:
    """GMプログラム番号(0始まり)をバニラ楽器にマップする。"""
    if program <= 7:
        return HARP
    if program <= 11:
        return CHIME
    if program <= 15:
        return XYLOPHONE
    if program <= 23:
        return PLING
    if program <= 31:
        return GUITAR
    if program <= 39:
        return BASS
    if program <= 71:
        return HARP
    if program <= 79:
        return FLUTE
    if program <= 87:
        return BIT
    if program <= 95:
        return PLING
    if program <= 103:
        return CHIME
    if program <= 111:
        return BANJO
    return COW_BELL


def drum_inst_key(note: int):
    """チャンネル10のノート番号から (楽器, 固定キー) を決める(粗い割り当て)。"""
    if note in (35, 36, 41, 43, 45, 47, 48, 50):
        return BASS_DRUM, DRUM_KEY_BASS_DRUM
    if note in (38, 39, 40):
        return SNARE, DRUM_KEY_SNARE
    if note in (56, 58, 67, 68):
        return COW_BELL, DRUM_KEY_COW_BELL
    return CLICK, DRUM_KEY_CLICK


def build_notes(midi: MidiData, opt: Options):
    """MIDIイベントをNBSのノート列にする。戻り値: (ノート一覧, 最終tick)。"""
    time_map = TimeMap(midi.division, midi.tempos)
    # 同tickではプログラムチェンジをNote Onより先に処理する
    events = sorted(midi.events, key=lambda e: (e[0], e[1]))

    program = [0] * 16
    seen = set()
    notes = []
    last_tick = -1
    for tick_midi, prio, ch, d1, d2 in events:
        if prio == 0:
            program[ch] = d1
            continue
        if ch == DRUM_CHANNEL:
            if opt.no_drums:
                continue
            inst, key = drum_inst_key(d1)
        else:
            inst = gm_to_instrument(program[ch])
            key = fold_key(d1 - KEY_OFFSET, opt.extended)

        tick = _round(time_map.seconds(tick_midi) * opt.tps)
        if tick >= SHORT_MAX:
            raise ConvertError(f"曲長がNBSの上限({SHORT_MAX} tick)を超えます。tps を小さくしてください")

        # 同一tick・同一チャンネル・同一楽器・同一キーは1つにまとめる
        ident = (tick, ch, inst, key)
        if ident in seen:
            continue
        seen.add(ident)
        vel = 100 if opt.no_velocity else max(1, _round(d2 * 100.0 / 127.0))
        notes.append(Note(tick, ch, inst, key, vel))
        last_tick = max(last_tick, tick)
    return notes, last_tick


def assign_layers(notes: list, max_layers: int):
    """同tick・同チャンネルの重なり(和音)を追加スロットへ分ける。戻り値: (配置済み, 破棄数)。"""
    notes = sorted(notes, key=lambda n: (n.tick, n.ch, n.key))
    placed = []
    dropped = 0
    prev = None
    slot = 0
    for n in notes:
        if (n.tick, n.ch) == prev:
            slot += 1
        else:
            slot = 0
            prev = (n.tick, n.ch)
        if slot >= max_layers:
            dropped += 1
            continue
        placed.append(Note(n.tick, n.ch, n.inst, n.key, n.vel, slot))
    return placed, dropped


# ---------------------------------------------------------------- NBS v5 書き出し

def _b(v: int) -> bytes:
    return struct.pack("<B", v)


def _s(v: int) -> bytes:
    return struct.pack("<H", v)


def _i(v: int) -> bytes:
    return struct.pack("<I", v)


def _str(v: str) -> bytes:
    raw = v.encode("utf-8")
    return _i(len(raw)) + raw


def build_nbs(opt: Options, song_name: str, import_name: str, placed: list,
              layers: list, song_length: int) -> bytes:
    """layers は (チャンネル, スロット) の昇順リスト。"""
    layer_index = {key: i for i, key in enumerate(layers)}
    out = bytearray()

    # ヘッダー
    out += _s(0)                              # 新形式マーカー
    out += _b(5)                              # バージョン
    out += _b(VANILLA_INSTRUMENTS)            # バニラ楽器数
    out += _s(song_length)                    # 曲長(最終tick + 1)
    out += _s(len(layers))                    # レイヤー数
    out += _str(song_name)                    # 曲名
    out += _str(opt.author)                   # 作者
    out += _str("")                           # 原作者
    out += _str("")                           # 説明
    out += _s(_round(opt.tps * 100))          # テンポ(tps x 100)
    out += _b(0) + _b(10) + _b(4)             # オートセーブ / 間隔 / 拍子
    out += _i(0) * 5                          # 作業時間・左クリック・右クリック・追加/削除ブロック
    out += _str(import_name)                  # インポート元ファイル名
    out += _b(0) + _b(0) + _s(0)              # ループ / 最大ループ数 / ループ開始tick

    # ノートブロック: tick → レイヤーの順。差分で記録する
    ordered = sorted(placed, key=lambda n: (n.tick, layer_index[(n.ch, n.slot)]))
    cur_tick = -1
    cur_layer = -1
    for n in ordered:
        layer = layer_index[(n.ch, n.slot)]
        if n.tick != cur_tick:
            if cur_tick >= 0:
                out += _s(0)                  # 前tickのレイヤー終端
            out += _s(n.tick - cur_tick)
            cur_tick = n.tick
            cur_layer = -1
        out += _s(layer - cur_layer)
        cur_layer = layer
        out += _b(n.inst) + _b(n.key) + _b(n.vel)
        out += _b(100)                        # パン(100=中央)
        out += _s(0)                          # 微調ピッチ
    out += _s(0)                              # 最後のtickのレイヤー終端
    out += _s(0)                              # tick差0で全体終了

    # レイヤー
    for ch, slot in layers:
        out += _str(f"Ch{ch + 1}" + (f" #{slot + 1}" if slot > 0 else ""))
        out += _b(0) + _b(100) + _b(100)      # ロック / 音量 / ステレオ(中央)

    out += _b(0)                              # カスタム楽器なし
    return bytes(out)


# ---------------------------------------------------------------- 変換本体

def default_output_path(input_path: str) -> str:
    base, _ = os.path.splitext(input_path)
    return base + ".nbs"


def convert(input_path: str, output_path: Optional[str] = None, options: Optional[Options] = None,
            on_progress: Optional[Callable[[float], None]] = None) -> Result:
    """MIDIをNBSに変換して保存する。on_progress は 0.0〜1.0 の進み具合を受け取る。"""
    opt = options or Options()
    opt.validate()
    notify = on_progress or (lambda _p: None)

    if not os.path.isfile(input_path):
        raise ConvertError(f"入力ファイルが見つかりません: {input_path}")
    with open(input_path, "rb") as f:
        data = f.read()

    notify(0.1)
    midi = parse_midi(data)
    notify(0.3)
    notes, last_tick = build_notes(midi, opt)
    if not notes:
        raise ConvertError("変換できる音符がありません")
    notify(0.6)

    placed, dropped = assign_layers(notes, opt.max_layers)
    # 使われている (チャンネル, スロット) だけをレイヤーにする
    layers = sorted({(n.ch, n.slot) for n in placed})
    if len(layers) > SHORT_MAX:
        raise ConvertError("レイヤー数がNBSの上限を超えます")

    file_name = os.path.basename(input_path)
    song_name = opt.name if opt.name else os.path.splitext(file_name)[0]
    nbs = build_nbs(opt, song_name, file_name, placed, layers, last_tick + 1)
    notify(0.85)

    out_path = output_path or default_output_path(input_path)
    with open(out_path, "wb") as f:
        f.write(nbs)
    notify(1.0)

    return Result(out_path=out_path, note_count=len(placed), layer_count=len(layers),
                  song_length=last_tick + 1, tps=opt.tps, dropped=dropped, max_layers=opt.max_layers)


# ---------------------------------------------------------------- コマンドライン

def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        prog="converter.py", description="標準MIDIファイル(.mid)を NBS v5 (.nbs) に変換します")
    p.add_argument("input", help="入力MIDIファイル")
    p.add_argument("output", nargs="?", help="出力NBSファイル(省略時は入力と同じフォルダに同名で作成)")
    p.add_argument("--tps", type=float, default=20.0, help="NBSのtick/秒 (既定 20。レッドストーン再生用は10)")
    p.add_argument("--extended", action="store_true", help="キー0〜87のまま使い、折り返しをしない")
    p.add_argument("--no-drums", action="store_true", help="チャンネル10のパーカッションを除外")
    p.add_argument("--no-velocity", action="store_true", help="ベロシティを無視して全音100%%")
    p.add_argument("--max-layers", type=int, default=8, help="チャンネルあたりのレイヤー上限 (既定 8)")
    p.add_argument("--name", help="曲名 (既定 入力ファイル名)")
    p.add_argument("--author", default="", help="作者名 (既定 空)")
    a = p.parse_args(argv)

    opt = Options(tps=a.tps, extended=a.extended, no_drums=a.no_drums, no_velocity=a.no_velocity,
                  max_layers=a.max_layers, name=a.name, author=a.author)
    try:
        r = convert(a.input, a.output, opt)
    except (ConvertError, OSError) as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 1
    print(f"出力: {os.path.abspath(r.out_path)}")
    print(f"ノート数: {r.note_count}")
    print(f"レイヤー数: {r.layer_count}")
    print(f"曲長: {r.song_length} tick ({r.seconds:.2f} 秒)")
    if r.dropped:
        print(f"レイヤー上限(--max-layers {r.max_layers})を超えたため破棄した音: {r.dropped}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
