import io
import json
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest
from docx import Document
from pypdf import PdfReader

from job_agent import config, cv_import, render, sources, tailor, tracker
from job_agent.models import TailoredCV
from job_agent.sources import email_alerts

NOW = datetime.now(timezone.utc)
ISO = NOW.isoformat()


def handler(request):
    host = request.url.host
    if host == "boards-api.greenhouse.io":
        if "quebrada" in request.url.path:
            return httpx.Response(500)
        return httpx.Response(200, json={"jobs": [
            {"id": 1, "title": "Python Engineer", "content": "&lt;p&gt;Django&lt;/p&gt;", "first_published": ISO},
            {"id": 2, "title": "Python antigo", "first_published": "2020-01-01T00:00:00Z"},
            {"id": 3, "title": "Contador", "first_published": ISO},
        ]})
    if host == "api.lever.co":
        return httpx.Response(200, json=[{"text": "Python Dev", "hostedUrl": "https://jobs.lever.co/b/1",
                                          "createdAt": NOW.timestamp() * 1000, "categories": {}}])
    if host == "api.ashbyhq.com":
        return httpx.Response(200, json={"jobs": [{"title": "Python SRE", "jobUrl": "https://jobs.ashbyhq.com/c/1", "publishedAt": ISO}]})
    if host == "remotive.com":
        return httpx.Response(200, json={"jobs": [{"url": "https://remotive.com/j/1", "title": "Python", "company_name": "R", "publication_date": ISO}]})
    data = {"props": {"pageProps": {"initialJobList": {"data": [
        {"name": "Dev Python", "careerPageName": "G", "jobUrl": "https://g.gupy.io/job/1", "publishedDate": ISO, "workplaceType": "remote"}]}}}}
    return httpx.Response(200, text=f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(data)}</script>')


def test_all_sources_with_isolated_failure():
    prefs = config.load_preferences()
    prefs.busca.cargos, prefs.busca.palavras_chave = ["Python"], []
    prefs.busca.cargos_internacionais = []
    prefs.busca.empresas_alvo_ats = {"greenhouse": ["a", "quebrada"], "lever": ["b"], "ashby": ["c"]}
    with httpx.Client(transport=httpx.MockTransport(handler)) as http:
        jobs, errors = sources.search(prefs, http=http)
    assert sorted(j["fonte"] for j in jobs) == ["ashby", "greenhouse", "gupy", "lever", "remotive"]
    assert [e["fonte"] for e in errors] == ["greenhouse:quebrada"]
    gh = next(tracker.build_job(j) for j in jobs if j["fonte"] == "greenhouse")
    assert gh.descricao == "Django" and gh.ats == "greenhouse"


def test_email_link_extraction():
    body = ('<a href="https://www.linkedin.com/comm/jobs/view/4012345?trk=x&amp;a=1">a</a> '
            'https://www.linkedin.com/jobs/view/4012345 https://br.indeed.com/rc/clk?jk=abc&amp;from=ja '
            'https://evil.com/jobs/view/1')
    assert email_alerts.extract_job_links(body) == [
        "https://linkedin.com/jobs/view/4012345", "https://br.indeed.com/viewjob?jk=abc"]


@pytest.mark.parametrize("lang, heading", [("pt", "EXPERIÊNCIA"), ("en", "EXPERIENCE")])
def test_render_cv(cv, lang, heading):
    pdf = render.render_cv(TailoredCV.model_validate({**cv, "idioma": lang}), config.load_profile())
    text = "".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf)).pages)
    assert "Fulana de Tal" in text and heading in text and "Acme" in text


def test_save_tailored_writes_files(tailored):
    folder = Path(tracker.get_application(tailored).pasta)
    assert {p.name for p in folder.iterdir()} == {"cv.pdf", "carta.pdf", "respostas.json"}


def test_save_tailored_rejects_without_writing(shortlisted, cv, letter, home):
    cv["skills"].append("Haskell")
    result = tailor.save_tailored(shortlisted, cv, letter, {})
    assert not result["ok"]
    assert not list(config.output_dir().iterdir())
    assert tracker.get_job(shortlisted).status == "shortlisted"


def test_import_docx(home):
    doc = Document()
    for line in ("Ciclano Silva", "ciclano@example.com", "linkedin.com/in/ciclano"):
        doc.add_paragraph(line)
    path = home / "cv.docx"
    doc.save(path)
    before = (home / "profile" / "master_profile.yaml").read_text()
    result = cv_import.import_cv(str(path))
    assert "ciclano@example.com" in Path(result["rascunho"]).read_text()
    assert (home / "profile" / "master_profile.yaml").read_text() == before


def test_remember_answer_upserts():
    config.save_answer("Salary expectations", "15000")
    config.save_answer("Cor favorita?", "azul")
    answers = config.load_answers()
    assert answers[0]["resposta"] == "15000" and answers[-1]["resposta"] == "azul"
