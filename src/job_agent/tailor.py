"""Valida a personalização escrita pelo agente, renderiza os PDFs e grava tudo."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from . import config, render, tracker, validator
from .config import UserError
from .models import Application, Job, Status, TailoredCV
from .text import normalize


def folder_for(job: Job) -> Path:
    def slug(value: str, size: int) -> str:
        return re.sub(r"[^a-z0-9]+", "-", normalize(value))[:size].strip("-") or "x"

    name = f"{date.today().isoformat()}_{slug(job.empresa, 40)}_{slug(job.titulo, 50)}-{job.id}"
    return config.output_dir() / name


def save_tailored(job_id: int, cv_json: dict[str, Any], letter: str, answers: dict[str, str]) -> dict[str, Any]:
    job = tracker.get_job(job_id)
    if job.status not in {Status.shortlisted, Status.tailored, Status.filled, Status.needs_manual}:
        raise UserError(f"a vaga {job_id} está em {job.status}; só dá para personalizar vagas da lista curta")
    profile = config.load_profile()
    bank = config.load_answers()

    try:
        cv = TailoredCV.model_validate(cv_json)
    except ValidationError as exc:
        errors = [f"cv_json.{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()]
        return {"ok": False, "erros": errors}

    errors = [
        *validator.validate_cv(cv, profile),
        *validator.validate_letter(letter, profile, job, bank),
        *validator.validate_answers(answers, profile, bank),
    ]
    if errors:
        return {"ok": False, "erros": errors}

    cv_pdf = render.render_cv(cv, profile)
    letter_pdf = render.render_letter(letter, profile, job, cv.idioma)

    folder = folder_for(job)
    folder.mkdir(parents=True, exist_ok=True)
    render.write_atomic(folder / "cv.pdf", cv_pdf)
    render.write_atomic(folder / "carta.pdf", letter_pdf)
    (folder / "respostas.json").write_text(json.dumps(answers, ensure_ascii=False, indent=2), encoding="utf-8")
    # Um screenshot de um preenchimento anterior não corresponde mais a esta versão.
    (folder / "screenshot.png").unlink(missing_ok=True)

    tracker.save_application(Application(
        job_id=job_id, pasta=str(folder), cv_json=cv.model_dump_json(),
        carta=letter, respostas_json=json.dumps(answers, ensure_ascii=False),
    ))
    return {"ok": True, "pasta": str(folder), "arquivos": ["cv.pdf", "carta.pdf", "respostas.json"]}
