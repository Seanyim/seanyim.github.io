import json
import re
from urllib.parse import urlsplit
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parent
CONTENT = ("profile", "blogs", "projects", "tweets")
PAGES = {
    "index.html": "home.html",
    "work.html": "work.html",
    "blogs.html": "blogs.html",
    "tweets.html": "tweets.html",
}
templates = Environment(
    loader=FileSystemLoader(ROOT / "templates"),
    autoescape=select_autoescape(("html",)),
    trim_blocks=True,
)


markdown = MarkdownIt("commonmark", {"html": False})


def web_url(value):
    if not isinstance(value, str):
        return False
    try:
        parsed = urlsplit(value)
    except ValueError:
        return False
    return parsed.scheme in ("https", "http") and bool(parsed.hostname)


def x_post_url(value):
    if not isinstance(value, str):
        return ""
    match = re.fullmatch(
        r"https://(?:www\.)?(?:x\.com|twitter\.com)/([A-Za-z0-9_]{1,15}|i/web)/status/(\d{1,22})/?(?:[?#].*)?",
        value.strip(), flags=re.ASCII | re.IGNORECASE,
    )
    return f"https://x.com/{match[1]}/status/{match[2]}" if match else ""


templates.filters["web_url"] = web_url


def load_content():
    return {
        name: json.loads((ROOT / "data" / f"{name}.json").read_text(encoding="utf-8"))
        for name in CONTENT
    }


def public_content(content):
    return {
        **content,
        **{
            name: [record for record in content[name] if record.get("status") != "draft"]
            for name in ("projects", "blogs", "tweets")
        },
    }


def page_context(page, content, preview=False):
    navigation = json.loads((ROOT / "data/navigation.json").read_text(encoding="utf-8"))
    projects = sorted(content["projects"], key=lambda item: item.get("date", ""), reverse=True)
    blogs = sorted(content["blogs"], key=lambda item: item.get("date", ""), reverse=True)
    notes = [
        {**item, "x_post_url": x_post_url(item.get("x_post_url", ""))}
        for item in content["tweets"]
    ]
    return {
        **content,
        "navigation": navigation,
        "active_page": Path(page).stem,
        "preview": preview,
        "projects": [
            {**item, "html": markdown.render(item.get("details") or item.get("description", "")),
             "link": item.get("link", "") if web_url(item.get("link")) else ""}
            for item in projects
        ] if page == "work.html" else projects,
        "blogs": [
            {**item, "html": markdown.render(item.get("content", ""))}
            for item in blogs
        ] if page == "blogs.html" else blogs,
        "tweets": notes,
        "home_notes": sorted(notes, key=lambda item: item.get("date", ""), reverse=True)[:3],
    }


def render_page(page, content, preview=False):
    output = templates.get_template(PAGES[page]).render(**page_context(page, content, preview))
    return re.sub(r"(?m)^[ \t]+$", "", output)


def build():
    content = public_content(load_content())
    for page in PAGES:
        (ROOT / page).write_text(render_page(page, content), encoding="utf-8", newline="\n")
        print(f"Generated {page}")


if __name__ == "__main__":
    build()
