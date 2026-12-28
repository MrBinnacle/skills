#!/usr/bin/env python3
"""One continuous session with the Binnacle HUD in a real terminal, with the real model and real heads-ups.

    python scripts/hud-terminal/session.py --out <new folder> [--claude claude] [--config <signed-in settings folder>]

It uses your Claude plan: three small jobs and a few one-word messages on the small model. `journey.py` covers the panel
without a plan; this covers what a stand-in cannot: typing while a real agent works, a real heads-up held, handed over,
dismissed, sent on its own, and left to Claude Code's own auto-send. Use a folder whose parent Claude Code already trusts.

It runs a renamed copy of this repository's panel, loads none of your own settings, plugins or hooks, and changes none.
Every check reads the screen or the requests Claude Code logged. The folder keeps screens.txt, result.txt, a picture of
the test window at each change (Windows), and requests/, which holds whole conversations: only counts should leave it.
"""
import argparse, json, os, re, shutil, subprocess, sys, time
from pathlib import Path

import journey as j

NAME = "binnacle-hud-next"
MODEL = "haiku"
# A small shop with four planted faults, one for each job, because Claude Code never repeats a note. It is in Perl, because Claude
# Code offers to install a language plugin when it meets Python or TypeScript, and that question takes the keys.
FILES, JOBS = (json.loads((Path(__file__).parent / "jobs.json").read_text(encoding="utf-8"))[k] for k in ("files", "jobs"))
OK = "Reply with only the word ok"
BY_HUD = "offers this note, quoted as JSON data"  # how the HUD words a note it hands over
BY_HOST = "Here is a note offered by a side agent"  # how Claude Code words one it sends itself


class Session(j.Run):
    def __init__(self, a):
        super().__init__(a)
        self.server.terminate()  # no stand-in: the model is real
        self.log = self.out / "requests"
        self.log.mkdir()
        for name, text in FILES.items():
            f = self.work / name
            f.parent.mkdir(exist_ok=True)
            f.write_text(text, encoding="utf-8")
        mod = self.out / NAME
        for part in (".claude-plugin", "hooks", "types"):
            shutil.copytree(j.MOD / part, mod / part)
        # Its own name, so an installed Binnacle HUD and its saved switch are not touched.
        for part in (".claude-plugin/plugin.json", "hooks/register.tsx", "types/index.d.ts"):
            f = mod / part
            f.write_text(re.sub(r"binnacle-hud(?!/)(?=['\".])", NAME, f.read_text(encoding="utf-8")), encoding="utf-8", newline="\n")
        j.MOD = mod
        (self.out / "settings.json").write_text(json.dumps({
            "tui": "fullscreen", "theme": "dark", "claudeMdExcludes": ["**/CLAUDE.md"],  # a folder above may hold one
            "enabledPlugins": {"cc-plugin-you-should-know@builtin": True}}))
        self.more = {}

    def env(self):
        own = {"CLAUDE_CONFIG_DIR": str(Path(self.a.config).resolve())} if self.a.config else {}
        return {**own, "DISABLE_AUTOUPDATER": "1", "CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION": "false", "CLAUDE_CODE_ENABLE_TELEMETRY": "1",
                # Without it the side agent stays quiet for half an hour or more after its last note, in any session.
                "CLAUDE_CODE_YOU_SHOULD_KNOW_DEBUG": "1",
                "OTEL_LOG_RAW_API_BODIES": f"file:{self.log}", **self.more}

    def open(self, extra=""):
        self.start(f"--settings '{self.out / 'settings.json'}' --setting-sources project --strict-mcp-config --permission-mode default --model {MODEL} "
                   f"'--disallowedTools=Bash,PowerShell,Edit,Write' {extra}")
        if "Auto-route" not in self.flat():
            raise RuntimeError("the panel did not open; see screens.txt")

    def main(self):
        """The conversation's own requests, oldest first, each with everything Claude had when it was sent.

        A request can say "continue from message X" and carry only what is new. It is given back the instructions and
        messages it continues from, so "not in the request" cannot pass only because the text was not repeated."""
        found, by_message = [], {}
        index = self.log / "index.jsonl"
        for line in index.read_text(encoding="utf-8").splitlines() if index.exists() else []:
            row = json.loads(line)
            if row["query_source"] != "repl_main_thread":
                continue
            f = Path(row["request_file"])
            q = json.loads((f if f.is_absolute() else self.log / f).read_text(encoding="utf-8"))
            thread = q.get("thread") or {}
            link = thread.get("previous_message_id") if thread.get("type") == "continue" else q.get("previous_message_id")  # 2.1.357 uses both
            if link:
                before = by_message[link]  # not in the log: stop here, never count half a conversation as whole
                as_list = lambda v: v if isinstance(v, list) else [v] if v else []
                q["system"] = as_list(before.get("system")) + as_list(q.get("system"))
                q["messages"] = before["messages"] + q["messages"]
            by_message[row.get("message_id")] = q
            found.append(q)
        return found

    def requests(self):
        return [json.loads(f.read_text(encoding="utf-8")) for f in self.log.glob("*.request.json")]

    def anywhere(self, s):
        return sum(json.dumps(q, ensure_ascii=False).count(s) for q in self.requests())

    def busy(self):
        return re.search(r"esc to interrupt|… \(", self.screen())

    def settle(self, seconds=120):
        end, quiet = time.time() + seconds, 0
        while time.time() < end and quiet < 3:
            time.sleep(1)
            quiet = 0 if self.busy() else quiet + 1
        return quiet >= 3

    def tell(self, s):
        """Send Claude a message and answer the first request that carries it."""
        before = len(self.main())
        self.type(s)
        self.keys("Enter")
        end = time.time() + 40
        while time.time() < end and len(self.main()) == before:
            time.sleep(0.5)
        self.settle(60)
        if len(self.main()) == before:
            raise RuntimeError("Claude Code sent no request; is this settings folder signed in? See screens.txt")
        return self.main()[before]

    def job(self, n):
        self.type(JOBS[n])
        self.keys("Enter")

    def remark(self, text):
        """Something seen that no promise of the panel rests on."""
        print(f"SEEN  {text}", flush=True)
        with open(self.out / "result.txt", "a", encoding="utf-8") as f:
            f.write(f"SEEN  {text}\n")

    def back(self):
        """To the panel from a prompt that holds text: the chord Claude Code gives for it."""
        self.term.key("ctrl+x")
        self.keys("Tab")
        self.wait("typing to your Log", 3) or self.keys("Tab")

    def handed(self, words):
        """How many messages in the conversation so far carry a note, worded this way."""
        return sum(words in json.dumps(m, ensure_ascii=False) for m in self.main()[-1]["messages"])

    def note(self, seconds=100):
        """Waits for the next real note and answers whether one came. The panel numbers them, newest last."""
        had, end = self.notes, time.time() + seconds
        while time.time() < end:
            m = re.search(r"Heads-ups (\d+) (?:of (\d+) not sent|this session)", self.flat())
            if m and int(m[2] or m[1]) > had:
                self.notes = int(m[2] or m[1])
                return True
            time.sleep(1)
        return False


    def more_work(self, minutes=12):
        """Gives Claude jobs until the side agent has a new note. It looks again only some minutes after its last one."""
        end = time.time() + minutes * 60
        while time.time() < end:
            began = time.time()
            self.job(self.jobs % len(JOBS))
            self.jobs += 1
            self.settle()
            if self.note(15):
                return True
            time.sleep(max(0, 60 - (time.time() - began)))
        return False


