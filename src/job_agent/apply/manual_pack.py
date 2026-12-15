"""Pacote para aplicar à mão: um colar.md na pasta da vaga, ao lado dos PDFs."""

import json
from pathlib import Path

from ..models import Application, Job, Profile


def write(job: Job, app: Application, profile: Profile) -> Path:
    d = profile.dados
    lines = [
        f"# {job.titulo} — {job.empresa}", "",
        f"Link: {job.url_ats or job.url}", "",
        "## Dados", f"- Nome: {d.nome}", f"- E-mail: {d.email}",
        *([f"- Telefone: {d.telefone}"] if d.telefone else []),
        *([f"- Cidade: {d.cidade}"] if d.cidade else []),
        *(f"- {k}: {v}" for k, v in d.links.items()),
        "", "## Arquivos", "- cv.pdf", "- carta.pdf", "", "## Carta", "", app.carta, "",
    ]
    answers = json.loads(app.respostas_json)
    if answers:
        lines += ["## Respostas", ""]
        for q, a in answers.items():
            lines += [f"**{q}**", "", a, ""]
    path = Path(app.pasta) / "colar.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
