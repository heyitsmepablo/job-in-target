import pytest

from job_agent import config, validator
from job_agent.models import Job, TailoredCV


def errors_for(cv):
    return validator.validate_cv(TailoredCV.model_validate(cv), config.load_profile())


def test_valid_cv(cv):
    assert errors_for(cv) == []


@pytest.mark.parametrize("texto, ids, esperado", [
    ("Reduzi a latência", [], "sem source_ids"),
    ("Reduzi a latência", ["nao-existe"], "não existe no perfil"),
    ("Reduzi a latência em 75%", ["acme-latencia"], "75%"),
    ("Reduzi a latência em 40%", ["acme-migracao"], "40%"),
    ("Operei clusters Kubernetes", ["acme-latencia"], "Kubernetes"),
    ("operei clusters kubernetes", ["acme-latencia"], "kubernetes"),
    ("Entreguei integração com Salesforce", ["acme-latencia"], "Salesforce"),
    ("Liderei a migração de MySQL para PostgreSQL", ["acme-migracao"], "liderança"),
])
def test_rejects_unsupported_bullets(cv, texto, ids, esperado):
    cv["experiencias"][0]["bullets"] = [{"texto": texto, "source_ids": ids}]
    assert any(esperado in e for e in errors_for(cv)), errors_for(cv)


def test_unknown_experience(cv):
    cv["experiencias"][0]["id"] = "google"
    assert any("não existe no perfil" in e for e in errors_for(cv))


def test_unknown_skill(cv):
    cv["skills"].append("Haskell")
    assert any("Haskell" in e for e in errors_for(cv))


def test_summary_number(cv):
    cv["resumo"] = "Desenvolvedora com 12 anos de experiência."
    assert any("'12'" in e for e in errors_for(cv))


def test_agent_cannot_set_company_or_dates(cv):
    cv["experiencias"][0]["empresa"] = "Google"
    with pytest.raises(ValueError):
        TailoredCV.model_validate(cv)


@pytest.mark.parametrize("text, expected", [
    ("cresceu 1,5x", {"1.5"}), ("10.000 usuários", {"10000"}), ("10,000 users", {"10000"}), ("40 %", {"40%"}),
])
def test_number_normalization(text, expected):
    assert validator.numbers_in(text) == expected


def test_letter_length_and_claims(letter):
    profile, job = config.load_profile(), Job(fonte="x", url="x", titulo="Backend", empresa="Exemplo", hash="x")
    assert validator.validate_letter(letter, profile, job, []) == []
    assert any("palavras" in e for e in validator.validate_letter("curta", profile, job, []))
    assert any("Kubernetes" in e for e in validator.validate_letter(letter + " Kubernetes", profile, job, []))


def test_answers():
    profile = config.load_profile()
    assert validator.validate_answers({"Anos?": "Tenho 15 anos de Python"}, profile, [])
    assert not validator.validate_answers({"Salário?": "15000"}, profile, [{"resposta": "15000"}])
