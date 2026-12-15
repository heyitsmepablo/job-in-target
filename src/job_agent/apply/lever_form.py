from urllib.parse import urlsplit, urlunsplit

from .base import Adapter


class Lever(Adapter):
    name = "lever"
    domains = ("lever.co",)
    resume_selectors = ('input[type="file"][name="resume"]',)

    def form_url(self, url: str) -> str:
        p = urlsplit(url)
        path = p.path.rstrip("/")
        if not path.endswith("/apply"):
            path += "/apply"
        return urlunsplit((p.scheme, p.netloc, path, p.query, ""))
