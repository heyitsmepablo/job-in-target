"""API pública de job boards do Greenhouse."""

from urllib.parse import quote


def fetch(http, board: str, _prefs):
    r = http.get(f"https://boards-api.greenhouse.io/v1/boards/{quote(board, safe='')}/jobs", params={"content": "true"})
    r.raise_for_status()
    for j in r.json()["jobs"]:
        url = f"https://job-boards.greenhouse.io/{board}/jobs/{j['id']}"
        yield {
            "fonte": "greenhouse", "ats": "greenhouse", "tipo_aplicacao": "ats_externo",
            "url": url, "url_ats": url,
            "titulo": j["title"], "empresa": j.get("company_name") or board,
            "local": (j.get("location") or {}).get("name") or "",
            "descricao": j.get("content") or "",
            "publicada_em": j.get("first_published") or j.get("updated_at"),
        }
