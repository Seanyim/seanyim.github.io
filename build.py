import json
from html import escape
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
    "work.html": "archive.html",
    "blogs.html": "archive.html",
    "tweets.html": "tweets.html",
}
ARCHIVES = {
    "work.html": {
        "section": "projects", "prefix": "project", "title": "Projects", "title_zh": "项目",
        "lead": "Projects in networking, research software, and ASIC design.",
        "lead_zh": "网络、研究软件和 ASIC 设计项目。",
    },
    "blogs.html": {
        "section": "blogs", "prefix": "writing", "title": "Writing", "title_zh": "写作",
        "lead": "Notes on investing, networks, software, and chip design.",
        "lead_zh": "关于投资、网络、软件和芯片设计的笔记。",
    },
}
READER_NAME = re.compile(r"(project|writing)-(-?[0-9]+)\.html")

templates = Environment(
    loader=FileSystemLoader(ROOT / "templates"),
    autoescape=select_autoescape(("html",)),
    trim_blocks=True,
)


markdown = MarkdownIt("commonmark", {"html": False}).enable("table")


def web_url(value):
    if not isinstance(value, str):
        return False
    try:
        parsed = urlsplit(value)
    except ValueError:
        return False
    return parsed.scheme in ("https", "http") and bool(parsed.hostname)


def reader_url(archive_page, entry_id, preview=False):
    return f"{'/preview' if preview else ''}/read/{ARCHIVES[archive_page]['prefix']}-{entry_id}.html"


def article_source(text):
    # Medium exports repeat the truncated preview immediately before the opening paragraph.
    first, separator, rest = text.partition("\n\n")
    summary = " ".join(first.split()).rstrip("… .")
    if separator and first.endswith(("…", "...")) and summary and " ".join(rest.split()).startswith(summary):
        return rest
    return text


def article_tokens(children, preview):
    for token in children:
        attr = {"image": "src", "link_open": "href"}.get(token.type)
        if not attr:
            continue
        url = token.attrGet(attr) or ""
        if url.startswith(("./assets/", "assets/")):
            token.attrSet(attr, "/" + url.removeprefix("./"))
        if attr == "href":
            legacy = re.fullmatch(r"(?:\./|/)?(work\.html|blogs\.html)\?id=(-?[0-9]+)", url)
            if legacy:
                token.attrSet(attr, reader_url(legacy[1], legacy[2], preview))


def render_markdown(text, *, article=False, preview=False, report_sections=None):
    env = {}
    report = report_sections is not None
    tokens = markdown.parse(text, env)
    rendered = []
    figure_count = 0
    section_ids = set()
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if article and token.type in {"heading_open", "heading_close"} and token.tag == "h1":
            token.tag = "h2"
        if report and token.type == "heading_open" and token.tag == "h2" and token.level == 0:
            inline = tokens[index + 1]
            title = markdown.renderer.renderInlineAsText(inline.children or [], markdown.options, env)
            text_slug = re.sub(r"^[IVXLCDM]+\.\s+", "", title)
            slug = re.sub(r"[^\w]+", "-", text_slug.lower()).strip("-") or "heading"
            stem = anchor = f"section-{slug}"
            suffix = 1
            while anchor in section_ids:
                suffix += 1
                anchor = f"{stem}-{suffix}"
            section_ids.add(anchor)
            token.attrSet("id", anchor)
            report_sections.append({"id": anchor, "title": title})
        if article and token.children:
            article_tokens(token.children, preview)
        if token.type == "paragraph_open" and token.level == 0 and index + 2 < len(tokens):
            inline, close = tokens[index + 1 : index + 3]
            if inline.type == "inline" and close.type == "paragraph_close":
                table = re.fullmatch(r"Table ([IVXLCDM]+)\. (.+)", inline.content) if report else None
                if table and index + 3 < len(tokens) and tokens[index + 3].type == "table_open":
                    caption = Token("html_block", "", 0)
                    tokens[index + 3].attrSet("id", f"table-{table[1]}")
                    caption.content = f"<caption><strong>Table {table[1]}.</strong> {escape(table[2])}</caption>\n"
                    rendered.extend((tokens[index + 3], caption))
                    index += 4
                    continue
                media = media_source(inline.content)
                if media:
                    block = Token("html_block", "", 0)
                    block.content = templates.get_template("media.html").render(media=media) + "\n"
                    rendered.append(block)
                    index += 3
                    continue
                if article:
                    children = inline.children or []
                    article_tokens(children, preview)
                    kinds = [child.type for child in children]
                    if kinds in (["image"], ["link_open", "image", "link_close"]):
                        image = children[0] if kinds == ["image"] else children[1]
                        image.attrSet("loading", "lazy")
                        caption = markdown.renderer.renderInlineAsText(image.children or [], markdown.options, env)
                        image_html = markdown.renderer.renderInline(children, markdown.options, env)
                        block = Token("html_block", "", 0)
                        figure_count += 1
                        figure_id = f' id="figure-{figure_count}"' if report else ""
                        number = f'<strong>Fig. {figure_count}.</strong> ' if report else ""
                        figcaption = f"<figcaption>{number}{escape(caption)}</figcaption>" if number or caption.strip() else ""
                        block.content = f"<figure{figure_id}>{image_html}{figcaption}</figure>\n"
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


