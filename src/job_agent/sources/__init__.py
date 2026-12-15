"""Coleta de vagas nas fontes com acesso público (sem login)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any, Callable

import httpx

from ..models import Preferences, utcnow
from ..text import contains_phrase
from ..tracker import _parse_date
from . import ashby, gupy, greenhouse, lever, remotive

PERIODS = {"24h": timedelta(days=1), "semana": timedelta(days=7), "mes": timedelta(days=30)}
BY_COMPANY: dict[str, Callable] = {"greenhouse": greenhouse.fetch, "lever": lever.fetch, "ashby": ashby.fetch}
BY_TERM: dict[str, Callable] = {"gupy": gupy.fetch, "remotive": remotive.fetch}


def client() -> httpx.Client:
    return httpx.Client(timeout=30, follow_redirects=True, headers={"User-Agent": "job-agent/0.1"})


def relevant(raw: dict[str, Any], terms: list[str]) -> bool:
    if not terms:
        return True
    text = f"{raw.get('titulo', '')}\n{raw.get('descricao', '')}"
    return any(contains_phrase(text, t) for t in terms)


def recent(raw: dict[str, Any], period: str) -> bool:
    published = _parse_date(raw.get("publicada_em"))
    return published is None or published >= utcnow() - PERIODS[period]


def search(prefs: Preferences, query: str | None = None, http: httpx.Client | None = None):
    """Devolve (vagas, erros). A falha de uma fonte não derruba as outras."""
    b = prefs.busca
    terms = [query] if query else [*b.cargos, *b.cargos_internacionais, *b.palavras_chave]
    national = b.cargos or b.palavras_chave
    by_term = {"gupy": national, "remotive": b.cargos_internacionais or national}
    if b.vagas:  # não consulta fonte de uma abrangência desativada
        if not b.vagas.nacionais:
            by_term["gupy"] = []
        if "remoto" not in b.vagas.internacionais:
            by_term["remotive"] = []
    jobs: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    own = http is None
    http = http or client()

    def run(label: str, fn: Callable, arg: str) -> None:
        try:
            jobs.extend(j for j in fn(http, arg, b) if recent(j, b.periodo) and relevant(j, terms))
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            errors.append({"fonte": label, "erro": f"{type(exc).__name__}: {exc}"})

    try:
        for name, fn in BY_COMPANY.items():
            if name not in b.fontes:
                continue
            for company in b.empresas_alvo_ats.get(name) or []:
                if company and company != "...":
                    run(f"{name}:{company}", fn, company)
        for name, fn in BY_TERM.items():
            if name not in b.fontes:
                continue
            for term in ([query] if query and by_term[name] else by_term[name]):
                run(f"{name}:{term}", fn, term)
    finally:
        if own:
            http.close()
    return jobs, errors
