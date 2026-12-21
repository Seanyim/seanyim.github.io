import re
from pathlib import PurePosixPath
from urllib.parse import parse_qs, urlsplit

YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be", "www.youtube-nocookie.com"}
VIMEO_HOSTS = {"vimeo.com", "www.vimeo.com", "player.vimeo.com"}
IMAGE_TYPES = {".avif", ".gif", ".jpeg", ".jpg", ".png", ".webp"}
AUDIO_TYPES = {".m4a", ".mp3", ".oga", ".ogg", ".wav"}
VIDEO_TYPES = {".mp4", ".webm"}


def x_post_url(value):
    if not isinstance(value, str):
        return ""
    match = re.fullmatch(
        r"https://(?:www\.)?(?:x\.com|twitter\.com)/([A-Za-z0-9_]{1,15}|i/web)/status/(\d{1,22})/?(?:[?#].*)?",
        value.strip(), flags=re.ASCII | re.IGNORECASE,
    )
    return f"https://x.com/{match[1]}/status/{match[2]}" if match else ""


def media_source(value):
    if not isinstance(value, str):
        return None
    url = value.strip()
    if re.search(r"[\s\\\x00-\x1f\x7f]", url):
        return None
    try:
        parts = urlsplit(url)
        host = parts.hostname
        if parts.scheme != "https" or not host or parts.username is not None or parts.port not in (None, 443):
            return None
    except ValueError:
        return None

    post = x_post_url(url)
    if post:
        return {"kind": "x", "label": "X", "url": post}

    segments = parts.path.rstrip("/").lstrip("/").split("/")
    if host in YOUTUBE_HOSTS:
        video_id = ""
        if host == "youtu.be" and len(segments) == 1:
            video_id = segments[0]
        elif segments == ["watch"]:
            video_id = parse_qs(parts.query).get("v", [""])[0]
        elif len(segments) == 2 and segments[0] in {"shorts", "live", "embed"}:
            video_id = segments[1]
        if re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
            return {"kind": "player", "label": "YouTube", "url": url,
                    "src": f"https://www.youtube-nocookie.com/embed/{video_id}"}
    elif host in VIMEO_HOSTS:
        video_id = segments[-1]
        expected_path = ["video", video_id] if host == "player.vimeo.com" else [video_id]
        if segments == expected_path and re.fullmatch(r"[0-9]{1,15}", video_id):
            return {"kind": "player", "label": "Vimeo", "url": url,
                    "src": f"https://player.vimeo.com/video/{video_id}?dnt=1"}
    elif host == "open.spotify.com":
        if segments[0] == "embed" or re.fullmatch(r"intl-[a-z]{2}", segments[0]):
            segments = segments[1:]
        if len(segments) == 2:
            media_type, item_id = segments
            if media_type in {"album", "artist", "episode", "playlist", "show", "track"} and re.fullmatch(r"[A-Za-z0-9]{22}", item_id):
                return {"kind": "spotify", "label": "Spotify", "url": url,
                        "src": f"https://open.spotify.com/embed/{media_type}/{item_id}"}

    extension = PurePosixPath(parts.path).suffix.lower()
    for kind, extensions in (("image", IMAGE_TYPES), ("audio", AUDIO_TYPES), ("video", VIDEO_TYPES)):
        if extension in extensions:
            return {"kind": kind, "label": kind, "url": url, "src": url}
    return None