FIRST, NEXT, USE = "HERON first at speed", "EGRET straight after Enter", "PELICAN ask about refunds"
RULE = "end each reply with CRANE"


def step1(r):
    """Give Claude a job and write thoughts down at speed while it works."""
    r.job(0)
    time.sleep(3)
    r.hud()
    if "/login" in r.screen():
        raise RuntimeError("Claude Code is not signed in")
    r.term.text(f"{FIRST}\r{NEXT}")  # the next thought starts in the same breath as Enter
    time.sleep(0.6)
    r.say(bool(r.busy()), "1. Claude is still working while the thoughts are typed")
    f = r.flat()
    r.say(FIRST in f and r.wait(f"›: {NEXT}", 3), "1. the first thought is kept exactly, and all of the next one is in the field")
    r.snap("typed straight after Enter")
    r.keys("Enter")
    r.wait("2 kept", 5, "1. both are in the Log")
    f = r.flat()
    r.say(FIRST in f and re.search(rf"\d\d:\d\d {NEXT}", f) and not re.search(f"{FIRST} ?{NEXT}", f), "1. each is its own thought, letter for letter")
    r.snap("two thoughts kept while Claude works")


def step2(r):
    """Use a thought next."""
    r.type(USE)
    r.keys("Enter")
    r.wait("3 kept", 5)
    r.keys("Tab", "l", "c")
    r.wait("In your prompt, not sent", 6, "2. the panel says the thought is in your prompt, not sent")
    r.say(USE in re.sub(r"\s+", " ", r.prompt()), "2. your prompt holds the exact thought")
    r.snap("copied to the prompt")
    r.back()
    r.keys("Tab", "x")
    r.wait("Undo handled", 5, "2. it is marked handled")
    r.snap("marked handled")
    r.keys("x")
    r.wait("Mark handled", 5, "2. Undo brings it back")
    r.snap("undone")
    r.keys("l", "Escape")
    r.say(r.settle(), "2. Claude finishes the job")
    r.say(r.anywhere(USE) == 0, "2. nothing was sent while you did that")
    q = r.tell(f" {OK}")
    r.say(j.in_talk(q, USE) == 1, "2. you send it yourself, and it goes once")
    r.say(r.anywhere(FIRST) == r.anywhere(NEXT) == 0, "2. the thoughts you did not use are in no request")