def entry_preview(entry, text, *, article=False, preview=False, report=False):
    report_sections = [] if report else None
    output = render_markdown(text, article=article, preview=preview, report_sections=report_sections)
    card = CardContent()
    card.feed(output)
    return {**entry, "html": output, "card_image": card.image, "excerpt": card.excerpt,
            "report_sections": report_sections}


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
                featured.append(archive_entry("work.html", recent[selected_id], preview))
        blogs = [{**post, "article_url": reader_url("blogs.html", post["id"], preview)} for post in blogs]
    archive = ARCHIVES.get(page)
    entries = []
    if archive:
        source = projects if page == "work.html" else blogs
        entries = [archive_entry(page, item, preview) for item in source]
    return {
        **content,
        "featured_projects": featured,
        "navigation": navigation,
        "active_page": Path(page).stem,
        "preview": preview,
        "page_root": "/preview/" if preview else "/",
        "projects": projects,
        "blogs": blogs,
        "archive": archive,
        "archive_entries": entries,
        "tweets": notes,
        "home_notes": sorted(notes, key=lambda item: item.get("date", ""), reverse=True)[:3],
    }


def archive_entry(page, entry, preview=False):
    text = (entry.get("details") or entry.get("description", "")) if page == "work.html" else article_source(entry.get("content", ""))
    abstract = re.match(r"^## Abstract\n\n(.+?)\n\n(?=## )", text, re.S) if page == "work.html" else None
    body = text[abstract.end():] if abstract else text
    item = entry_preview(entry, body, article=True, preview=preview, report=bool(abstract))
    item["report_abstract"] = markdown.renderInline(abstract[1]) if abstract else ""
    cover = item.get("card_cover") or item.get("cover_url") or ""
    if cover.startswith(("./assets/", "assets/")):
        cover = "/" + cover.removeprefix("./")
    item["cover"] = cover
    item["article_url"] = reader_url(page, entry["id"], preview)
    item["link"] = item.get("link", "") if web_url(item.get("link", "")) else ""
    return item


def render_page(page, content, preview=False):
    output = templates.get_template(PAGES[page]).render(**page_context(page, content, preview))
    return re.sub(r"(?m)^[ \t]+$", "", output)


def render_article(page, item, content, preview=False):
    context = page_context("read", content, preview)
    context["active_page"] = Path(page).stem
    output = templates.get_template("article.html").render(
        **context, reader=archive_entry(page, item, preview), archive_page=page, collection=ARCHIVES[page]
    )
    return re.sub(r"(?m)^[ \t]+$", "", output)


def render_reader(filename, content, preview=False):
    match = READER_NAME.fullmatch(filename)
    if match:
        for page, collection in ARCHIVES.items():
            if collection["prefix"] == match[1]:
                for item in content[collection["section"]]:
                    if str(item["id"]) == match[2]:
                        return render_article(page, item, content, preview)
    return None


def render_site(content):
    public = public_content(content)
    pages = {page: render_page(page, public) for page in PAGES}
    for page, archive in ARCHIVES.items():
        for item in public[archive["section"]]:
            path = reader_url(page, item["id"]).lstrip("/")
            pages[path] = render_article(page, item, public)
    return pages


def obsolete_readers(root, pages):
    return [
        path for path in (root / "read").glob("*.html")
        if READER_NAME.fullmatch(path.name) and path.is_file() and f"read/{path.name}" not in pages
    ]


def build():
    pages = render_site(load_content())
    for name, html in pages.items():
        path = ROOT / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(html, encoding="utf-8", newline="\n")
        print(f"Generated {name}")
    for path in obsolete_readers(ROOT, pages):
        path.unlink()


if __name__ == "__main__":
    build()
