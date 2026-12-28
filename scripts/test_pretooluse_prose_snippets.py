#!/usr/bin/env python3
"""Run the matcher this card tells readers to copy, and the example that uses it.

The card's remedy is code a reader copies into their own guard, so a defect in
it ships to every guard built from the card. This suite runs bash_commands.py and
the ``python`` example in SKILL.md as written, and checks the cases a copied guard
must get right.
"""
from __future__ import annotations

import re
import runpy
from pathlib import Path

CARD = Path(__file__).resolve().parent.parent / "skills" / "engineering" / "pretooluse-prose"


def load_card_detector() -> dict:
    namespace = runpy.run_path(str(CARD / "bash_commands.py"))
    text = (CARD / "SKILL.md").read_text(encoding="utf-8")
    example = re.search(r"^```python\nfrom bash_commands import .*?^```", text, re.DOTALL | re.MULTILINE)
    assert example, "SKILL.md no longer shows how to use bash_commands.py"
    namespace["CREATE_RE"] = eval(  # noqa: S307 -- trusted, in-repo card text
        re.search(r"^CREATE_RE = (.*)$", example.group(), re.MULTILINE).group(1), {"re": re}
    )
    return namespace


def reports_create(ns: dict, shell: str) -> bool:
    """Does the card's detector find `gh issue create` in command position?"""
    return bool(ns["runs"](shell, ns["CREATE_RE"]))


def tab_indented_heredoc_keeps_next_command(ns: dict) -> None:
    cmd = "cat <<-EOF\n\tprose\n\tEOF\ngh issue create --title x"
    shell, body = ns["split_shell_and_body"](cmd)
    assert "gh issue create" in shell, f"real command swallowed: shell={shell!r}"
    assert "gh issue create" not in body, f"real command read as body: {body!r}"
    assert reports_create(ns, shell), "real command after <<- heredoc not detected"


def plain_heredoc_still_split(ns: dict) -> None:
    cmd = "git commit -F- <<'EOF'\nUse `gh issue create` here.\nEOF\necho done"
    shell, body = ns["split_shell_and_body"](cmd)
    assert "gh issue create" in body and "gh issue create" not in shell, (shell, body)
    assert "echo done" in shell, shell


def plain_heredoc_ignores_tab_indented_terminator(ns: dict) -> None:
    # Only `<<-` strips tabs; in a plain `<<EOF` a `\tEOF` line is body text.
    cmd = "cat <<EOF\nline\n\tEOF\ngh issue create in prose\nEOF\necho ok"
    shell, body = ns["split_shell_and_body"](cmd)
    assert "gh issue create" in body, f"plain heredoc ended early: body={body!r}"
    assert not reports_create(ns, shell), f"prose read as command: shell={shell!r}"
    assert "echo ok" in shell, shell


def quoted_separator_is_not_a_command_position(ns: dict) -> None:
    for cmd in (
        'echo "step one; gh issue create later"',
        "echo 'a && gh issue create'",
        'git commit -m "fixed it; gh issue create --title follow-up"',
    ):
        assert not reports_create(ns, cmd), f"quoted separator read as command: {cmd!r}"


def real_commands_still_detected(ns: dict) -> None:
    for cmd in (
        "gh issue create --title x",
        "cd repo && gh issue create",
        'echo "a;b"; gh issue create',
        "FOO=1 gh pr create",
        "out=$(gh issue create --title x)",
        'echo "$(gh issue create)"',
        "(gh issue create)",
        "echo `gh issue create`",
        "if true; then gh issue create; fi",
        "T='a b' gh issue create",
        "gh issue \\\n  create --title x",
        "cd repo && \\\ngh issue create",
        "g\\\nh issue create",
        "exec gh issue create",
        "command gh pr create",
        "env FOO=1 gh pr create",
        "if true; then exec gh issue create; fi",
        "exec bash <<'EOF'\ngh issue create\nEOF",
    ):
        assert reports_create(ns, cmd), f"real command missed: {cmd!r}"
    for cmd in ("gh issue list", "echo gh issue create", "ls", "command -v gh issue create", "echo \\\ngh issue create", "echo 'a\\\n'; ls"):
        assert not reports_create(ns, cmd), f"non-invocation reported: {cmd!r}"


