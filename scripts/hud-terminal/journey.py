#!/usr/bin/env python3
"""Work the Binnacle HUD panel in a real terminal and say PASS or FAIL for each promise.

    python scripts/hud-terminal/journey.py --out <new folder> [--claude claude] [--steps 1,2,3]

It opens Claude Code in its own window (Windows Terminal with PowerShell on Windows, tmux elsewhere), with its own
settings folder and a stand-in model API, so it uses no plan, no login and nothing of yours. It types keys, reads the
screen back, and reads the requests Claude Code sent. The evidence stays in the folder: screens.txt, api/, result.txt.

The stand-in never raises a heads-up, so this covers the Auto-route switch and not a note's delivery.
"""
import argparse, json, os, re, shlex, shutil, socket, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
MOD = HERE.parents[1] / "mods" / "binnacle-hud"
WINDOWS = os.name == "nt"
# Seconds between typed keys: quicker than a person, as a dictation or typing tool is. The field once lost letters at this speed.
KEY_GAP = 0.01
KEYS = {"Enter": (13, "\r"), "Tab": (9, "\t"), "Escape": (27, "\x1b"), "Up": (38, "\0"), "Down": (40, "\0"), "Backspace": (8, "\b"),
        "ctrl+x": (88, "\x18"), "ctrl+u": (85, "\x15")}


def newest_powershell():
    """PowerShell 7 as the Microsoft Store installs it, else the one on the path, else Windows PowerShell 5.1."""
    store = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/WindowsApps/pwsh.exe"
    return str(store) if os.path.lexists(store) else shutil.which("pwsh") or "powershell.exe"


class Tmux:
    def __init__(self, name, cols, rows, script, shell):
        self.t, self.typist = name, None
        subprocess.run(["tmux", "new-session", "-d", "-s", name, "-x", str(cols), "-y", str(rows), f"sh '{script}'"], check=True)

    def key(self, name):
        name = {"Backspace": "BSpace", "ctrl+x": "C-x", "ctrl+u": "C-u"}.get(name, name)
        subprocess.run(["tmux", "send-keys", "-t", self.t, name], check=True)

    def text(self, s, gap=KEY_GAP):
        # One long-lived client, so the gap between keys is the one asked for and not the cost of starting tmux.
        if not self.typist:
            self.typist = subprocess.Popen(["tmux", "-C", "attach", "-f", "ignore-size", "-t", self.t], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, text=True)
            time.sleep(0.5)
        if not gap:  # one write, so nothing can happen between two keys
            subprocess.run(["tmux", "send-keys", "-t", self.t, "-H", *(f"{ord(c):x}" for c in s)], check=True)
            return
        for ch in s:
            self.typist.stdin.write(f"send-keys -t {self.t} -H {ord(ch):x}\n")
            self.typist.stdin.flush()
            time.sleep(gap)

    def screen(self):
        return subprocess.run(["tmux", "capture-pane", "-p", "-t", self.t], capture_output=True, text=True, encoding="utf-8").stdout.split("\n")

    def size(self, cols, rows):
        subprocess.run(["tmux", "resize-window", "-t", self.t, "-x", str(cols), "-y", str(rows)], check=True)

    def photo(self, path):
        pass

    def coloured(self, path):
        out = subprocess.run(["tmux", "capture-pane", "-e", "-p", "-t", self.t], capture_output=True, text=True).stdout
        return bool(re.search(r"\x1b\[[0-9;]*\b(38|3[1-6]|9[1-6])\b", out))

    def close(self):
        if self.typist:
            self.typist.kill()
        subprocess.run(["tmux", "kill-session", "-t", self.t], capture_output=True)


# Never handed on to the test window. An agent's shell often has NO_COLOR=1, which draws the whole window grey.
NOT_OURS = "^(CLAUDE|ANTHROPIC|OTEL|(NO_COLOR|FORCE_COLOR|COLORTERM|TERM|CI)$)"


