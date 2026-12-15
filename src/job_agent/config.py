"""Caminhos do projeto e leitura/escrita dos YAMLs em profile/."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

from .models import Preferences, Profile


class UserError(Exception):
    """Erro esperado, com mensagem pensada para ser mostrada ao agente/usuário."""


def root() -> Path:
    env = os.environ.get("JOB_AGENT_HOME")
    return Path(env).resolve() if env else Path(__file__).resolve().parents[2]


def profile_dir() -> Path:
    return root() / "profile"


def data_dir() -> Path:
    path = root() / "data"
    path.mkdir(parents=True, exist_ok=True)
    return path


def output_dir() -> Path:
    path = root() / "output"
    path.mkdir(parents=True, exist_ok=True)
    return path


def templates_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "templates"


def _load_yaml(path: Path) -> Any:
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise UserError(f"{path.name} não é um YAML válido: {exc}") from exc


def load_profile() -> Profile:
    path = profile_dir() / "master_profile.yaml"
    if not path.exists():
        raise UserError(
            "profile/master_profile.yaml não existe. Rode import_cv(path) com o currículo "
            "atual, revise o rascunho com o usuário e salve como master_profile.yaml "
            "(modelo em templates/examples/)."
        )
    try:
        return Profile.model_validate(_load_yaml(path) or {})
    except ValueError as exc:
        raise UserError(f"master_profile.yaml inválido: {exc}") from exc


def load_preferences() -> Preferences:
    path = profile_dir() / "preferences.yaml"
    if not path.exists():
        raise UserError(
            "profile/preferences.yaml não existe. Copie templates/examples/preferences.yaml "
            "para profile/ e ajuste com o usuário."
        )
    try:
        return Preferences.model_validate(_load_yaml(path) or {})
    except ValueError as exc:
        raise UserError(f"preferences.yaml inválido: {exc}") from exc


def load_answers() -> list[dict[str, Any]]:
    path = profile_dir() / "answers_bank.yaml"
    if not path.exists():
        return []
    data = _load_yaml(path) or {}
    return data.get("respostas") or []


def save_answer(question: str, answer: str) -> None:
    from .text import normalize

    answers = load_answers()
    key = normalize(question)
    for item in answers:
        known = [item.get("pergunta", ""), *(item.get("sinonimos") or [])]
        if key in {normalize(k) for k in known}:
            item["resposta"] = answer
            break
    else:
        answers.append({"pergunta": question.strip(), "resposta": answer})

    profile_dir().mkdir(parents=True, exist_ok=True)
    path = profile_dir() / "answers_bank.yaml"
    tmp = path.with_suffix(".yaml.tmp")
    tmp.write_text(
        yaml.safe_dump({"respostas": answers}, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    tmp.replace(path)
