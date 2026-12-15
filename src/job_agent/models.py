"""Schemas: perfil, preferências, CV personalizado e tabelas do SQLite."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, NaiveDatetime, field_validator, model_validator
from sqlmodel import Field as Column
from sqlmodel import SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


# --------------------------------------------------------------------------- perfil


class Achievement(BaseModel):
    id: str
    texto: str
    metricas: list[str] = []
    skills: list[str] = []


class Experience(BaseModel):
    id: str
    empresa: str
    cargo: str
    cargo_en: str | None = None
    inicio: str
    fim: str | None = None  # vazio = emprego atual
    local: str | None = None
    conquistas: list[Achievement] = []

    @field_validator("inicio", "fim", mode="before")
    @classmethod
    def _as_str(cls, v):
        return None if v is None else str(v)


class Education(BaseModel):
    instituicao: str
    curso: str
    curso_en: str | None = None
    inicio: str | None = None
    fim: str | None = None

    @field_validator("inicio", "fim", mode="before")
    @classmethod
    def _as_str(cls, v):
        return None if v is None else str(v)


class Certification(BaseModel):
    nome: str
    emissor: str | None = None
    ano: str | None = None

    @field_validator("ano", mode="before")
    @classmethod
    def _as_str(cls, v):
        return None if v is None else str(v)


class Language(BaseModel):
    idioma: str
    nivel: str
    idioma_en: str | None = None
    nivel_en: str | None = None


class PersonalData(BaseModel):
    nome: str
    email: str
    telefone: str = ""
    cidade: str = ""
    links: dict[str, str] = {}


class Profile(BaseModel):
    dados: PersonalData
    resumo: dict[str, str] = {}
    experiencias: list[Experience] = []
    formacao: list[Education] = []
    skills: list[str] = []
    idiomas: list[Language] = []
    certificacoes: list[Certification] = []

    @model_validator(mode="after")
    def _unique_ids(self):
        seen: set[str] = set()
        for exp in self.experiencias:
            for item_id in [exp.id, *(c.id for c in exp.conquistas)]:
                if item_id in seen:
                    raise ValueError(f"id duplicado no perfil: {item_id!r}")
                seen.add(item_id)
        return self


# --------------------------------------------------------------------- preferências


Modality = Literal["remoto", "hibrido", "presencial"]


class JobScopes(BaseModel):
    """Modalidades aceitas por abrangência. Lista vazia = não quero esse tipo de vaga."""

    model_config = ConfigDict(extra="forbid")
    nacionais: list[Modality] = ["remoto", "hibrido", "presencial"]
    internacionais: list[Modality] = ["remoto"]

    @model_validator(mode="after")
    def _not_empty(self):
        if not self.nacionais and not self.internacionais:
            raise ValueError("habilite pelo menos uma modalidade em nacionais ou internacionais")
        return self


class SearchPrefs(BaseModel):
    cargos: list[str] = []
    cargos_internacionais: list[str] = []
    vagas: JobScopes | None = None  # ausente = sem separação, vale só `modalidade`
    palavras_chave: list[str] = []
    localizacao: list[str] = []
    modalidade: list[str] = []
    senioridade: list[str] = []
    periodo: Literal["24h", "semana", "mes"] = "semana"
    paginas_por_busca: int = Field(3, ge=1, le=10)
    fontes: list[str] = ["linkedin", "indeed", "gupy", "greenhouse", "lever", "ashby", "remotive"]
    empresas_alvo_ats: dict[str, list[str]] = {}


class Filters(BaseModel):
    blacklist_empresas: list[str] = []
    blacklist_termos: list[str] = []
    idiomas_vaga: list[str] = ["pt", "en"]
    salario_minimo: float | None = None


class Triage(BaseModel):
    nota_minima: int = Field(70, ge=0, le=100)
    priorizar: list[str] = ["recentes", "poucos_candidatos"]


class Limits(BaseModel):
    candidaturas_por_dia: int = Field(15, ge=0)
    sessoes_por_dia: int = 2
    pausa_entre_acoes_seg: tuple[float, float] = (3, 8)


class Sending(BaseModel):
    confirmacao_humana: Literal["sempre"] = "sempre"


class Preferences(BaseModel):
    busca: SearchPrefs = SearchPrefs()
    filtros: Filters = Filters()
    triagem: Triage = Triage()
    limites: Limits = Limits()
    envio: Sending = Sending()


# ----------------------------------------------- saída do LLM (nota e personalização)


class Score(BaseModel):
    nota: int = Field(ge=0, le=100)
    requisitos_atendidos: list[str]
    gaps: list[str]
    justificativa: str


class Bullet(BaseModel):
    model_config = ConfigDict(extra="forbid")
    texto: str = Field(min_length=1)
    source_ids: list[str]


class TailoredExperience(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str  # empresa, cargo e datas vêm do perfil a partir deste id
    bullets: list[Bullet]


class TailoredCV(BaseModel):
    model_config = ConfigDict(extra="forbid")
    idioma: Literal["pt", "en"]
    resumo: str
    experiencias: list[TailoredExperience]
    skills: list[str]


# --------------------------------------------------------------------------- tabelas


class Status(StrEnum):
    found = "found"
    filtered_out = "filtered_out"
    scored = "scored"
    shortlisted = "shortlisted"
    rejected_by_me = "rejected_by_me"
    tailored = "tailored"
    filled = "filled"
    needs_manual = "needs_manual"
    submitted = "submitted"
    interview = "interview"
    offer = "offer"
    rejected = "rejected"


class Job(SQLModel, table=True):
    id: int | None = Column(default=None, primary_key=True)
    fonte: str
    url: str = Column(index=True)
    url_ats: str | None = None
    titulo: str
    empresa: str
    local: str = ""
    modalidade: str | None = None
    descricao: str = ""
    publicada_em: NaiveDatetime | None = None
    n_candidatos: int | None = None
    salario: float | None = None
    tipo_aplicacao: str = "manual"  # easy_apply | ats_externo | manual
    ats: str | None = None
    hash: str = Column(index=True)
    status: str = Column(default=Status.found, index=True)
    criada_em: NaiveDatetime = Column(default_factory=utcnow)
    nota: int | None = None
    score_json: str | None = None


class Application(SQLModel, table=True):
    job_id: int = Column(primary_key=True, foreign_key="job.id")
    pasta: str
    cv_json: str
    carta: str
    respostas_json: str
    atualizada_em: NaiveDatetime = Column(default_factory=utcnow)


class Event(SQLModel, table=True):
    id: int | None = Column(default=None, primary_key=True)
    job_id: int = Column(foreign_key="job.id", index=True)
    status: str
    nota: str = ""
    em: NaiveDatetime = Column(default_factory=utcnow)