def heredoc_is_found_wherever_it_stands(ns: dict) -> None:
    for line, end in (
        ("cat <<'EOF' > notes.md", "EOF"),
        ("cat <<EOF > notes.md", "EOF"),
        ('cat > notes.md <<"EOF" 2>&1', "EOF"),
        ("cat << \\EOF | tee notes.md", "EOF"),
        ("cat <<E'O'F && true", "EOF"),
        ("cat <<'END OF NOTE' # it's a note", "END OF NOTE"),
        ("cat <<END-1.x; true", "END-1.x"),
        ("cat <<-'EOF' > notes.md", "\t\tEOF"),
    ):
        prose = "it's \"half quoted\ngh issue create in prose\n"
        shell, body = ns["split_shell_and_body"](f"{line}\n{prose}{end}\necho ok")
        assert body == prose, f"{line!r}: body={body!r}"
        assert not reports_create(ns, shell), f"{line!r}: prose read as command: {shell!r}"
        assert line.split("<<")[0] in shell and "echo ok" in shell, f"{line!r}: {shell!r}"
        for cmd in (f"{line}\n{prose}{end}\ngh issue create", f"{line}\n{prose}{end}\ncd x && gh pr create"):
            shell, _ = ns["split_shell_and_body"](cmd)
            assert reports_create(ns, shell), f"command after the body missed: {cmd!r}"
            assert reports_create(ns, cmd), f"command after the body missed unsplit: {cmd!r}"


def rest_of_the_heredoc_line_is_shell(ns: dict) -> None:
    for cmd in (
        "cat <<'EOF' > a; gh issue create\nit's\nEOF\n",
        "cat <<'A' - <<'B'; gh issue create\nit's\nA\nit's\nB\n",
        "cat <<'A' - <<'B'\nit's\nA\nit's\nB\ngh issue create",
        "git commit -m \"$(cat <<'EOF'\nit's\nEOF\n)\" && gh pr create",
    ):
        shell, _ = ns["split_shell_and_body"](cmd)
        assert reports_create(ns, shell), f"real command missed: {cmd!r}"
    cmd = "git commit -m \"$(cat <<'EOF'\nit's `gh pr create`; gh pr create\nEOF\n)\""
    assert not reports_create(ns, ns["split_shell_and_body"](cmd)[0]), cmd


def what_is_not_a_heredoc_hides_nothing(ns: dict) -> None:
    for before in (
        "cat <<<x",
        "cat <<<'EOF'",
        "cat <<EOF",
        "echo $((1<<2))",
        "((x = 1<<(2<<3)))",
        'echo "a <<EOF"',
        "echo hi # it's <<EOF",
        "echo $'it\\'s'",
        "echo \"$(echo '\"')\"",
    ):
        cmd = f"{before}\ngh issue create"
        shell, _ = ns["split_shell_and_body"](cmd)
        assert reports_create(ns, shell), f"real command missed: {cmd!r}"


def body_that_the_shell_runs_is_shell(ns: dict) -> None:
    for cmd in (
        "bash <<'EOF'\ngh issue create\nEOF",
        "/bin/sh -s <<EOF\ncd x; gh issue create\nEOF",
        "cat <<'EOF' | bash\ngh issue create\nEOF",
        "cat <<EOF\nit's $(gh issue create)\nEOF",
        "cat <<EOF\nUse `gh issue create`\nEOF",
    ):
        shell, _ = ns["split_shell_and_body"](cmd)
        assert reports_create(ns, shell), f"real command missed: {cmd!r}"
    for cmd in (
        "cat <<'EOF'\n$(gh issue create) `gh issue create`\nEOF",
        "cat <<EOF\n\\`gh issue create\\`\nEOF",
        "python - <<'EOF'\ngh issue create\nEOF",
    ):
        shell, _ = ns["split_shell_and_body"](cmd)
        assert not reports_create(ns, shell), f"prose read as command: {cmd!r}"


CASES = (
    tab_indented_heredoc_keeps_next_command,
    plain_heredoc_still_split,
    plain_heredoc_ignores_tab_indented_terminator,
    quoted_separator_is_not_a_command_position,
    real_commands_still_detected,
    heredoc_is_found_wherever_it_stands,
    rest_of_the_heredoc_line_is_shell,
    what_is_not_a_heredoc_hides_nothing,
    body_that_the_shell_runs_is_shell,
)


def main() -> int:
    ns = load_card_detector()
    failed = []
    for case in CASES:
        try:
            case(ns)
        except AssertionError as exc:
            failed.append(f"{case.__name__}: {exc}")
    if failed:
        print("FAIL:\n  " + "\n  ".join(failed))
        return 1
    print("PASS: " + ", ".join(c.__name__ for c in CASES))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
