import shutil
from pathlib import Path

import pytest

from job_agent import tracker

EXAMPLES = Path(__file__).resolve().parents[1] / "templates" / "examples"


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    """Cada teste usa profile/, data/ e output/ próprios; nada toca nos dados reais."""
    monkeypatch.setenv("JOB_AGENT_HOME", str(tmp_path))
    (tmp_path / "profile").mkdir()
    for name in ("master_profile.yaml", "preferences.yaml", "answers_bank.yaml"):
        shutil.copy(EXAMPLES / name, tmp_path / "profile" / name)
    yield tmp_path
    tracker._engine_for.cache_clear()


@pytest.fixture
def job_id():
    result = tracker.save_jobs([{
        "url": "https://job-boards.greenhouse.io/exemplo/jobs/1", "titulo": "Backend", "empresa": "Exemplo",
        "modalidade": "remoto", "descricao": "Python e Kubernetes",
    }])
    return result["novas"][0]["id"]


@pytest.fixture
def shortlisted(job_id):
    tracker.save_score(job_id, {"nota": 90, "requisitos_atendidos": ["Python"], "gaps": [], "justificativa": "ok"})
    return job_id


@pytest.fixture
def cv():
    return {
        "idioma": "pt", "resumo": "Desenvolvedora backend com foco em Python e PostgreSQL.",
        "skills": ["Python", "Redis"],
        "experiencias": [{"id": "acme", "bullets": [
            {"texto": "Reduzi a latência p95 em 40% com cache em Redis", "source_ids": ["acme-latencia"]},
            {"texto": "Participei da migração de MySQL para PostgreSQL", "source_ids": ["acme-migracao"]},
        ]}],
    }


@pytest.fixture
def letter():
    return " ".join(["palavra"] * 180)


@pytest.fixture
def tailored(shortlisted, cv, letter):
    from job_agent import tailor
    result = tailor.save_tailored(shortlisted, cv, letter, {"Por que esta empresa?": "Gosto do produto."})
    assert result["ok"], result
    return shortlisted
