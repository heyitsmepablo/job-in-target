"""API pública de job postings do Ashby."""

from urllib.parse import quote


def fetch(http, org: str, _prefs):
    r = http.get(f"https://api.ashbyhq.com/posting-api/job-board/{quote(org, safe='')}")
    r.raise_for_status()
    for j in r.json()["jobs"]:
        if j.get("isListed") is False:
            continue
        yield {
            "fonte": "ashby", "ats": "ashby", "tipo_aplicacao": "ats_externo",
            "url": j["jobUrl"], "url_ats": j.get("applyUrl") or j["jobUrl"] + "/application",
            "titulo": j["title"], "empresa": org,
            "local": j.get("location") or "",
            "modalidade": "remote" if j.get("isRemote") and not j.get("workplaceType") else j.get("workplaceType"),
            "descricao": j.get("descriptionPlain") or j.get("descriptionHtml") or "",
            "publicada_em": j.get("publishedAt"),
        }