def step3(r):
    """Memory: draft, cancel, approve, withdraw. The panel and the requests must agree."""
    r.hud()
    r.type(RULE)
    r.keys("Tab", "a")
    r.wait("Draft, not sent", 5, "3. a drafted line says it is not sent")
    r.snap("Memory drafted")
    r.keys("s")
    r.wait("Memory for Claude", 6, "3. Send asks first", r.screen)
    r.snap("Send asks")
    r.keys("Escape")
    r.wait("Draft, not sent", 6, "3. cancel leaves it a draft")
    r.snap("Send cancelled")
    r.say(j.in_system(r.tell(OK), RULE) == 0, "3. the next request does not hold it")
    r.hud()
    r.keys("Tab", "s")
    r.wait("Memory for Claude", 6, None, r.screen)
    r.keys("Enter")
    r.wait("applies on your next message", 6, "3. approved says it applies on your next message")
    r.snap("Memory approved")
    q = r.tell("Say hello")
    r.say(j.in_system(q, RULE) == 1 and j.in_talk(q, RULE) == 0, "3. the next request holds it once, as an instruction")
    r.wait("Active in Claude since", 6, "3. and only now the panel says it is active")
    r.remark(f"Claude's reply {'follows' if 'CRANE' in chr(10).join(line[:r.cut] for line in r.term.screen()) else 'did not follow'} the approved line; the model decides that")
    r.snap("Memory active")
    r.hud()
    r.keys("Tab", "w")
    r.wait("Take these instructions away", 6, "3. Withdraw asks first", r.screen)
    r.keys("Enter")
    r.wait("leaves with your next message", 6, "3. withdrawn says it leaves with your next message")
    r.snap("Memory withdrawn")
    r.say(j.in_system(r.tell(OK), RULE) == 0, "3. the next request no longer holds it")
    r.wait("No longer in Claude", 6, "3. and the panel says so")
    r.snap("Memory gone")


def step4(r):
    """Real heads-ups: held while OFF, handed over by you, no backlog on turning ON, then one sent on its own."""
    if not r.say(r.note(20) or r.more_work(), "4. a real heads-up arrived"):
        return
    r.say("Auto-route OFF" in r.flat() and "1 of 1 not sent" in r.flat(), "4. with Auto-route OFF it waits, and says not sent")
    r.say(r.handed(BY_HUD) == 0, "4. no request holds it")
    r.snap("heads-up held")
    r.hud()
    r.keys("Tab", "h")
    r.snap("heads-up opened")
    r.keys("g")
    r.settle(90)
    r.say(r.handed(BY_HUD) == 1, "4. you hand it over, and it goes once")
    r.snap("Claude has the heads-up")
    r.say("not sent" not in r.flat() and "Hand to Claude" not in r.flat(), "4. it can not be sent a second time")
    r.keys("Escape", "Escape")
    if not r.say(r.more_work(), "4. a second real heads-up arrived"):  # one held, so there is a backlog when the switch turns
        r.hud()  # the side agent decides that; part 5 still needs the switch ON and the heads-up closed, so the Log shows
        r.keys("Tab", "r", "h")
        r.wait("Auto-route ON", 5, "4. Auto-route turns ON")
        r.keys("Escape", "Escape")
        return
    r.say(r.handed(BY_HUD) == 1, "4. it waits too")
    r.snap("second heads-up held")
    r.hud()
    r.keys("Tab", "r")
    r.wait("Auto-route ON", 5, "4. Auto-route turns ON")
    r.snap("Auto-route turned ON")
    time.sleep(4)
    r.keys("Escape", "Escape")
    r.tell(OK)
    r.say(r.handed(BY_HUD) == 1, "4. the note that waited is not sent when it turns ON, nor with your next message")
    r.hud()
    r.keys("Tab")
    r.wait("x: Dismiss", 5, "4. the note that waited is still selected, and can be dismissed")
    r.keys("x")
    r.wait("Heads-ups 1 this session", 5, "4. dismissed, it leaves the list")
    r.notes -= 1
    r.say("not sent" not in r.flat(), "4. and nothing is left to send")
    r.snap("second heads-up dismissed")
    r.keys("h")
    r.wait(r"^(?![\s\S]*Heads up ·)", 5, "4. dismissed, Claude Code's own row for it goes", r.screen)
    r.keys("Escape", "Escape")
    r.tell(OK)
    r.say(r.handed(BY_HUD) == 1, "4. and it never goes")
    if r.say(r.more_work(), "4. a third real heads-up arrived, with Auto-route ON"):
        r.settle(90)
        r.tell(OK)
        r.say(r.handed(BY_HUD) + r.handed(BY_HOST) == 2, "4. it went to Claude by itself, once")
        r.wait(r"^(?![\s\S]*Heads up ·)", 5, "4. sent, Claude Code's own row for it goes", r.screen)
        r.snap("heads-up sent on its own")


