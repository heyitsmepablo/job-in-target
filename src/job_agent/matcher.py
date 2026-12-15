"""Filtro duro determinístico e ordenação da lista curta.

Só reprova o que dá para decidir com certeza. Localização, senioridade e idioma
dependem de leitura da descrição e ficam com o job-matcher (o agente).
"""

from __future__ import annotations

from typing import Any, Iterable

from .models import Job, Preferences
from .text import contains_phrase, normalize

_MODALITIES = {
    "remoto": "remoto", "remote": "remoto",
    "hibrido": "hibrido", "hybrid": "hibrido",
    "presencial": "presencial", "onsite": "presencial", "on site": "presencial",
}


def canonical_modality(value: str | None) -> str | None:
    return _MODALITIES.get(normalize(value))


_BRAZIL = (
    "brasil", "brazil", "sao paulo", "rio de janeiro", "belo horizonte", "curitiba", "porto alegre",
    "florianopolis", "recife", "salvador", "fortaleza", "brasilia", "campinas", "goiania", "manaus",
    "minas gerais", "parana", "santa catarina", "rio grande do sul", "bahia", "pernambuco", "ceara",
)
# Só evidência positiva: local desconhecido fica sem classificação, em vez de virar internacional.
_ABROAD = (
    "worldwide", "anywhere", "global", "latam", "latin america", "americas", "emea", "apac", "europe",
    "north america", "usa", "us", "united states", "uk", "united kingdom", "canada", "mexico", "argentina",
    "chile", "colombia", "uruguay", "portugal", "spain", "france", "germany", "netherlands", "ireland",
    "poland", "italy", "israel", "india", "japan", "china", "singapore", "australia",
    "new york", "san francisco", "london", "berlin", "lisbon", "lisboa", "madrid", "paris", "toronto",
)


def job_scope(job: Job) -> str | None:
    """'nacionais', 'internacionais' ou None quando o local não permite decidir."""
    # Brasil primeiro: "Remote, Brazil; Remote, Canada" aceita quem mora no Brasil.
    if any(contains_phrase(job.local, x) for x in _BRAZIL) or job.fonte == "gupy":
        return "nacionais"
    if any(contains_phrase(job.local, x) for x in _ABROAD):
        return "internacionais"
    return None


def _scope_filter(job: Job, prefs: Preferences) -> str | None:
    scopes = prefs.busca.vagas
    modality = canonical_modality(job.modalidade)
    if scopes is None:
        wanted = {canonical_modality(m) for m in prefs.busca.modalidade} - {None}
        if wanted and modality and modality not in wanted:
            return f"modalidade {modality} fora das preferências"
        return None
    scope = job_scope(job)
    if scope is None:
        if modality and modality not in {*scopes.nacionais, *scopes.internacionais}:
            return f"modalidade {modality} fora das preferências"
        return None
    allowed = getattr(scopes, scope)
    if not allowed:
        return f"vagas {scope} desativadas nas preferências"
    if modality and modality not in allowed:
        return f"modalidade {modality} fora das preferências para vagas {scope}"
    return None


def hard_filter(job: Job, prefs: Preferences) -> str | None:
    """Devolve o motivo da reprovação, ou None se a vaga passa."""
    f = prefs.filtros
    for company in f.blacklist_empresas:
        if contains_phrase(job.empresa, company):
            return f"empresa na blacklist: {company}"
    for term in f.blacklist_termos:
        if contains_phrase(f"{job.titulo}\n{job.descricao}", term):
            return f"termo na blacklist: {term}"
    reason = _scope_filter(job, prefs)
    if reason:
        return reason
    if f.salario_minimo is not None and job.salario is not None and job.salario < f.salario_minimo:
        return f"salário {job.salario:g} abaixo do mínimo {f.salario_minimo:g}"
    return None


def sort_jobs(jobs: Iterable[Job]) -> list[Job]:
    """Nota desc, depois mais recentes, depois menos candidatos (desconhecido por último)."""

    def key(job: Job) -> tuple[Any, ...]:
        day = job.publicada_em.date().toordinal() if job.publicada_em else 0
        applicants = job.n_candidatos if job.n_candidatos is not None else float("inf")
        return (-(job.nota if job.nota is not None else -1), -day, applicants)

    return sorted(jobs, key=key)