class WindowsTerminal:
    """Reads and types through the console Windows Terminal is showing, so it needs no focus and never types elsewhere."""

    def __init__(self, name, cols, rows, script, shell):
        import ctypes
        from ctypes import wintypes as w
        self.c, self.name = ctypes, name
        pidfile = Path(script).with_suffix(".pid")
        pidfile.unlink(missing_ok=True)
        subprocess.Popen(["wt.exe", "-w", name, "--size", f"{cols},{rows}", "new-tab", "--title", name, "--suppressApplicationTitle",
                          shell, *(["/c"] if script.suffix == ".cmd" else ["-NoLogo", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File"]), str(script)])
        for _ in range(100):
            if pidfile.exists() and pidfile.read_text().strip():
                break
            time.sleep(0.2)
        self.pid = int(pidfile.read_text().strip())
        k = self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateFileW.restype = w.HANDLE
        k.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]
        k.CloseHandle.argtypes = [w.HANDLE]

        class Info(ctypes.Structure):
            _fields_ = [("size", w._COORD), ("cursor", w._COORD), ("attr", w.WORD), ("win", w.SMALL_RECT), ("max", w._COORD)]

        class Key(ctypes.Structure):
            _fields_ = [("down", w.BOOL), ("repeat", w.WORD), ("vk", w.WORD), ("scan", w.WORD), ("ch", w.WCHAR), ("state", w.DWORD)]

        class Record(ctypes.Structure):
            _fields_ = [("type", w.WORD), ("key", Key)]

        self.Info, self.Record = Info, Record
        k.GetConsoleScreenBufferInfo.argtypes = [w.HANDLE, ctypes.POINTER(Info)]
        k.ReadConsoleOutputCharacterW.argtypes = [w.HANDLE, w.LPWSTR, w.DWORD, w._COORD, ctypes.POINTER(w.DWORD)]
        k.WriteConsoleInputW.argtypes = [w.HANDLE, ctypes.POINTER(Record), w.DWORD, ctypes.POINTER(w.DWORD)]
        k.FreeConsole()
        if not k.AttachConsole(self.pid):
            raise OSError(ctypes.get_last_error(), "could not attach to the test window's console")
        k.SetConsoleCtrlHandler(None, True)

    def _open(self, name):
        h = self.k.CreateFileW(name, 0xC0000000, 3, None, 3, 0, None)
        if h in (None, self.c.c_void_p(-1).value):
            raise OSError(self.c.get_last_error(), f"could not open {name}")
        return h

    def _type(self, vk, ch):
        h = self._open("CONIN$")
        both = (self.Record * 2)()
        for i, down in enumerate((True, False)):
            both[i].type = 1
            both[i].key.down, both[i].key.repeat, both[i].key.vk, both[i].key.ch = down, 1, vk, ch
        n = self.c.c_ulong()
        ok = self.k.WriteConsoleInputW(h, both, 2, self.c.byref(n))
        self.k.CloseHandle(h)
        if not ok:
            raise OSError(self.c.get_last_error(), "could not type in the test window")

    def key(self, name):
        if name in KEYS:
            self._type(*KEYS[name])
        else:
            self.text(name)

    def text(self, s, gap=KEY_GAP):
        user32 = self.c.WinDLL("user32")
        for ch in s:
            self._type(user32.VkKeyScanW(self.c.c_wchar(ch)) & 0xFF, ch)
            time.sleep(gap)

    def screen(self):
        h, info = self._open("CONOUT$"), self.Info()
        self.k.GetConsoleScreenBufferInfo(h, self.c.byref(info))
        width, lines = info.size.X, []
        self.width = width
        for y in range(info.win.Top, info.win.Bottom + 1):
            buf, n = self.c.create_unicode_buffer(width + 1), self.c.c_ulong()
            at = type(info.size)(0, y)
            self.k.ReadConsoleOutputCharacterW(h, buf, width, at, self.c.byref(n))
            lines.append("".join(buf[i] for i in range(n.value)).replace("\0", " ").rstrip())
        self.k.CloseHandle(h)
        return lines

    def _window(self):
        w = self.c.WinDLL("user32").FindWindowW("CASCADIA_HOSTING_WINDOW_CLASS", self.name)
        if not w:
            raise OSError("the test window was not found by its own title")
        return w

    def size(self, cols, rows):
        from ctypes import wintypes as w
        user32, h, r = self.c.WinDLL("user32"), self._window(), w.RECT()
        for _ in range(8):  # a cell's size depends on the font, so step toward it
            now, wide = len(self.screen()), self.width
            if (now, wide) == (rows, cols):
                return
            user32.GetWindowRect(h, self.c.byref(r))
            tall, broad = r.bottom - r.top, r.right - r.left
            user32.SetWindowPos(h, None, 0, 0, int(broad + (cols - wide) * max(4, broad / (wide + 3))),
                                int(tall + (rows - now) * max(8, tall / (now + 3))), 0x0002 | 0x0004 | 0x0010)
            time.sleep(1)

    def photo(self, path):
        subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(HERE / "photo.ps1"), self.name, str(path)],
                       capture_output=True, creationflags=0x08000000)

    def coloured(self, path):
        """More colour in the picture than the cursor's one cell."""
        count = ("Add-Type -AssemblyName System.Drawing; $b = [Drawing.Bitmap]::FromFile($env:HUD_PNG); $n = 0; "
                 "for ($y = 0; $y -lt $b.Height; $y += 3) { for ($x = 0; $x -lt $b.Width; $x += 3) { $c = $b.GetPixel($x, $y); "
                 "if ([Math]::Max($c.R, [Math]::Max($c.G, $c.B)) - [Math]::Min($c.R, [Math]::Min($c.G, $c.B)) -gt 50) { $n++ } } }; $n")
        out = subprocess.run(["powershell.exe", "-NoProfile", "-Command", count], env={**os.environ, "HUD_PNG": str(path)},
                             capture_output=True, text=True, creationflags=0x08000000).stdout.strip()
        return out.isdigit() and int(out) > 120

    def close(self):
        # only the window this script opened: asked to close first, then its own process ended if it is still there
        self.k.FreeConsole()  # this script shares the window's console, and would be ended with it
        user32 = self.c.WinDLL("user32")
        window = user32.FindWindowW("CASCADIA_HOSTING_WINDOW_CLASS", self.name)
        if window:
            user32.PostMessageW(window, 0x0010, 0, 0)
            time.sleep(1.5)
        subprocess.run(["taskkill", "/PID", str(self.pid), "/T", "/F"], capture_output=True, creationflags=0x08000000)


class Run:
    def __init__(self, a):
        self.out = Path(a.out).resolve()
        if self.out.exists() and any(self.out.iterdir()):
            sys.exit(f"{self.out} is not empty; give a new folder")
        self.api, self.work, self.cfg = self.out / "api", self.out / "work", self.out / "config"
        for d in (self.api, self.work, self.cfg):
            d.mkdir(parents=True)
        (self.work / "README.txt").write_text("Scratch folder.\n")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        (self.cfg / "settings.json").write_text(json.dumps({"theme": getattr(a, "theme", "dark"), "tui": "fullscreen"}))
        here = str(self.work.resolve())
        trust = {"hasTrustDialogAccepted": True, "hasCompletedProjectOnboarding": True}
        (self.cfg / ".claude.json").write_text(json.dumps({"hasCompletedOnboarding": True, "projects": {here: trust, here.replace("\\", "/"): trust}}))
        self.claude, self.a, self.n, self.results = shutil.which(a.claude) or a.claude, a, 0, []
        self.server = subprocess.Popen([sys.executable, str(HERE / "stand_in_api.py"), str(self.api), str(self.port)],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.term = None

    def env(self):
        return {"CLAUDE_CONFIG_DIR": str(self.cfg), "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{self.port}", "ANTHROPIC_AUTH_TOKEN": "stand-in",
                "NO_PROXY": "127.0.0.1", "DISABLE_AUTOUPDATER": "1", "CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION": "false"}

    def start(self, extra=""):
        self.n += 1
        if WINDOWS and "cmd" in Path(self.a.shell).stem.lower():
            script = self.out / f"go{self.n}.cmd"
            find = "(Get-CimInstance Win32_Process -Filter ('ProcessId=' + $PID)).ParentProcessId"
            script.write_text("\r\n".join([
                "@echo off", "chcp 65001 >nul", *[f'set "{k}="' for k in os.environ if re.match(NOT_OURS, k.upper())],
                *[f'set "{k}={v}"' for k, v in self.env().items()], f'cd /d "{self.work}"', f'ver >> "{self.out / "result.txt"}"',
                f'powershell.exe -NoProfile -Command "{find}" > "{script.with_suffix(".pid")}"',
                f'"{self.claude}" --plugin-dir "{MOD}" ' + extra.replace("'", '"')]), encoding="utf-8")
        elif WINDOWS:
            script = self.out / f"go{self.n}.ps1"
            q = lambda s: "'" + str(s).replace("'", "''") + "'"
            script.write_text("\n".join([
                f"Get-ChildItem Env: | Where-Object Name -Match '{NOT_OURS}' | ForEach-Object {{ Remove-Item \"Env:$($_.Name)\" }}",
                *[f"$env:{k} = {q(v)}" for k, v in self.env().items()], f"Set-Location -LiteralPath {q(self.work)}",
                f"Set-Content -LiteralPath {q(script.with_suffix('.pid'))} -Value $PID",
                f"Add-Content -LiteralPath {q(self.out / 'result.txt')} -Value \"PowerShell $($PSVersionTable.PSVersion)\"", f"& {q(self.claude)} --plugin-dir {q(MOD)} {extra}"]), encoding="utf-8-sig")
        else:
            script = self.out / f"go{self.n}.sh"
            keep = {k: os.environ[k] for k in ("PATH", "HOME", "ANTHROPIC_BASE_URL", "NO_PROXY", "HTTPS_PROXY", "NODE_EXTRA_CA_CERTS", "SSL_CERT_FILE") if k in os.environ}
            pairs = " ".join(shlex.quote(f"{k}={v}") for k, v in {**keep, "TERM": "xterm-256color", "LANG": "C.UTF-8", **({"COLORTERM": "truecolor"} if getattr(self.a, "truecolor", False) else {}), **self.env()}.items())
            script.write_text(f"cd '{self.work}'; env -i {pairs} '{self.claude}' --plugin-dir '{MOD}' {extra}\nsleep 600\n")
        self.term = (WindowsTerminal if WINDOWS else Tmux)(f"hud-check-{os.getpid()}-{self.n}", 144, 50, script, self.a.shell)
        self.wait("Auto-route", 40, "the panel opens beside the chat")

    def screen(self):
        return "\n".join(self.term.screen())

    def panel(self):
        """The panel's side of the screen."""
        lines = self.term.screen()
        at = max((line.find("◆ Binnacle") for line in lines), default=-1)
        cut = self.cut = at - 2 if at > 0 else getattr(self, "cut", 97)
        return "\n".join(line[cut:].rstrip() for line in lines)

    def flat(self):
        return re.sub(r"\s+", " ", re.sub(r"[│╭╮╰╯─]", " ", self.panel()))

    def snap(self, name):
        with open(self.out / "screens.txt", "a", encoding="utf-8") as f:
            f.write(f"=== {name}\n{self.screen().rstrip()}\n")
        picture = self.out / f"{len(self.results):02d}-{re.sub('[^a-z0-9]+', '-', name.lower())}.png"
        self.term.photo(picture)
        if not WINDOWS:  # the colours as drawn, for measuring against a terminal's palette
            raw = subprocess.run(["tmux", "capture-pane", "-e", "-p", "-t", self.term.t], capture_output=True, text=True, encoding="utf-8").stdout
            picture.with_suffix(".ans").write_text(raw, encoding="utf-8")
        return picture

    def say(self, ok, what):
        self.results.append(ok)
        line = f"{'PASS' if ok else 'FAIL'}  {what}"
        print(line, flush=True)
        with open(self.out / "result.txt", "a", encoding="utf-8") as f:
            f.write(line + "\n")
        if not ok:
            self.snap(f"failed {what}")
        return ok

    def wait(self, words, seconds=8, what=None, where=None):
        end = time.time() + seconds
        while time.time() < end:
            if re.search(words, (where or self.flat)()):
                break
            time.sleep(0.3)
        ok = bool(re.search(words, (where or self.flat)()))
        return self.say(ok, what) if what else ok

    def keys(self, *names):
        for n in names:
            self.term.key(n)
            time.sleep(0.8)

    def type(self, s):
        self.term.text(s)
        time.sleep(0.6)

    def hud(self):
        """The keys go to the panel's field. /hud needs an empty prompt, so stop before sending anything else."""
        self.type("/hud")
        time.sleep(0.3)
        if self.left() != "/hud":  # a hint Claude Code shows in an empty prompt goes away as you type
            raise RuntimeError(f"Claude's prompt was not empty: {self.left()[:60]}")
        self.keys("Enter")
        self.wait("typing to your Log")

    def clear(self):
        """Empty Claude's prompt box, so nothing left in it is sent with the next message."""
        for _ in range(12):
            if not self.left():
                return
            self.term.key("ctrl+u")
            self.term.key("Backspace")
            time.sleep(0.4)

    def left(self):
        return re.sub(r"[─❯\s]", "", self.prompt())

    def rules(self, *r):
        (self.api / "rules.json").write_text(json.dumps(list(r)))

    def requests(self):
        return [json.loads(f.read_text()) for f in sorted(self.api.glob("req-*.json"))]

    def main(self):
        """Requests of the conversation itself, not a title or a side question."""
        return [q for q in self.requests() if any(t.get("name") == "AskUserQuestion" for t in q.get("tools") or [])]

    def ask(self, s):
        before = len(self.main())
        self.type(s)
        self.keys("Enter")
        end = time.time() + 25
        while time.time() < end and len(self.main()) == before:
            time.sleep(0.3)
        time.sleep(2)
        return self.main()[-1]

    def prompt(self):
        """What is in Claude's prompt box."""
        left = "\n".join(line[:self.cut] for line in self.term.screen())
        rules = [m.start() for m in re.finditer(r"(?m)^─{20,}", left)]
        return left[rules[-2]:rules[-1]] if len(rules) > 1 else ""


# The first Claude Code that sends a mod's instructions on, and the first that scrolls one part of a panel.
MEMORY_SINCE = (2, 1, 299)
SCROLL_SINCE = (2, 1, 337)


def in_system(q, s):
    return json.dumps(q.get("system"), ensure_ascii=False).count(s) + sum(json.dumps(m, ensure_ascii=False).count(s) for m in q["messages"] if m["role"] == "system")


def in_talk(q, s):
    return sum(json.dumps(m, ensure_ascii=False).count(s) for m in q["messages"] if m["role"] != "system")


def step1(r):
    """Keep a thought while Claude works."""
    r.rules({"last": "take your time", "main": True, "text": "finished replying", "delay": 14, "once": True}, {"text": "ok"})
    r.snap("nothing sent, field resting")
    r.type("please take your time")
    r.keys("Enter")
    time.sleep(2)
    r.hud()
    r.snap("field focused")
    r.type("PELICAN thought kept meanwhile")
    r.keys("Enter")
    r.wait("1 kept", 5, "1. a thought is kept while Claude is replying")
    r.say("PELICAN thought kept meanwhile" in r.flat(), "1. fast typing loses no letter")
    r.say("finished replying" not in r.screen(), "1. Claude was still replying when it was kept")
    r.wait("finished replying", 25, "1. the reply finishes undisturbed", r.screen)
    for t in ("second thought", "third thought"):
        r.type(t)
        r.keys("Enter")
    r.wait("3 kept", 5, "1. the panel keeps the keys for the next thought")
    r.term.text("quail kept first\rrobin typed straight on")
    r.wait("4 kept", 5)
    r.say("quail kept first" in r.flat() and "›: robin typed straight on" in r.flat(), "1. typing straight after Enter loses no letter of either thought")
    for _ in "robin typed straight on":
        r.term.key("Backspace")
    # The next thought starts in the same breath as Enter: no gap at all, then one a rolling hand can make.
    for n, gap, a, b in (("6 kept", 0, "SWIFT one", "WREN two"), ("8 kept", 0.003, "FINCH three", "STORK four")):
        r.term.text(f"{a}\r{b}", gap)
        r.wait(f"›: {b} ", 3, f"1. {gap * 1000:.0f} ms after Enter, the field shows only the new letters")
        r.keys("Enter")
        r.wait(n, 5)
        r.say(all(re.search(rf"\d\d:\d\d {x} ", r.flat()) for x in (a, b)), f"1. {gap * 1000:.0f} ms after Enter, they are a thought of their own")
    r.keys("Escape")
    r.ask("a later message")
    r.say(all("PELICAN" not in json.dumps(q) for q in r.requests()), "1. the thought is in no request, then or later")


def step2(r):
    """Use a thought next: review, pick an older one, copy it after a draft, mark it handled, undo."""
    r.type("my own draft")
    sent = len(r.requests())
    # /hud needs an empty prompt, so the panel is opened from the keyboard the way Claude Code gives: ctrl+x, tab
    r.term.key("ctrl+x")
    r.keys("Tab")
    r.wait("typing to your Log", 4) or r.keys("Tab")
    r.keys("Tab", "l", *"k" * 7)
    r.wait(r"› \d\d:\d\d PELICAN", 5, "2. Older reaches the oldest thought in the open Log")
    r.keys("c")
    r.wait("Added after what was in your prompt", 6, "2. the panel says the thought went after your draft, not sent")
    p = re.sub(r"\s+", " ", r.prompt())
    r.say("my own draft" in p and "PELICAN" in p and p.index("my own draft") < p.index("PELICAN"), "2. the prompt holds your draft, then the thought")
    r.say(len(r.requests()) == sent, "2. nothing was sent")
    r.snap("copied after a draft")
    r.clear()
    r.hud()
    r.keys("Tab", "x")
    r.wait("Undo handled", 5, "2. the thought is marked handled, and Undo is offered")
    r.keys("l")
    r.wait("8 kept", 5)
    if r.version >= SCROLL_SINCE:
        r.say("PELICAN" not in r.flat(), "2. the short list leaves it out")
    else:
        print("SKIP  2. the short list leaves it out: this Claude Code cannot scroll a list, so the panel always shows the whole Log")
    r.keys("l")
    r.wait("PELICAN", 5, "2. Review still shows it")
    r.keys(*"k" * 7, "x")
    r.wait("Mark handled", 5, "2. Undo brings it back")
    r.keys("l", "Escape")


def step3(r):
    """Memory: draft, cancel, send, change, withdraw, each read from the next request."""
    r.hud()
    r.type("say HERON at the end")
    r.keys("Tab", "a")
    r.wait("Draft, not sent", 5, "3. a drafted line says it is not sent")
    r.snap("draft, not sent")
    r.keys("s")
    if r.version < MEMORY_SINCE:
        r.wait("Memory needs Claude Code 2.1.299 or later", 6, "3. this Claude Code leaves Memory out of its requests, and the panel says so instead of asking")
        r.snap("memory refused")
        r.keys("Escape")
        q = r.ask("after the refusal")
        r.say(in_system(q, "HERON") == 0 and in_talk(q, "HERON") == 0 and "Active in Claude" not in r.flat(), "3. the line is in no request and the panel never says active")
        return
    r.wait("Memory for Claude", 6, "3. Send shows the lines and asks", r.screen)
    r.snap("send question")
    r.keys("Escape")
    r.wait("Draft, not sent", 6, "3. leaving the question keeps the draft unsent")
    r.say(in_system(r.ask("before send"), "HERON") == 0, "3. the draft is not in the next request")
    r.hud()
    r.keys("Tab", "s")
    r.wait("Memory for Claude", 6, None, r.screen)
    r.keys("Enter")
    r.wait("Approved · applies on your next message", 6, "3. after Send it says approved, not active")
    r.snap("approved, pending")
    q = r.ask("after send")
    r.say(in_system(q, "HERON") == 1 and in_talk(q, "HERON") == 0, "3. the line is in the next request's instructions once, and not in the talk")
    r.wait("Active in Claude since", 6, "3. only then the panel says active")
    r.snap("active")
    r.hud()
    r.type("CRANE line")
    r.keys("Tab", "a")
    r.wait("Your unsent draft", 5, "3. a changed draft is shown apart from what Claude has")
    r.snap("active and unsent draft")
    r.keys("Escape")
    q = r.ask("changed, not sent")
    r.say(in_system(q, "HERON") == 1 and in_system(q, "CRANE") == 0, "3. Claude keeps the old line and does not get the new one")
    r.hud()
    r.keys("Tab", "w")
    r.wait("Take these instructions away", 6, "3. Withdraw asks first and says what leaves", r.screen)
    r.keys("Enter")
    r.wait("leaves with your next message", 6, "3. withdrawn says it leaves with your next message")
    r.snap("withdrawn, pending")
    q = r.ask("after withdraw")
    r.say(in_system(q, "HERON") == 0, "3. the line is gone from the next request's instructions")


def step4(r):
    """Auto-route is off on a new install, and the switch works both ways and says so."""
    r.say("Auto-route OFF" in r.flat(), "4. a new install starts with Auto-route OFF")
    r.hud()
    r.keys("Tab", "r")
    r.wait("Auto-route ON", 5, "4. r turns it ON")
    r.snap("auto-route on")
    r.keys("r")
    r.wait("Auto-route OFF", 5, "4. r turns it OFF again")
    r.snap("auto-route off")
    r.keys("r")
    r.wait("Auto-route ON", 5)
    r.keys("Escape")


def step5(r):
    """A long Log in a short window keeps the field and its keys."""
    if r.version < SCROLL_SINCE:
        print("SKIP  5. a long Log in a short window: this Claude Code cannot scroll part of the panel")
        return
    r.hud()
    for i in range(4, 15):
        r.type(f"thought number {i}")
        r.keys("Enter")
    r.keys("Tab", "l")
    for n in (24, 20, 16, 12):
        r.term.size(144, n)
        time.sleep(1.5)
        have, s = len([1 for _ in r.term.screen()]), r.flat()
        r.say("a thought for later" in s and "Copy to prompt" in s, f"5. the field and its keys are on screen in a {n}-row window")
        r.snap(f"{n} rows")
    r.keys("k", "k", "k")
    r.term.size(144, 16)
    time.sleep(1.5)
    r.wait(r"› \d\d:\d\d thought", 5, "5. the picked thought scrolls into view")
    r.term.size(144, 50)
    time.sleep(1.5)
    r.keys("l", "Escape")


def step6(r):
    """A resumed session does not claim to know its Memory, and the switch is remembered."""
    r.hud()
    if r.version >= MEMORY_SINCE:
        r.type("say EGRET")
        r.keys("Tab", "a", "s")
        r.wait("Memory for Claude", 6, None, r.screen)
        r.keys("Enter")
    else:
        r.keys("Escape")
    r.ask("with egret")
    r.term.close()
    time.sleep(2)
    r.start("--continue")
    if r.version >= MEMORY_SINCE:
        r.wait("Previous Memory unverified", 10, "6. a resumed session says its Memory is unverified")
    else:
        r.wait("Auto-route", 10)
    r.say("Auto-route ON" in r.flat(), "6. the switch kept your choice")
    r.snap("resumed")


STEPS = {"1": step1, "2": step2, "3": step3, "4": step4, "5": step5, "6": step6}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--out", required=True)
    p.add_argument("--claude", default="claude")
    p.add_argument("--shell", default=newest_powershell(), help="Windows: the shell the window runs, such as powershell.exe for 5.1, or cmd.exe")
    p.add_argument("--steps", default="1,2,3,4,5,6")
    p.add_argument("--truecolor", action="store_true", help="Linux and macOS: draw 24-bit colour, as Windows Terminal does, so the captures hold the exact colours")
    p.add_argument("--theme", default="dark", help="Claude Code's theme for the run: dark, light, dark-daltonized, light-daltonized, dark-ansi or light-ansi")
    a = p.parse_args()
    r = Run(a)
    try:
        version = subprocess.run([r.claude, "--version"], capture_output=True, text=True).stdout.strip()
        head = subprocess.run(["git", "-C", str(MOD), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        (r.out / "result.txt").write_text(f"Claude Code {version}; {sys.platform}; repository {head or 'unknown'}\n", encoding="utf-8")
        r.version = tuple(int(n) for n in re.findall(r"\d+", version)[:3])
        r.rules({"text": "ok"})
        r.start()
        for s in a.steps.split(","):
            STEPS[s](r)
    finally:
        if r.term:
            r.term.close()
        r.server.terminate()
    print(f"{sum(r.results)} passed, {len(r.results) - sum(r.results)} failed. Evidence: {r.out}")
    return 0 if all(r.results) else 1


if __name__ == "__main__":
    sys.exit(main())
