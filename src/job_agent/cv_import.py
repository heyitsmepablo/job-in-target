"""Extrai o texto de um CV (PDF ou DOCX) e cria o rascunho do perfil-mestre."""

import re
from pathlib import Path
from typing import Any

import yaml
from docx import Document
from pypdf import PdfReader

from . import config
from .config import UserError


def extract_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return "\n".join(p.extract_text() or "" for p in PdfReader(path).pages).strip()
    if suffix == ".docx":
        doc = Document(str(path))
        lines = [p.text for p in doc.paragraphs]
        lines += [c.text for t in doc.tables for row in t.rows for c in row.cells]
        return "\n".join(x for x in lines if x.strip()).strip()
    raise UserError("formato não suportado: envie o CV em .pdf ou .docx")


def import_cv(path: str) -> dict[str, Any]:
    source = Path(path).expanduser()
    if not source.is_file():
        raise UserError(f"arquivo não encontrado: {source}")
    text = extract_text(source)
    if not text:
        raise UserError("não há texto extraível nesse arquivo (PDF escaneado?). Envie um DOCX ou um PDF com texto.")

    def first(pattern: str) -> str:
        m = re.search(pattern, text, re.I)
        return m.group(0).strip() if m else ""

    links = {
        "linkedin": first(r"(?:https?://)?(?:www\.)?linkedin\.com/in/[\w%-]+"),
        "github": first(r"(?:https?://)?(?:www\.)?github\.com/[\w-]+"),
    }
    draft = {
        "dados": {
            "nome": text.splitlines()[0].strip(),
            "email": first(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),
            "telefone": first(r"(?:\+?\d{1,3}\s?)?\(?\d{2}\)?\s?9?\d{4}[-\s]?\d{4}"),
            "cidade": "",
            "links": {k: v for k, v in links.items() if v},
        },
        "resumo": {}, "experiencias": [], "formacao": [], "skills": [], "idiomas": [], "certificacoes": [],
    }
    folder = config.profile_dir()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "master_profile.draft.yaml"
    header = "# RASCUNHO gerado por import_cv. Complete, revise e salve como master_profile.yaml.\n"
    body = yaml.safe_dump(draft, allow_unicode=True, sort_keys=False)
    raw = "\n# ---- texto extraído do CV ----\n" + "".join(f"# {line}\n" for line in text.splitlines())
    target.write_text(header + body + raw, encoding="utf-8")
    return {
        "rascunho": str(target), "texto": text,
        "instrucoes": (
            "Preencha experiencias (id, empresa, cargo, inicio, fim, conquistas[id, texto, metricas, skills]), "
            "formacao, skills e idiomas SOMENTE com o que está no texto, seguindo templates/examples/master_profile.yaml. "
            "Pergunte ao usuário as métricas e datas que faltam e peça que revise antes de salvar."
        ),
    }
