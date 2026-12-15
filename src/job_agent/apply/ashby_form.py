from urllib.parse import urlsplit, urlunsplit

from .base import Adapter


class Ashby(Adapter):
    name = "ashby"
    domains = ("ashbyhq.com",)
    resume_selectors = ('input[type="file"]#_systemfield_resume',)

    def form_url(self, url: str) -> str:
        p = urlsplit(url)
        path = p.path.rstrip("/")
        if not path.endswith("/application"):
            path += "/application"
        return urlunsplit((p.scheme, p.netloc, path, p.query, ""))
