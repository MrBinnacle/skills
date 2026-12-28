"""Tell the commands in a Bash string from its prose. Copy this file next to your guard.

    shell, body = split_shell_and_body(command)
    runs(shell, re.compile(r"gh\\s+issue\\s+create\\b"))   # does the shell part run it?

This matcher tells prose from commands. It does not stop someone who hides a command on
purpose, for example with `eval` or `xargs`.
"""
import re

CODE = re.compile(r"""\\.|\$'(?:\\.|[^'\\])*'|'[^']*'|\$?\(\(|\$\(
    |<<<|<<(?P<dash>-?)[ \t]*(?P<word>(?:\\.|'[^']*'|"[^"]*"|[^\s\\'"<>|&;()`])+)
    |(?<![^\s;&|()])\#[^\n]*|[^\\'"$()`<#;&|\n]+|.""", re.DOTALL | re.VERBOSE)
QUOTED = re.compile(r'\\.|\$\(\(|\$\(|[^\\$"`]+|.', re.DOTALL)
SUBST = re.compile(r"""(?<!\\)(?:`[^`]*`|\$\((?!\()(?:"[^"]*"|'[^']*'|[^"'])*?\))""")
_PREFIX = re.compile(r"""[ \t]*(?:(?:if|then|elif|else|while|until|do|time|!|\{)\s+
    |(?:exec|command|builtin|env|nohup|sudo)[ \t]+
    |[A-Za-z_]\w*=(?:"[^"]*"|'[^']*'|[^\s"'])*\s+)*""", re.VERBOSE)
STDIN_SHELL = re.compile(r"(?:\S*/)?(?:ba|da|k|z)?sh(?:\s+-\S+)*\s*(?:[<>|&;)\n]|$)")


def scan(cmd):
    """Return cmd without heredoc bodies, where commands start in it, and the bodies."""
    shell, starts, bodies, waiting, stack, line, i = "", [0], [], [], [""], 0, 0
    while i < len(cmd):
        top = stack[-1]
        m = (QUOTED if top == '"' else CODE).match(cmd, i)
        t, i = m.group(), m.end()
        if t == "\\\n":  # the shell joins the two lines
            continue
        if top not in ('"', "+") and m["word"]:
            waiting.append((m["dash"], m["word"]))
            t = "<<<" + m["word"]  # so a second scan does not look for the body again
        shell += t
        if top == '"' and t not in ('"', "`", "$(", "$(("):
            continue
        if t == top or t == ")" and top in ("(", "+"):
            stack.pop()
        elif t in ("((", "$((") or t == "(" and top == "+":
            stack += ["+"] * t.count("(")
        elif t in ('"', "`", "(", "$("):
            stack.append(t[-1])
        if t in ("`", "(", "$(", "((", "$((", ")", ";", "&", "|", "\n"):
            starts.append(len(shell))
        if t == "\n":
            if any(runs_at(shell, s, STDIN_SHELL) for s in starts[line:-1]):
                waiting = []  # bash <<EOF: the body is commands, so it stays
            run = []
            for dash, word in waiting:
                name = re.sub(r"\\(.)|['\"]", r"\1", word)
                end = re.compile("^" + "\t*" * len(dash) + re.escape(name) + "$", re.M).search(cmd, i)
                if not end:
                    break
                bodies.append(cmd[i:end.start()])
                cmd = cmd[:i] + cmd[end.end() + 1:]
                if name == word:  # not quoted: the shell runs $( ) and ` ` in the body
                    run += SUBST.findall(bodies[-1])
            if run:
                cmd = cmd[:i] + "\n".join(run) + "\n" + cmd[i:]
            waiting, line = [], len(starts) - 1
    return shell, starts, bodies


def runs_at(shell, start, pattern):
    return pattern.match(shell, _PREFIX.match(shell, start).end())


def runs(cmd, pattern):
    shell, starts, _ = scan(cmd)
    return any(runs_at(shell, s, pattern) for s in starts)


def split_shell_and_body(cmd):
    shell, _, bodies = scan(cmd)
    for m in re.finditer(r"--body(?:-file)?[= ]\s*(['\"])(.*?)\1", shell, re.DOTALL):
        bodies.append(m.group(2))
    return shell, "\n".join(bodies) if bodies else shell
