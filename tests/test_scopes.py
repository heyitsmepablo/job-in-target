import httpx
import pytest

from job_agent import config, sources, tracker
from job_agent.matcher import hard_filter, job_scope
from job_agent.models import JobScopes, Preferences

ALL = ["remoto", "hibrido", "presencial"]


def job(local, modalidade, fonte="linkedin"):
    return tracker.build_job({"url": "https://example.com/1", "titulo": "Dev", "empresa": "Acme",
                              "local": local, "modalidade": modalidade, "fonte": fonte})


@pytest.mark.parametrize("local, fonte, expected", [
    ("São Paulo, SP", "linkedin", "nacionais"),
    ("Remote, Brazil; Remote, Canada", "greenhouse", "nacionais"),
    ("", "gupy", "nacionais"),
    ("Worldwide", "remotive", "internacionais"),
    ("New York, NY", "lever", "internacionais"),
    ("Remote - US", "ashby", "internacionais"),
    ("Remoto", "linkedin", None),
    ("Cidade Desconhecida", "linkedin", None),
    ("Belarus Business Campus", "linkedin", None),
])
def test_classification(local, fonte, expected):
    assert job_scope(job(local, None, fonte)) == expected


@pytest.mark.parametrize("nac, intl, local, modalidade, passa", [
    (ALL, ["remoto"], "São Paulo", "presencial", True),
    (ALL, ["remoto"], "London", "presencial", False),
    (ALL, ["remoto"], "London", "hibrido", False),
    (ALL, ["remoto"], "Worldwide", "remoto", True),
    ([], ["remoto"], "São Paulo", "remoto", False),
    (["remoto"], [], "Worldwide", "remoto", False),
    (["remoto"], ["remoto"], "São Paulo", "hibrido", False),
    (["remoto"], ["remoto"], "Lugar X", "presencial", False),
    (["remoto"], ["remoto"], "Lugar X", None, True),
    (ALL, ["remoto"], "London", None, True),
])
def test_filter(nac, intl, local, modalidade, passa):
    prefs = Preferences.model_validate({"busca": {"vagas": {"nacionais": nac, "internacionais": intl}}})
    assert (hard_filter(job(local, modalidade), prefs) is None) is passa


def test_old_format_still_works():
    prefs = Preferences.model_validate({"busca": {"modalidade": ["remoto"]}})
    assert hard_filter(job("London", "presencial"), prefs)
    assert hard_filter(job("London", "remoto"), prefs) is None


@pytest.mark.parametrize("value", [
    {"nacionais": [], "internacionais": []},
    {"nacionais": ["remot"]},
    {"internacional": ["remoto"]},
])
def test_typos_are_rejected(value):
    with pytest.raises(ValueError):
        JobScopes.model_validate(value)


@pytest.mark.parametrize("nac, intl, expected", [
    (ALL, ["remoto"], {("gupy", "Desenvolvedor"), ("remotive", "Developer")}),
    ([], ["remoto"], {("remotive", "Developer")}),
    (ALL, [], {("gupy", "Desenvolvedor")}),
])
def test_each_source_gets_the_right_terms(monkeypatch, nac, intl, expected):
    calls = set()
    for name in sources.BY_TERM:
        monkeypatch.setitem(sources.BY_TERM, name,
                            lambda http, term, _b, name=name: calls.add((name, term)) or [])
    prefs = Preferences.model_validate({"busca": {
        "cargos": ["Desenvolvedor"], "cargos_internacionais": ["Developer"],
        "vagas": {"nacionais": nac, "internacionais": intl},
    }})
    with httpx.Client() as http:
        sources.search(prefs, http=http)
    assert calls == expected


def test_list_jobs_exposes_scope():
    tracker.save_jobs([{"url": "https://example.com/2", "titulo": "Dev", "empresa": "B",
                        "local": "Worldwide", "modalidade": "remoto"}])
    assert tracker.list_jobs()[0]["abrangencia"] == "internacionais"
