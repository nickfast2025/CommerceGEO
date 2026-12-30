"""Build fixed, localized share links and an offline copy of the same materials."""

from html import escape
from io import BytesIO
import json
from pathlib import Path
from string import Template
from zipfile import ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1] / "site" / "share"
BASE = "https://nickfast2025.github.io/CommerceGEO/share/"
ISSUES = "https://github.com/nickfast2025/CommerceGEO/issues/"
LANGUAGES = "en ja zh ko pt es fr de it nl pl ru tr ar hi bn th vi id fil".split()
KIT = "CommerceGEO-20.zip"
CLOSES = "2027-01-06T04:21:00Z"


def filename(code, vote):
    return f"vote-{code}.html" if vote else f"{code}.html"


def render(template, languages, code, vote):
    """The preview image, message, language links and canonical URL describe the same case."""
    s = languages[code]
    url = BASE + filename(code, vote)
    stem = ("vote-" if vote else "offer-") + code
    image = stem + ".png"
    title = s["question"].replace("|", " ") if vote else s["priceTitle"]
    intro = s["pollPost"] if vote else s["offerPost"]
    text = intro + "\n\n" + (s["deadline"] + "\n" if vote else "") + url
    demo = BASE.removesuffix("share/") + "?lang=" + ("zh" if code == "zh" else "en") + "#offers"
    action = ISSUES + "8" if vote else demo
    alternates, links = [], []
    for tag, language in languages.items():
        href = filename(tag, vote)
        lang = escape(language["lang"])
        alternates.append(f'<link rel="alternate" hreflang="{lang}" href="{BASE}{href}">')
        current = ' aria-current="page"' if code == tag else ""
        links.append(f'<a lang="{lang}" hreflang="{lang}" href="{href}" dir="auto"{current}>'
                     f'{escape(language["name"])}</a>')
    values = dict(s, title=title, intro=intro, post=text, url=url, base=BASE, image=image,
                  postFile=stem+".txt", action=action, cta=s["vote"] if vote else s["demo"],
                  issue=ISSUES + ("8" if vote else "7"), number="8" if vote else "7",
                  direction="rtl" if code == "ar" else "ltr", kitUrl=BASE + KIT,
                  offerPage=filename(code, False), votePage=filename(code, True),
                  closes=CLOSES, demoLang="中文" if code == "zh" else "EN")
    html = template.substitute(
        {key: escape(value) for key, value in values.items()},
        alternates="\n".join(alternates), links="\n".join(links),
        offerActive="" if vote else ' aria-current="page"',
        voteActive=' aria-current="page"' if vote else "",
        voteOnly="" if vote else " hidden", demoOnly=" hidden" if vote else "")
    return {filename(code, vote): html.encode(), stem + ".txt": (text + "\n").encode()}


def build_kit():
    strings = json.loads((ROOT / "strings.json").read_text(encoding="utf-8"))
    if set(strings) != set(LANGUAGES):
        raise ValueError("Check the share kit language list")
    template = Template((ROOT / "page.html").read_text(encoding="utf-8"))
    files = {}
    for code in LANGUAGES:
        for vote in (False, True):
            name = ("vote-" if vote else "offer-") + code + ".png"
            path = ROOT / name
            if path.is_symlink() or not path.is_file():
                raise ValueError(f"Missing share image: {name}")
            files[name] = path.read_bytes()
            files.update(render(template, strings, code, vote))

    # index.html is also the offline entry point. All language and topic links are relative.
    files["index.html"] = files["en.html"]
    memory = BytesIO()
    with ZipFile(memory, "w") as archive:
        for name, data in sorted(files.items()):
            archive.writestr(ZipInfo(name), data)
    files[KIT] = memory.getvalue()
    return files
