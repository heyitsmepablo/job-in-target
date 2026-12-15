"""Validador anti-alucinação.

Checagens determinísticas sobre o que o agente escreveu:
  - todo bullet cita `source_ids` existentes, da própria experiência;
  - números precisam estar nas conquistas citadas (ou no perfil, para resumo/carta);
  - tecnologias e nomes próprios precisam estar nas fontes citadas;
  - verbos de liderança só se a fonte também os usa;
  - skills precisam existir no perfil.

Não faz análise semântica: uma frase falsa sem número, sem termo técnico e sem
verbo de liderança passa. A revisão humana antes do envio continua necessária.
"""

from __future__ import annotations

import re
from typing import Any, Iterable

from .models import Experience, Job, Profile, TailoredCV
from .text import contains_phrase, normalize

_NUMBER = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)*)\s*(%|k\b|mil\b|M\b|x\b)?", re.I)
_WORD = re.compile(r"[^\W_][\w+#]*(?:[.\-/][\w+#]+)*[+#]*")

TECH_LEXICON = {
    "python", "java", "javascript", "typescript", "golang", "rust", "kotlin", "swift", "scala", "ruby",
    "php", "elixir", "docker", "kubernetes", "terraform", "ansible", "jenkins", "kafka", "rabbitmq",
    "redis", "postgres", "postgresql", "mysql", "mongodb", "elasticsearch", "graphql", "react", "angular",
    "vue", "svelte", "django", "flask", "fastapi", "spring", "rails", "laravel", "express", "nestjs",
    "aws", "azure", "gcp", "linux", "spark", "airflow", "databricks", "snowflake", "pytorch", "tensorflow",
    "langchain", "llm", "llms", "rag", "grpc", "microsservicos", "microservices", "serverless", "scrum",
}

_LEADERSHIP = re.compile(
    r"\b(lider\w*|coorden\w*|gerenci\w*|chefi\w*|led|leading|lead|manag\w*|headed|spearhead\w*|direct(ed|ing))\b"
)


def numbers_in(text: str) -> set[str]:
    found = set()
    for digits, suffix in _NUMBER.findall(text):
        digits = re.sub(r"[.,](?=\d{3}(?!\d))", "", digits).replace(",", ".")
        found.add(digits + ("%" if suffix == "%" else ""))
    return found


def _strong_tech(word: str) -> bool:
    if normalize(word) in TECH_LEXICON:
        return True
    if not any(c.isalpha() for c in word):
        return False
    return (
        any(c.isupper() for c in word[1:])
        or any(c in "+#" for c in word)
        or ("." in word and len(word) > 3)
    )


def terms_in(text: str, proper_nouns: bool) -> set[str]:
    """Termos que exigem lastro: tecnologias e, opcionalmente, nomes próprios."""
    out = set()
    for sentence in re.split(r"(?<=[.!?;:])\s+|\n+", text):
        for i, match in enumerate(_WORD.finditer(sentence)):
            word = match.group()
            if _strong_tech(word) or (proper_nouns and i > 0 and word[0].isupper() and len(word) > 2):
                out.add(word)
    return out


def _supported(term: str, corpus: str) -> bool:
    if contains_phrase(corpus, term):
        return True
    n = normalize(term)
    singular = n[:-1] if n.endswith("s") else n
    words = set(normalize(corpus).split())
    return singular in words or n + "s" in words


def _experience_header(exp: Experience) -> list[str]:
    return [exp.empresa, exp.cargo, exp.cargo_en or "", exp.local or "", exp.inicio, exp.fim or ""]


def _profile_corpus(profile: Profile) -> str:
    parts: list[str] = [*profile.skills, *profile.resumo.values(), profile.dados.cidade]
    for exp in profile.experiencias:
        parts += _experience_header(exp)
        for c in exp.conquistas:
            parts += [c.texto, *c.metricas, *c.skills]
    for ed in profile.formacao:
        parts += [ed.instituicao, ed.curso, ed.curso_en or "", ed.inicio or "", ed.fim or ""]
    for cert in profile.certificacoes:
        parts += [cert.nome, cert.emissor or "", cert.ano or ""]
    for lang in profile.idiomas:
        parts += [lang.idioma, lang.nivel, lang.idioma_en or "", lang.nivel_en or ""]
    return "\n".join(parts)


