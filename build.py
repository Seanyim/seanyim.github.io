import json
from html.parser import HTMLParser
import re
from urllib.parse import urlsplit
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markdown_it import MarkdownIt
from markdown_it.token import Token

from media import media_source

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


def render_markdown(text):
    env = {}
    tokens = markdown.parse(text, env)
    rendered = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token.type == "paragraph_open" and token.level == 0 and index + 2 < len(tokens):
            inline, close = tokens[index + 1 : index + 3]
            if inline.type == "inline" and close.type == "paragraph_close":
                media = media_source(inline.content)
                if media:
                    block = Token("html_block", "", 0)
                    block.content = templates.get_template("media.html").render(media=media) + "\n"
                    rendered.append(block)
                    index += 3
                    continue
        rendered.append(token)
        index += 1
    return markdown.renderer.render(rendered, markdown.options, env)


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


class CardContent(HTMLParser):
    def __init__(self):
        super().__init__()
        self.image = None
        self.excerpt = ""
        self.paragraph = None

    def handle_starttag(self, tag, attrs):
        if tag == "p" and not self.excerpt:
            self.paragraph = []
        if tag == "img" and not self.image:
            attributes = dict(attrs)
            source = attributes.get("src") or ""
            if source.startswith(("/assets/", "./assets/", "/draft-media/")) or web_url(source):
                self.image = {"src": source, "alt": attributes.get("alt") or ""}

    def handle_data(self, data):
        if self.paragraph is not None:
            self.paragraph.append(data)

    def handle_endtag(self, tag):
        if tag == "p" and self.paragraph is not None:
            self.excerpt = " ".join("".join(self.paragraph).split())
            self.paragraph = None


def entry_preview(entry, text):
    output = render_markdown(text)
    card = CardContent()
    card.feed(output)
    return {**entry, "html": output, "card_image": card.image, "excerpt": card.excerpt}


def page_context(page, content, preview=False):
    navigation = json.loads((ROOT / "data/navigation.json").read_text(encoding="utf-8"))
    projects = sorted(content["projects"], key=lambda item: item.get("date", ""), reverse=True)
    blogs = sorted(content["blogs"], key=lambda item: item.get("date", ""), reverse=True)
    notes = content["tweets"]
    if page in ("index.html", "tweets.html"):
        notes = [
            {**item, "embed": media_source(item.get("media_url") or item.get("x_post_url"))}
            for item in notes
        ]
    featured = []
    if page == "index.html":
        recent = {item["id"]: item for item in projects}
        for selected_id in (7, 3, 5):
            if selected_id in recent:
                item = recent[selected_id]
                featured.append(entry_preview(item, item.get("details") or item.get("description", "")))
    return {
        **content,
        "featured_projects": featured,
        "navigation": navigation,
        "active_page": Path(page).stem,
        "preview": preview,
        "projects": [
            {**entry_preview(item, item.get("details") or item.get("description", "")),
             "link": item.get("link", "") if web_url(item.get("link")) else ""}
            for item in projects
        ] if page == "work.html" else projects,
        "blogs": [
            entry_preview(item, item.get("content", ""))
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
