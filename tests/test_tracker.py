import pytest
import yaml

from job_agent import config, mcp_server, tailor, tracker
from job_agent.config import UserError
from job_agent.matcher import sort_jobs
from job_agent.models import Job

BASE = {"titulo": "Dev", "empresa": "Acme", "local": "São Paulo", "url": "https://example.com/vaga/1"}


def test_dedup_by_url_and_hash():
    assert len(tracker.save_jobs([BASE])["novas"]) == 1
    assert tracker.save_jobs([{**BASE, "titulo": "Outro", "url": "https://www.example.com/vaga/1/?utm_source=x"}])["duplicadas"]
    assert tracker.save_jobs([{**BASE, "local": "SAO PAULO", "url": "https://example.com/vaga/2"}])["duplicadas"]


@pytest.mark.parametrize("raw, expected", [
    ("https://www.linkedin.com/jobs/view/dev-at-acme-4012345?refId=abc", "https://linkedin.com/jobs/view/4012345"),
    ("https://www.linkedin.com/jobs/search/?currentJobId=4012345&f_TPR=r86400", "https://linkedin.com/jobs/view/4012345"),
    ("https://br.indeed.com/jobs?q=python&jk=abc123", "https://br.indeed.com/viewjob?jk=abc123"),
])
def test_canonical_urls(raw, expected):
    assert tracker.canonical_url(raw) == expected


def test_ats_detection_is_not_fooled_by_lookalike_hosts():
    assert tracker.detect_ats("https://jobs.lever.co/acme/1") == "lever"
    assert tracker.detect_ats("https://lever.co.evil.com/x") is None
    assert tracker.detect_ats("https://evilgreenhouse.io/x") is None


def test_invalid_entries_are_reported():
    result = tracker.save_jobs([{"titulo": "sem url"}, {**BASE, "url": "javascript:alert(1)"}])
    assert len(result["erros"]) == 2


@pytest.mark.parametrize("extra, motivo", [
    ({"titulo": "Estágio em Python"}, "termo"),
    ({"descricao": "Contratação PJ sem CLT"}, "termo"),
    ({"modalidade": "presencial", "local": "London"}, "modalidade"),
])
def test_hard_filter(extra, motivo):
    result = tracker.save_jobs([{**BASE, **extra}])
    assert motivo in result["filtradas"][0]["motivo"]


def test_hard_filter_matches_whole_words():
    assert tracker.save_jobs([{**BASE, "descricao": "estagiando em outra área"}])["novas"]


def test_score_decides_shortlist(job_id):
    score = {"nota": 40, "requisitos_atendidos": [], "gaps": [], "justificativa": "fraco"}
    assert tracker.save_score(job_id, score)["status"] == "scored"
    assert tracker.save_score(job_id, {**score, "nota": 70})["status"] == "shortlisted"


def test_sorting():
    def j(i, nota, day, n):
        from datetime import datetime
        return Job(id=i, fonte="x", url="x", titulo="x", empresa="x", hash="x", nota=nota,
                   publicada_em=datetime(2026, 12, day), n_candidatos=n)
    jobs = [j(1, 80, 10, 5), j(2, 90, 1, 99), j(3, 80, 12, 50), j(4, 80, 10, None), j(5, 80, 10, 2)]
    assert [x.id for x in sort_jobs(jobs)] == [2, 3, 5, 1, 4]


@pytest.mark.parametrize("status", ["submitted", "tailored", "scored", "interview", "filled", "qualquer"])
def test_cannot_skip_steps(job_id, status):
    with pytest.raises(UserError):
        tracker.update_status(job_id, status)


def test_mark_submitted_requires_filled(tailored):
    with pytest.raises(UserError):
        tracker.mark_submitted(tailored)
    tracker.update_status(tailored, "filled")
    assert tracker.mark_submitted(tailored)["status"] == "submitted"


def test_submitted_job_cannot_be_tailored_again(tailored, cv, letter):
    tracker.update_status(tailored, "filled")
    tracker.mark_submitted(tailored)
    with pytest.raises(UserError):
        tailor.save_tailored(tailored, cv, letter, {})


def test_rejected_by_me_is_terminal(shortlisted):
    tracker.update_status(shortlisted, "rejected_by_me")
    with pytest.raises(UserError):
        tracker.update_status(shortlisted, "shortlisted")


def test_daily_limit(tailored, home):
    path = home / "profile" / "preferences.yaml"
    prefs = yaml.safe_load(path.read_text())
    prefs["limites"]["candidaturas_por_dia"] = 0
    path.write_text(yaml.safe_dump(prefs))
    with pytest.raises(UserError, match="limite diário"):
        tracker.update_status(tailored, "filled")


def test_human_confirmation_cannot_be_disabled(home):
    path = home / "profile" / "preferences.yaml"
    path.write_text("envio:\n  confirmacao_humana: nunca\n")
    with pytest.raises(UserError):
        config.load_preferences()


def test_fill_refuses_non_dry_run(tailored):
    with pytest.raises(UserError, match="sempre feito pelo usuário"):
        mcp_server.fill_application(tailored, dry_run=False)


def test_stats(tailored):
    tracker.update_status(tailored, "filled")
    assert tracker.get_stats()["pendencias"]["aguardando_envio"][0]["id"] == tailored
    tracker.mark_submitted(tailored)
    tracker.update_status(tailored, "interview")
    stats = tracker.get_stats()
    assert stats["funil"]["enviadas"] == stats["funil"]["entrevistas"] == 1
    assert stats["por_fonte"]["manual"]["taxa_resposta"] == 1
