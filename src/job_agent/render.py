"""CV e carta em PDF (Typst), com verificação de que o texto é extraível."""

from __future__ import annotations

import io
import json
from datetime import date
from pathlib import Path
from typing import Any

import typst
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from pypdf import PdfReader

from .config import UserError, templates_dir
from .models import Job, Profile, TailoredCV
from .text import normalize


def _period(start: str | None, end: str | None, lang: str, current_if_empty: bool) -> str:
    end = end or (("atual" if lang == "pt" else "present") if current_if_empty else "")
    return " – ".join(x for x in (start, end) if x)


def cv_data(cv: TailoredCV, profile: Profile) -> dict[str, Any]:
    lang = cv.idioma
    en = lang == "en"
    bullets = {e.id: [b.texto for b in e.bullets] for e in cv.experiencias}
    d = profile.dados
    return {
        "nome": d.nome,
        "contato": [x for x in (d.email, d.telefone, d.cidade) if x],
        "links": [v for v in d.links.values() if v],
        "resumo": cv.resumo,
        # Ordem, empresa, cargo e datas vêm sempre do perfil, nunca do agente.
        "experiencias": [
            {
                "empresa": e.empresa,
                "cargo": (e.cargo_en or e.cargo) if en else e.cargo,
                "local": e.local or "",
                "periodo": _period(e.inicio, e.fim, lang, True),
                "bullets": bullets[e.id],
            }
            for e in profile.experiencias if e.id in bullets
        ],
        "formacao": [
            {"instituicao": f.instituicao, "curso": (f.curso_en or f.curso) if en else f.curso,
             "periodo": _period(f.inicio, f.fim, lang, False)}
            for f in profile.formacao
        ],
        "skills": cv.skills,
        "idiomas": [
            f"{(i.idioma_en or i.idioma) if en else i.idioma} ({(i.nivel_en or i.nivel) if en else i.nivel})"
            for i in profile.idiomas
        ],
        "certificacoes": [", ".join(x for x in (c.nome, c.emissor, c.ano) if x) for c in profile.certificacoes],
    }


def _compile(template: str, data: dict[str, Any]) -> bytes:
    path = templates_dir() / template
    try:
        return typst.compile(str(path), root=str(templates_dir()),
                             sys_inputs={"data": json.dumps(data, ensure_ascii=False)})
    except RuntimeError as exc:
        raise UserError(f"falha ao gerar PDF com {template}: {exc}") from exc


def _verify(pdf: bytes, must_contain: str, max_pages: int, label: str) -> None:
    reader = PdfReader(io.BytesIO(pdf))
    if len(reader.pages) > max_pages:
        raise UserError(f"{label}: {len(reader.pages)} páginas; o máximo é {max_pages}. Reduza o conteúdo.")
    text = "".join(p.extract_text() or "" for p in reader.pages)
    if normalize(must_contain).replace(" ", "") not in normalize(text).replace(" ", ""):
        raise UserError(f"{label}: o texto do PDF não é extraível (um ATS não conseguiria ler)")


def render_cv(cv: TailoredCV, profile: Profile) -> bytes:
    pdf = _compile(f"cv_{cv.idioma}.typ", cv_data(cv, profile))
    _verify(pdf, profile.dados.nome, 2, "cv.pdf")
    return pdf


def render_letter(letter: str, profile: Profile, job: Job, lang: str) -> bytes:
    env = Environment(loader=FileSystemLoader(templates_dir()), undefined=StrictUndefined, autoescape=False)
    text = env.get_template("cover_letter.md.j2").render(
        corpo=letter.strip(), perfil=profile, vaga=job, idioma=lang, data=date.today()
    )
    pdf = _compile("letter.typ", {"texto": text})
    _verify(pdf, profile.dados.nome, 1, "carta.pdf")
    return pdf


def write_atomic(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)
