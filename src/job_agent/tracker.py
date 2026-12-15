"""Persistência do pipeline em SQLite: deduplicação, status e métricas."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from functools import lru_cache
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit

from sqlmodel import Session, SQLModel, create_engine, select

from . import config
from .config import UserError
from .matcher import canonical_modality, hard_filter, job_scope, sort_jobs
from .models import Application, Event, Job, Score, Status
from .text import html_to_text, normalize


@lru_cache(maxsize=8)
def _engine_for(path: str):
    engine = create_engine(f"sqlite:///{path}")
    SQLModel.metadata.create_all(engine)
    return engine


def session() -> Session:
    return Session(_engine_for(str(config.data_dir() / "jobs.db")), expire_on_commit=False)


# ------------------------------------------------------------------ deduplicação


def canonical_url(url: str) -> str:
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").removeprefix("www.")
    query = parse_qs(parts.query)
    if host.endswith("linkedin.com"):
        match = re.search(r"/jobs/view/(?:[^/]*-)?(\d+)", parts.path)
        job_id = match.group(1) if match else (query.get("currentJobId") or [None])[0]
        if job_id:
            return f"https://linkedin.com/jobs/view/{job_id}"
    if "indeed." in host and query.get("jk"):
        return f"https://{host}/viewjob?jk={query['jk'][0]}"
    kept = {
        k: v for k, v in query.items()
        if not k.startswith("utm_") and k not in {"ref", "refId", "trackingId", "trk", "source", "jobBoardSource"}
    }
    return urlunsplit(("https", host, parts.path.rstrip("/"), urlencode(kept, doseq=True), ""))


def job_hash(empresa: str, titulo: str, local: str) -> str:
    key = "|".join(normalize(x) for x in (empresa, titulo, local))
    return hashlib.sha256(key.encode()).hexdigest()


def detect_ats(url: str | None) -> str | None:
    host = (urlsplit(url or "").hostname or "").casefold()
    for name, domains in {
        "greenhouse": ("greenhouse.io",),
        "lever": ("lever.co",),
        "ashby": ("ashbyhq.com",),
        "gupy": ("gupy.io",),
        "workday": ("myworkdayjobs.com", "workday.com"),
    }.items():
        if any(host == d or host.endswith("." + d) for d in domains):
            return name
    return None


def _parse_date(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    try:
        if isinstance(value, (int, float)):
            dt = datetime.fromtimestamp(value / 1000 if value > 1e11 else value, timezone.utc)
        elif isinstance(value, datetime):
            dt = value
        else:
            dt = datetime.fromisoformat(str(value))
    except (ValueError, OverflowError, OSError):
        return None
    if dt.tzinfo:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def build_job(raw: dict[str, Any]) -> Job:
    missing = [k for k in ("url", "titulo", "empresa") if not str(raw.get(k) or "").strip()]
    if missing:
        raise ValueError(f"campos obrigatórios ausentes: {', '.join(missing)}")
    url_ats = raw.get("url_ats") or None
    for u in filter(None, (raw["url"], url_ats)):
        if urlsplit(u).scheme not in {"http", "https"}:
            raise ValueError(f"URL deve ser http(s): {u}")
    ats = detect_ats(url_ats or raw["url"]) or raw.get("ats") or None
    tipo = raw.get("tipo_aplicacao") or ("ats_externo" if ats else "manual")
    if tipo not in {"easy_apply", "ats_externo", "manual"}:
        raise ValueError(f"tipo_aplicacao inválido: {tipo}")
    local = str(raw.get("local") or "").strip()
    return Job(
        fonte=str(raw.get("fonte") or "manual"),
        url=canonical_url(raw["url"]),
        url_ats=url_ats,
        titulo=str(raw["titulo"]).strip(),
        empresa=str(raw["empresa"]).strip(),
        local=local,
        modalidade=canonical_modality(raw.get("modalidade")),
        descricao=html_to_text(raw.get("descricao")),
        publicada_em=_parse_date(raw.get("publicada_em")),
        n_candidatos=raw.get("n_candidatos"),
        salario=raw.get("salario"),
        tipo_aplicacao=tipo,
        ats=ats,
        hash=job_hash(str(raw["empresa"]), str(raw["titulo"]), local),
    )


def save_jobs(raws: list[dict[str, Any]]) -> dict[str, Any]:
    prefs = config.load_preferences()
    result: dict[str, Any] = {"novas": [], "duplicadas": [], "filtradas": [], "erros": []}
    with session() as db:
        for raw in raws:
            try:
                job = build_job(raw)
            except (ValueError, TypeError) as exc:
                result["erros"].append({"vaga": raw.get("titulo") or raw.get("url"), "erro": str(exc)})
                continue
            existing = db.exec(select(Job).where((Job.hash == job.hash) | (Job.url == job.url))).first()
            if existing:
                result["duplicadas"].append({"id": existing.id, "status": existing.status, "titulo": existing.titulo})
                continue
            reason = hard_filter(job, prefs)
            if reason:
                job.status = Status.filtered_out
            db.add(job)
            db.flush()
            db.add(Event(job_id=job.id, status=job.status, nota=reason or ""))
            entry = {"id": job.id, "titulo": job.titulo, "empresa": job.empresa, "fonte": job.fonte}
            if reason:
                result["filtradas"].append({**entry, "motivo": reason})
            else:
                result["novas"].append(entry)
        db.commit()
    return result


# ------------------------------------------------------------------------ status

S = Status
# `submitted` fica fora deste mapa de propósito: só mark_submitted() chega lá.
TRANSITIONS: dict[Status, set[Status]] = {
    S.found: {S.filtered_out, S.rejected_by_me},
    S.filtered_out: {S.found},
    S.scored: {S.shortlisted, S.filtered_out, S.rejected_by_me},
    S.shortlisted: {S.filtered_out, S.rejected_by_me, S.needs_manual},
    S.rejected_by_me: set(),
    S.tailored: {S.filled, S.needs_manual, S.rejected_by_me},
    S.filled: {S.needs_manual, S.rejected_by_me},
    S.needs_manual: {S.filled, S.rejected_by_me},
    S.submitted: {S.interview, S.offer, S.rejected},
    S.interview: {S.offer, S.rejected},
    S.offer: {S.rejected},
    S.rejected: set(),
}


def _get(db: Session, job_id: int) -> Job:
    job = db.get(Job, job_id)
    if not job:
        raise UserError(f"vaga {job_id} não existe")
    return job


def get_job(job_id: int) -> Job:
    with session() as db:
        return _get(db, job_id)


def get_application(job_id: int) -> Application:
    with session() as db:
        app = db.get(Application, job_id)
    if not app:
        raise UserError(f"a vaga {job_id} ainda não tem CV/carta. Rode save_tailored antes.")
    return app


def check_daily_limit(job_id: int) -> None:
    limit = config.load_preferences().limites.candidaturas_por_dia
    start = datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
    start_utc = start.astimezone(timezone.utc).replace(tzinfo=None)
    with session() as db:
        ids = set(db.exec(
            select(Event.job_id).where(Event.em >= start_utc, Event.status.in_([S.filled, S.submitted]))
        ).all())
    if job_id not in ids and len(ids) >= limit:
        raise UserError(f"limite diário atingido ({len(ids)}/{limit} candidaturas hoje). Continue amanhã.")


def update_status(job_id: int, status: str, note: str = "") -> dict[str, Any]:
    try:
        new = Status(status)
    except ValueError:
        raise UserError(f"status inválido: {status!r}. Válidos: {', '.join(Status)}") from None
    if new == S.submitted:
        raise UserError("use mark_submitted(job_id), e só depois que o usuário confirmar que enviou.")
    if new == S.tailored:
        raise UserError("o status tailored só é definido por save_tailored(), após a validação.")
    if new == S.scored:
        raise UserError("o status scored só é definido por save_score().")
    if new == S.filled:
        check_daily_limit(job_id)
    with session() as db:
        job = _get(db, job_id)
        old = Status(job.status)
        if new != old and new not in TRANSITIONS[old]:
            raise UserError(f"transição inválida: {old} → {new}")
        job.status = new
        db.add(job)
        db.add(Event(job_id=job_id, status=new, nota=note))
        db.commit()
    return {"id": job_id, "de": old, "para": new}


def mark_submitted(job_id: int) -> dict[str, Any]:
    with session() as db:
        job = _get(db, job_id)
        if job.status not in {S.filled, S.needs_manual}:
            raise UserError(f"só dá para marcar como enviada uma vaga filled ou needs_manual (atual: {job.status})")
        job.status = S.submitted
        db.add(job)
        db.add(Event(job_id=job_id, status=S.submitted))
        db.commit()
    return {"id": job_id, "status": S.submitted}


def save_score(job_id: int, score: dict[str, Any]) -> dict[str, Any]:
    try:
        parsed = Score.model_validate(score)
    except ValueError as exc:
        raise UserError(f"score inválido: {exc}") from exc
    minimum = config.load_preferences().triagem.nota_minima
    with session() as db:
        job = _get(db, job_id)
        if job.status not in {S.found, S.scored, S.shortlisted}:
            raise UserError(f"a vaga {job_id} está em {job.status}; só vagas em triagem recebem nota")
        job.nota = parsed.nota
        job.score_json = parsed.model_dump_json()
        job.status = S.shortlisted if parsed.nota >= minimum else S.scored
        db.add(job)
        db.add(Event(job_id=job_id, status=job.status, nota=f"nota {parsed.nota}"))
        db.commit()
        return {"id": job_id, "nota": parsed.nota, "status": job.status}


def save_application(app: Application) -> None:
    with session() as db:
        job = _get(db, app.job_id)
        db.merge(app)
        job.status = S.tailored
        db.add(job)
        db.add(Event(job_id=app.job_id, status=S.tailored))
        db.commit()


# ---------------------------------------------------------- consultas e métricas


def list_jobs(
    status: str | None = None,
    min_score: int | None = None,
    job_id: int | None = None,
    include_description: bool | None = None,
) -> list[dict[str, Any]]:
    if include_description is None:
        include_description = job_id is not None or status in {S.found, S.shortlisted}
    query = select(Job)
    if status:
        query = query.where(Job.status == status)
    if min_score is not None:
        query = query.where(Job.nota >= min_score)
    if job_id is not None:
        query = query.where(Job.id == job_id)
    with session() as db:
        jobs = sort_jobs(db.exec(query).all())
    out = []
    for job in jobs:
        item = job.model_dump(mode="json", exclude={"hash", "score_json", "descricao"}, exclude_none=True)
        item["abrangencia"] = job_scope(job) or "indefinida"
        if job.score_json:
            item["score"] = json.loads(job.score_json)
        if include_description:
            item["descricao"] = job.descricao
        out.append(item)
    return out


def get_stats() -> dict[str, Any]:
    with session() as db:
        jobs = db.exec(select(Job)).all()
        events = db.exec(select(Event).order_by(Event.id)).all()
    reached: dict[int, set[str]] = {}
    sent_at: dict[int, datetime] = {}
    for e in events:
        reached.setdefault(e.job_id, set()).add(e.status)
        if e.status == S.submitted:
            sent_at[e.job_id] = e.em

    def count(*statuses: str) -> int:
        return sum(1 for r in reached.values() if r & set(statuses))

    by_source: dict[str, dict[str, Any]] = {}
    by_status: dict[str, int] = {}
    followups, now = [], datetime.now(timezone.utc).replace(tzinfo=None)
    for job in jobs:
        by_status[job.status] = by_status.get(job.status, 0) + 1
        src = by_source.setdefault(job.fonte, {"encontradas": 0, "enviadas": 0, "respostas": 0})
        src["encontradas"] += 1
        r = reached.get(job.id, set())
        if S.submitted in r:
            src["enviadas"] += 1
            if r & {S.interview, S.offer, S.rejected}:
                src["respostas"] += 1
        if job.status == S.submitted and (now - sent_at[job.id]).days > 10:
            followups.append({"id": job.id, "titulo": job.titulo, "empresa": job.empresa,
                              "dias": (now - sent_at[job.id]).days})
    for src in by_source.values():
        src["taxa_resposta"] = round(src["respostas"] / src["enviadas"], 2) if src["enviadas"] else None

    def pending(status: Status) -> list[dict[str, Any]]:
        return [{"id": j.id, "titulo": j.titulo, "empresa": j.empresa, "url": j.url_ats or j.url}
                for j in jobs if j.status == status]

    return {
        "funil": {
            "encontradas": len(jobs),
            "lista_curta": count(S.shortlisted),
            "preparadas": count(S.tailored),
            "preenchidas": count(S.filled),
            "enviadas": count(S.submitted),
            "entrevistas": count(S.interview),
            "ofertas": count(S.offer),
        },
        "por_status": by_status,
        "por_fonte": by_source,
        "pendencias": {
            "aguardando_envio": pending(S.filled),
            "needs_manual": pending(S.needs_manual),
            "follow_up": followups,
        },
    }
