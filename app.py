import json
import os
import re
import tempfile
from pathlib import Path
from threading import Lock
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from build import (
    CONTENT, PAGES, ROOT, load_content, obsolete_readers, page_context,
    public_content, render_page, render_reader, render_site, templates,
)
from media import media_source, x_post_url

EDITOR_PORT = 8000
CODESPACE_HOST = ""
if os.environ.get("CODESPACES") == "true":
    name = os.environ.get("CODESPACE_NAME")
    domain = os.environ.get("GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN")
    if name and domain:
        CODESPACE_HOST = f"{name}-{EDITOR_PORT}.{domain}"

app = FastAPI()
allowed_hosts = ["localhost", "127.0.0.1", "[::1]"]
if CODESPACE_HOST:
    allowed_hosts.append(CODESPACE_HOST)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)
app.mount("/assets", StaticFiles(directory=ROOT / "assets"), name="assets")
app.mount("/preview/assets", StaticFiles(directory=ROOT / "assets"), name="preview-assets")

DRAFT_DIR = ROOT / ".editor-drafts"
DRAFT_FILE = DRAFT_DIR / "content.json"
MEDIA_DIR = DRAFT_DIR / "media"
MEDIA_NAME = r"[0-9a-f]{32}\.(?:png|jpg|gif|webp)"
MEDIA_REFERENCE = re.compile(r"/draft-media/(" + MEDIA_NAME + r")")
NO_STORE = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex"}
WRITE_LOCK = Lock()
MAX_IMAGE_BYTES = 12 * 1024 * 1024


@app.middleware("http")
async def same_origin_writes(request: Request, call_next):
    if request.method == "POST":
        origin = request.headers.get("origin")
        expected = {
            f"https://{CODESPACE_HOST}" if CODESPACE_HOST else str(request.base_url).rstrip("/")
        }
        if origin and origin not in expected:
            return JSONResponse({"detail": "Open the editor directly before saving changes."}, status_code=403)
        if CODESPACE_HOST and origin not in expected:
            return JSONResponse({"detail": "Use the private Site editor address in Codespaces."}, status_code=403)
    return await call_next(request)


class Revision(BaseModel):
    revision: str


class DraftUpdate(Revision):
    data: dict[str, str] | list[dict]


def editor_state():
    if DRAFT_FILE.is_file():
        return json.loads(DRAFT_FILE.read_text(encoding="utf-8"))
    content = load_content()
    return {"revision": "initial", "content": content, "base": dict(content)}


def require_revision(state, revision):
    if state["revision"] != revision:
        raise HTTPException(409, "Draft changed in another tab. Reload before saving or exporting.")


def atomic_write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
        temp = Path(output.name)
        try:
            output.write(value)
            output.close()
            temp.replace(path)
        finally:
            output.close()
            temp.unlink(missing_ok=True)


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=4) + "\n").encode("utf-8")


@app.get("/admin", response_class=HTMLResponse)
def admin():
    state = editor_state()
    context = page_context("admin.html", state["content"])
    return HTMLResponse(templates.get_template("admin.html").render(**context, revision=state["revision"]),
                        headers=NO_STORE)


@app.post("/api/save/{section}")
def save_draft(section: str, update: DraftUpdate):
    if section not in CONTENT:
        raise HTTPException(404, "Unknown content section.")
    if (section == "profile") != isinstance(update.data, dict):
        raise HTTPException(422, "Invalid content for this section.")
    if section != "profile":
        identifiers = [record.get("id") for record in update.data]
        if any(type(identifier) is not int for identifier in identifiers) or len(set(identifiers)) != len(identifiers):
            raise HTTPException(422, "Entries need unique numeric IDs.")
        if any(any(not isinstance(value, str) for key, value in record.items() if key != "id")
               for record in update.data):
            raise HTTPException(422, "Entry fields must be text.")
    if section == "tweets":
        for note in update.data:
            if note.get("media_url"):
                media = media_source(note["media_url"])
                if not media:
                    raise HTTPException(422, "Use a public X, YouTube, Vimeo, Spotify, image, audio, or video URL.")
                note["media_url"] = media["url"]
            if note.get("x_post_url"):
                normalized = x_post_url(note["x_post_url"])
                if not normalized:
                    raise HTTPException(422, "Paste the link to a public X post, including /status/ and its ID.")
                note["x_post_url"] = normalized
    with WRITE_LOCK:
        state = editor_state()
        require_revision(state, update.revision)
        state["content"][section] = update.data
        state["revision"] = uuid4().hex
        atomic_write(DRAFT_FILE, json_bytes(state))
    return {"revision": state["revision"]}


