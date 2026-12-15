"""Preenchimento de ponta a ponta, com Chromium headless e um formulário local."""

from pathlib import Path

import pytest

from job_agent import apply, config, tracker
from job_agent.apply import base

FORM = """<!DOCTYPE html><meta charset="utf-8">
<form id="f">
  <label for="first_name">First Name*</label><input id="first_name">
  <label for="last_name">Last Name*</label><input id="last_name">
  <label for="email">Email*</label><input id="email">
  <label>Phone <input name="phone"></label>
  <label for="resume">Attach</label><input type="file" id="resume">
  <label for="cover_letter">Attach</label><input type="file" id="cover_letter">
  <label for="why">Por que esta empresa?</label><textarea id="why"></textarea>
  <label for="visa">Precisa de visto?</label>
  <select id="visa"><option>Selecione</option><option>Sim</option><option>Não</option></select>
  <fieldset><legend>Trabalha remoto?</legend>
    <label><input type="radio" name="remote" value="s"> Sim</label>
    <label><input type="radio" name="remote" value="n"> Não</label>
  </fieldset>
  <label for="unknown">Qual o seu signo?</label><input id="unknown">
  <label><input type="checkbox" id="consent"> Aceito os termos</label>
  <button type="submit">Submit application</button>
</form>"""


def payload(job_id):
    data = apply.payload_for(job_id)
    data["respostas"].update({"Precisa de visto?": "Não", "Trabalha remoto?": "Sim"})
    return data


def test_fills_without_submitting_or_consenting(tailored):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        sent = []
        page.route("https://job-boards.greenhouse.io/**", lambda route: (
            sent.append(route.request.url), route.fulfill(body=FORM, content_type="text/html")))
        page.add_init_script(base.GUARD_JS)
        page.goto("https://job-boards.greenhouse.io/exemplo/jobs/1")
        report = apply.get_adapter_by_name("greenhouse").fill(page, payload(tailored))

        assert page.input_value("#first_name") == "Fulana"
        assert page.input_value("#last_name") == "de Tal"
        assert page.input_value("#email") == "fulana@example.com"
        assert page.input_value("[name=phone]") == "+55 11 90000-0000"
        assert page.input_value("#why") == "Gosto do produto."
        assert page.input_value("#visa") == "Não"
        assert page.is_checked("input[value=s]")
        assert page.eval_on_selector("#resume", "e => e.files[0].name") == "cv.pdf"
        assert page.eval_on_selector("#cover_letter", "e => e.files[0].name") == "carta.pdf"
        assert page.input_value("#unknown") == ""
        assert not page.is_checked("#consent")
        pending = {x["campo"] for x in report.pendentes}
        assert pending == {"Qual o seu signo?", "Aceito os termos"}

        # A guarda segura até um submit disparado por engano durante o preenchimento.
        page.evaluate("document.querySelector('#f').requestSubmit()")
        page.wait_for_timeout(500)
        assert len(sent) == 1
        browser.close()


@pytest.mark.parametrize("ats, url, expected", [
    ("lever", "https://jobs.lever.co/a/1", "https://jobs.lever.co/a/1/apply"),
    ("lever", "https://jobs.lever.co/a/1/apply", "https://jobs.lever.co/a/1/apply"),
    ("ashby", "https://jobs.ashbyhq.com/a/1", "https://jobs.ashbyhq.com/a/1/application"),
])
def test_form_urls(ats, url, expected):
    assert apply.get_adapter_by_name(ats).form_url(url) == expected


@pytest.mark.parametrize("url", [
    "https://www.linkedin.com/jobs/view/1", "https://br.indeed.com/viewjob?jk=1",
    "https://greenhouse.io.evil.com/x", "http://job-boards.greenhouse.io/x",
])
def test_playwright_refuses_other_hosts(url):
    assert not any(a.owns(url) for a in apply.ADAPTERS.values())


def test_worker_marks_filled(tailored, home, monkeypatch):
    page = home / "form.html"
    page.write_text(FORM)
    monkeypatch.setenv("JOB_AGENT_TEST", "1")
    monkeypatch.setenv("JOB_AGENT_HEADLESS", "1")
    data = payload(tailored)
    data["url"] = page.as_uri()
    result = apply.run_worker(data, timeout=60)
    assert result["ok"], result
    assert Path(result["screenshot"]).is_file()
    assert tracker.get_job(tailored).status == "filled"
    assert not list(config.data_dir().glob("fill-*"))


def test_worker_failure_becomes_needs_manual(tailored, home):
    page = home / "form.html"
    page.write_text(FORM)
    data = payload(tailored)
    data["url"] = page.as_uri()  # fora do domínio do ATS e sem JOB_AGENT_TEST
    result = apply.run_worker(data, timeout=60)
    assert not result["ok"]
    assert tracker.get_job(tailored).status == "needs_manual"


def test_no_adapter_gives_manual_pack(shortlisted, cv, letter):
    from job_agent import tailor
    saved = tracker.save_jobs([{"url": "https://example.com/v/9", "titulo": "Outra", "empresa": "Beta", "modalidade": "remoto"}])
    jid = saved["novas"][0]["id"]
    tracker.save_score(jid, {"nota": 95, "requisitos_atendidos": [], "gaps": [], "justificativa": ""})
    assert tailor.save_tailored(jid, cv, letter, {})["ok"]
    result = apply.fill_application(jid)
    assert result["status"] == "needs_manual"
    assert (Path(result["pasta"]) / "colar.md").is_file()
