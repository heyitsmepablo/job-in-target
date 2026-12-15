"""API pública de postings do Lever."""

from urllib.parse import quote


def fetch(http, company: str, _prefs):
    r = http.get(f"https://api.lever.co/v0/postings/{quote(company, safe='')}", params={"mode": "json"})
    r.raise_for_status()
    for j in r.json():
        cats = j.get("categories") or {}
        parts = [j.get("descriptionPlain") or ""]
        parts += [f"{x.get('text', '')}\n{x.get('content', '')}" for x in j.get("lists") or []]
        parts.append(j.get("additionalPlain") or "")
        yield {
            "fonte": "lever", "ats": "lever", "tipo_aplicacao": "ats_externo",
            "url": j["hostedUrl"], "url_ats": j.get("applyUrl") or j["hostedUrl"] + "/apply",
            "titulo": j["text"], "empresa": company,
            "local": cats.get("location") or "",
            "modalidade": j.get("workplaceType"),
            "descricao": "\n".join(p for p in parts if p.strip()),
            "publicada_em": j.get("createdAt"),
        }
