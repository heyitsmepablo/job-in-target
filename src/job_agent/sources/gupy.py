"""Portal público de vagas da Gupy.

Não há API pública documentada: a página de busca é Next.js e traz os resultados
em JSON no __NEXT_DATA__. Lemos só a primeira página (server-side) de cada termo.
Se o portal mudar, o erro aparece em `erros` sem derrubar as outras fontes.
"""

import json
import re
from urllib.parse import quote

_DATA = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)


def parse(page: str):
    match = _DATA.search(page)
    if not match:
        raise ValueError("portal da Gupy mudou: __NEXT_DATA__ não encontrado")
    for j in json.loads(match.group(1))["props"]["pageProps"]["initialJobList"]["data"]:
        yield {
            "fonte": "gupy", "ats": "gupy", "tipo_aplicacao": "ats_externo",
            "url": j["jobUrl"], "url_ats": j["jobUrl"],
            "titulo": j["name"], "empresa": j.get("careerPageName") or "?",
            "local": ", ".join(x for x in (j.get("city"), j.get("state")) if x),
            "modalidade": {"on-site": "onsite"}.get(j.get("workplaceType"), j.get("workplaceType")),
            "descricao": j.get("description") or "", "publicada_em": j.get("publishedDate"),
        }


def fetch(http, term: str, _prefs):
    r = http.get(f"https://portal.gupy.io/job-search/term={quote(term, safe='')}")
    r.raise_for_status()
    yield from parse(r.text)