def step5(r):
    """A long Log, a short and a narrow window, then the session resumed, with Claude Code's own auto-send on."""
    r.hud()
    for i in range(4, 15):
        r.term.text(f"thought number {i}\r")
        time.sleep(0.3)
    r.wait("of 14", 5, "5. a long Log: 14 thoughts kept")
    r.keys("Tab", "l", "k")
    for cols, rows in ((144, 24), (112, 24), (112, 16)):
        r.term.size(cols, rows)
        time.sleep(1.5)
        r.say("a thought for later" in r.flat(), f"5. reviewing at {cols} by {rows}, the field is on screen")
        r.say("thought number 13" in r.flat(), f"5. and so is the selected thought")
        r.snap(f"{cols} by {rows} reviewing")
    r.keys("l")
    time.sleep(1)
    f = r.flat()
    r.say("a thought for later" in f and "Memory: Withdrawn" in f, "5. closed again, the field and Memory's state are on screen")
    r.snap("112 by 16")
    r.keys("Escape", "Escape")
    r.term.size(100, 40)
    time.sleep(1.5)
    r.say("110 columns" in re.sub(r"\s+", " ", r.screen()), "5. too narrow for the panel, one line says so and how to get it back")
    r.type("/log")
    r.keys("Enter")
    time.sleep(1.5)
    r.type("kept while narrow")
    r.snap("/log asks for the thought")
    r.keys("Enter")
    time.sleep(1.5)
    r.snap("100 by 40")
    r.term.size(144, 50)
    r.wait("of 15", 8, "5. a thought kept there with /log is in the Log when the panel is back")
    r.say("kept while narrow" in r.flat(), "5. letter for letter")
    r.snap("wide again")
    r.type("/exit")
    r.keys("Enter")
    time.sleep(2)
    r.term.close()
    was = r.handed(BY_HUD)
    r.more = {"CLAUDE_CODE_YOU_SHOULD_KNOW_AUTO_SEND": "1"}
    r.notes = 0
    r.open("--continue")
    r.wait("Previous Memory unverified", 10, "5. resumed, the panel does not claim to know Claude's Memory")
    r.say("Auto-route ON" in r.flat(), "5. the switch kept your choice")
    r.snap("resumed")
    r.hud()
    r.term.text("after the resume\rIBIS next")
    time.sleep(0.8)
    r.say("after the resume" in r.flat() and "›: IBIS next" in r.flat(), "5. the field takes thoughts at once, and loses no letter")
    r.snap("typed after the resume")
    r.keys("Enter", "Escape", "Escape")
    if r.say(r.more_work(), "5. a real heads-up arrived with Claude Code's own auto-send on"):
        r.settle(90)
        r.tell(OK)
        r.say(r.handed(BY_HUD) == was, "5. the HUD left that one to Claude Code, so it does not go twice")
        r.snap("left to Claude Code")


STEPS = {"1": step1, "2": step2, "3": step3, "4": step4, "5": step5}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--out", required=True)
    p.add_argument("--claude", default="claude")
    p.add_argument("--shell", default=j.newest_powershell(), help="Windows: the shell the window runs, such as powershell.exe for 5.1, or cmd.exe")
    p.add_argument("--config", help="a signed-in Claude Code settings folder; without it, your own sign-in is used")
    p.add_argument("--steps", default="1,2,3,4,5")
    a = p.parse_args()
    r = Session(a)
    r.notes, r.jobs = 0, 1
    try:
        version = subprocess.run([r.claude, "--version"], capture_output=True, text=True).stdout.strip()
        (r.out / "result.txt").write_text(f"Claude Code {version}; {sys.platform}; real model and side agent\n", encoding="utf-8")
        r.open()
        if "Auto-route ON" in r.flat():
            r.remark("Auto-route was ON, as the last run of this script left it")
            r.hud()
            r.keys("Tab", "r")
            r.wait("Auto-route OFF", 5)
            r.keys("Escape", "Escape")
        r.say("Auto-route OFF" in r.flat(), "0. Auto-route is OFF")
        r.say(r.term.coloured(r.snap("start")), "0. the window is drawn in colour")
        for s in a.steps.split(","):
            STEPS[s](r)
    finally:
        if r.term:
            r.term.close()
    print(f"{sum(r.results)} passed, {len(r.results) - sum(r.results)} failed. Evidence: {r.out}")
    return 0 if all(r.results) else 1


if __name__ == "__main__":
    sys.exit(main())
