from .base import Adapter


class Greenhouse(Adapter):
    name = "greenhouse"
    domains = ("greenhouse.io",)
    resume_selectors = ('input[type="file"]#resume',)
    cover_selectors = ('input[type="file"]#cover_letter',)