def _check_text(
    where: str, text: str, corpus: str, proper_nouns: bool, scope: str, ignore: Iterable[str] = ()
) -> list[str]:
    errors = []
    for number in sorted(numbers_in(text) - numbers_in(corpus)):
        errors.append(f"{where}: o número {number!r} não aparece {scope}")
    allowed = "\n".join([corpus, *ignore])
    for term in sorted(terms_in(text, proper_nouns)):
        if not _supported(term, allowed):
            errors.append(f"{where}: o termo {term!r} não aparece {scope}")
    return errors


def validate_cv(cv: TailoredCV, profile: Profile) -> list[str]:
    errors: list[str] = []
    experiences = {e.id: e for e in profile.experiencias}
    all_ids = {c.id for e in profile.experiencias for c in e.conquistas}
    seen: set[str] = set()

    if not cv.experiencias and profile.experiencias:
        errors.append("o CV não tem nenhuma experiência")
    for tailored in cv.experiencias:
        exp = experiences.get(tailored.id)
        if not exp:
            errors.append(f"experiência {tailored.id!r} não existe no perfil")
            continue
        if tailored.id in seen:
            errors.append(f"experiência {tailored.id!r} aparece mais de uma vez")
        seen.add(tailored.id)
        if len(tailored.bullets) > 6:
            errors.append(f"{tailored.id}: {len(tailored.bullets)} bullets; o máximo é 6")
        own = {c.id: c for c in exp.conquistas}
        for n, bullet in enumerate(tailored.bullets, 1):
            where = f"{tailored.id}, bullet {n}"
            if not bullet.source_ids:
                errors.append(f"{where}: sem source_ids")
                continue
            bad = [s for s in bullet.source_ids if s not in own]
            for s in bad:
                reason = "é de outra experiência" if s in all_ids else "não existe no perfil"
                errors.append(f"{where}: source_id {s!r} {reason}")
            if bad:
                continue
            sources = [own[s] for s in bullet.source_ids]
            corpus = "\n".join(
                [*_experience_header(exp), *(x for c in sources for x in [c.texto, *c.metricas, *c.skills])]
            )
            errors += _check_text(where, bullet.texto, corpus, True, "nas conquistas citadas")
            if _LEADERSHIP.search(normalize(bullet.texto)) and not _LEADERSHIP.search(normalize(corpus)):
                errors.append(f"{where}: afirma liderança/gestão, mas as conquistas citadas não")

    corpus = _profile_corpus(profile)
    errors += _check_text("resumo", cv.resumo, corpus, False, "no perfil")
    known = {normalize(s) for s in profile.skills}
    known |= {normalize(s) for e in profile.experiencias for c in e.conquistas for s in c.skills}
    for skill in cv.skills:
        if normalize(skill) not in known:
            errors.append(f"skills: {skill!r} não está no perfil")
    return errors


def validate_letter(letter: str, profile: Profile, job: Job, answers: list[dict[str, Any]]) -> list[str]:
    errors = []
    words = len(letter.split())
    if not 150 <= words <= 250:
        errors.append(f"carta: {words} palavras; o esperado é de 150 a 250")
    corpus = "\n".join([_profile_corpus(profile), *(str(a.get("resposta", "")) for a in answers)])
    errors += _check_text("carta", letter, corpus, False, "no perfil", ignore=[job.empresa, job.titulo])
    return errors


def validate_answers(
    responses: dict[str, str], profile: Profile, bank: list[dict[str, Any]]
) -> list[str]:
    corpus = "\n".join(
        [_profile_corpus(profile), profile.dados.telefone, *profile.dados.links.values(),
         *(str(a.get("resposta", "")) for a in bank)]
    )
    errors = []
    for question, answer in responses.items():
        errors += _check_text(f"resposta a {question!r}", answer, corpus, False, "no perfil nem no answers_bank")
    return errors
