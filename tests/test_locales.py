"""Language purity — v1.2.0.

English must be fully English and Arabic fully Arabic: every user-facing
string lives in the locales, and both locales carry exactly the same
key set. Also: /help must not leak /status (v1.1.1), and help_admin
must list it exactly once (it was duplicated by the v1.1.1 edit).
"""
import json
import pathlib
import re

LOCALES = pathlib.Path(__file__).resolve().parent.parent / \
    "telegram_free_games_bot" / "bot" / "i18n" / "locales"
SRC = pathlib.Path(__file__).resolve().parent.parent / "telegram_free_games_bot"


def _load(name):
    return json.loads((LOCALES / name).read_text(encoding="utf-8"))


def test_locale_key_parity():
    ar = _load("ar.json")
    en = _load("en.json")
    assert set(ar) == set(en), (
        f"ar-only: {sorted(set(ar) - set(en))} | en-only: {sorted(set(en) - set(ar))}")


def test_every_t_key_exists_in_both_locales():
    ar = _load("ar.json")
    en = _load("en.json")
    used: set[str] = set()
    for path in SRC.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        used |= set(re.findall(r"""\bt\(\s*["']([a-z0-9_]+)["']""", text))
    missing_ar = sorted(k for k in used if k not in ar)
    missing_en = sorted(k for k in used if k not in en)
    assert not missing_ar, f"missing in ar.json: {missing_ar}"
    assert not missing_en, f"missing in en.json: {missing_en}"


def _t_call_spans(text: str):
    """Yield the source text of each t(...) call (paren-balanced,
    string-aware) so checks stay inside the call."""
    out = []
    for m in re.finditer(r"\bt\(", text):
        i = m.end()
        depth = 1
        quote = None
        j = i
        while j < len(text) and depth > 0:
            ch = text[j]
            if quote:
                if ch == "\\":
                    j += 2
                    continue
                if ch == quote:
                    quote = None
            elif ch in ("'", '"'):
                quote = ch
            elif ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            j += 1
        out.append(text[m.start():j])
    return out


def test_no_t_call_passes_lang_as_keyword():
    """t(key, lang, **kwargs) — passing lang= as a keyword collides with
    the positional parameter (TypeError). Placeholders must be named
    {language}, never {lang}. This exact bug shipped in v1.2.0's first
    draft (settings_min, admin_channel_title, admin_lang_set,
    admin_user_detail) and only surfaced in untested admin callbacks."""
    bad = []
    for path in SRC.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for call in _t_call_spans(text):
            if re.search(r"\blang\s*=", call):
                bad.append(f"{path.name}: {call[:100]!r}")
    assert not bad, f"t() calls passing lang= as keyword:\n" + "\n".join(bad)


def test_help_admin_lists_status_exactly_once():
    for name in ("ar.json", "en.json"):
        loc = _load(name)
        assert loc["help"].count("/status") == 0, f"{name}: /status leaks into help"
        assert loc["help_admin"].count("/status") == 1, \
            f"{name}: help_admin has {loc['help_admin'].count('/status')} /status lines"
        assert "/admin" in loc["help_admin"]
        assert "/admin" not in loc["help"]