@app.post("/api/upload")
async def upload_image(file: UploadFile):
    data = await file.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "Images must be 12 MB or smaller.")
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        extension = "png"
    elif data.startswith(b"\xff\xd8\xff"):
        extension = "jpg"
    elif data.startswith((b"GIF87a", b"GIF89a")):
        extension = "gif"
    elif data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        extension = "webp"
    else:
        raise HTTPException(415, "Choose a PNG, JPEG, GIF, or WebP image.")
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    name = f"{uuid4().hex}.{extension}"
    (MEDIA_DIR / name).write_bytes(data)
    return {"url": f"/draft-media/{name}"}


@app.get("/draft-media/{name}")
def draft_media(name: str):
    if not re.fullmatch(MEDIA_NAME, name) or not (MEDIA_DIR / name).is_file():
        raise HTTPException(404)
    return FileResponse(MEDIA_DIR / name, headers={**NO_STORE, "X-Content-Type-Options": "nosniff"})


@app.get("/preview/", response_class=HTMLResponse)
@app.get("/preview/{page}", response_class=HTMLResponse)
def preview(page: str = "index.html"):
    if page not in PAGES:
        raise HTTPException(404)
    return HTMLResponse(render_page(page, editor_state()["content"], preview=True), headers=NO_STORE)


@app.get("/preview/read/{filename}", response_class=HTMLResponse)
def preview_reader(filename: str):
    html = render_reader(filename, editor_state()["content"], preview=True)
    if html is None:
        raise HTTPException(404)
    return HTMLResponse(html, headers=NO_STORE)


@app.get("/read/{filename}", response_class=HTMLResponse)
def public_reader(filename: str):
    html = render_reader(filename, public_content(load_content()))
    if html is None:
        raise HTTPException(404)
    return HTMLResponse(html)


def prepare_files(content):
    ready = public_content(content)
    media = {}

    def public_image(match):
        name = match[1]
        if not (MEDIA_DIR / name).is_file():
            raise HTTPException(409, "An image is missing from the saved draft.")
        target = ROOT / "assets" / "uploads" / name
        media[target] = (MEDIA_DIR / name).read_bytes()
        return f"/assets/uploads/{name}"

    for section, value in ready.items():
        serialized = json.dumps(value, ensure_ascii=False)
        ready[section] = json.loads(MEDIA_REFERENCE.sub(public_image, serialized))

    pages = render_site(ready)
    files = {**media, **{ROOT / name: html.encode("utf-8") for name, html in pages.items()}}
    files.update({path: None for path in obsolete_readers(ROOT, pages)})
    files.update({ROOT / "data" / f"{name}.json": json_bytes(value) for name, value in ready.items()})
    return ready, files


@app.post("/api/prepare")
def prepare_site(update: Revision):
    with WRITE_LOCK:
        state = editor_state()
        require_revision(state, update.revision)
        if "base" in state and state["base"] != load_content():
            raise HTTPException(409, "The published content files changed after this draft started. Review the changes in Source Control before preparing this draft.")
        ready, planned = prepare_files(state["content"])
        state["base"] = ready
        state["revision"] = uuid4().hex
        planned[DRAFT_FILE] = json_bytes(state)

        originals = {path: path.read_bytes() if path.exists() else None for path in planned}
        written = []
        try:
            for path, value in planned.items():
                if value != originals[path]:
                    if value is None:
                        path.unlink()
                    else:
                        atomic_write(path, value)
                    written.append(path)
        except OSError as error:
            for path in reversed(written):
                if originals[path] is None:
                    path.unlink(missing_ok=True)
                else:
                    atomic_write(path, originals[path])
            raise HTTPException(500, "Could not prepare the files. Your draft is still saved.") from error
    return {"revision": state["revision"]}


@app.get("/", response_class=HTMLResponse)
@app.get("/{page}", response_class=HTMLResponse)
def public_page(page: str = ""):
    if not page:
        if CODESPACE_HOST:
            return RedirectResponse("/admin")
        page = "index.html"
    if page in ("work", "blogs", "tweets"):
        page += ".html"
    if page not in PAGES:
        raise HTTPException(404)
    return render_page(page, public_content(load_content()))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=EDITOR_PORT)
