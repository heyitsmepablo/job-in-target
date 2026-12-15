"""API pública do Remotive (só vagas remotas). A aplicação acontece em sites variados."""


def fetch(http, term: str, _prefs):
    r = http.get("https://remotive.com/api/remote-jobs", params={"search": term, "limit": 50})
    r.raise_for_status()
    for j in r.json()["jobs"]:
        yield {
            "fonte": "remotive", "tipo_aplicacao": "manual",
            "url": j["url"], "titulo": j["title"], "empresa": j["company_name"],
            "local": j.get("candidate_required_location") or "", "modalidade": "remote",
            "descricao": j.get("description") or "", "publicada_em": j.get("publication_date"),
        }
