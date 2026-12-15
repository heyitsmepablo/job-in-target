# Plano de Implementação — Job Agent

Agente de IA que **busca vagas**, **avalia a aderência** ao seu perfil, **personaliza currículo, carta e respostas** para cada vaga, **preenche a candidatura** e **para antes do envio para você confirmar**.

Funciona no **Claude Code** e no **Antigravity CLI** a partir do mesmo núcleo.

---

## 1. Decisões de projeto

| Decisão | Escolha | Motivo |
|---|---|---|
| Núcleo | Python 3.12 exposto como **servidor MCP** | Os dois agentes (Claude Code e Antigravity) suportam MCP, então não há lógica duplicada |
| Instruções | `AGENTS.md` como fonte única de verdade | O Antigravity lê `AGENTS.md`; o `CLAUDE.md` só importa `@AGENTS.md` |
| Subagentes | `.claude/agents/*.md` (Claude Code) | Especialização: busca, triagem, personalização, preenchimento |
| Navegação no LinkedIn e Indeed | **Seu Chrome real**: Claude in Chrome no Claude Code, navegador integrado no Antigravity | Usa sua sessão logada, no ritmo humano e com você supervisionando, o que mantém o risco baixo |
| ATS de empresas (Greenhouse, Lever, Ashby) | APIs públicas para buscar e **Playwright** para preencher | Estável e sem risco para contas pessoais |
| Envio | **Sempre confirmado por você** | Evita erro e protege a conta |
| Veracidade | **Validador anti-alucinação** | Todo bullet do CV precisa apontar para um fato do perfil-mestre |
| Persistência | SQLite (`data/jobs.db`) | Deduplicação, histórico e métricas |
| PDF | Typst ou HTML para PDF (Playwright) | Layout compatível com ATS: uma coluna, sem tabelas nem imagens |

---

## 2. Fluxo do usuário

```
/buscar-vagas
   │
   ├─ 1. BUSCA       job-scout lê LinkedIn, Indeed, Gupy e ATS (período configurável)
   ├─ 2. TRIAGEM     job-matcher aplica filtro duro e nota de 0 a 100 → lista curta
   │                 ► você escolhe: "aplica na 1, 3 e 5"
   ├─ 3. PREPARO     resume-tailor gera CV, carta e respostas, e o validador confere
   ├─ 4. PREENCHE    application-filler abre a vaga, preenche e anexa o PDF
   │                 ► PARA no botão "Enviar" e mostra o resumo + screenshot
   ├─ 5. CONFIRMA    você revisa e clica em Enviar (ou pede ajuste)
   └─ 6. REGISTRA    status = applied no SQLite
```

---

## 3. Estrutura de pastas

```
job-agent/
├── AGENTS.md                    # instruções-mestre (Claude + Antigravity)
├── CLAUDE.md                    # @AGENTS.md
├── PLANO_IMPLEMENTACAO.md       # este arquivo
├── .mcp.json                    # MCP para o Claude Code
├── .claude/
│   ├── agents/                  # subagentes
│   │   ├── job-scout.md
│   │   ├── job-matcher.md
│   │   ├── resume-tailor.md
│   │   ├── application-filler.md
│   │   └── pipeline-tracker.md
│   └── skills/                  # atalhos /buscar-vagas, /aplicar, /status
├── .agent/                      # rules/workflows do Antigravity (espelham as skills)
├── profile/                     # NÃO versionar (dados pessoais)
│   ├── master_profile.yaml
│   ├── preferences.yaml
│   └── answers_bank.yaml
├── templates/
│   ├── cv_pt.typ  / cv_en.typ
│   └── cover_letter.md.j2
├── src/job_agent/
│   ├── mcp_server.py
│   ├── models.py                # Pydantic: Job, Profile, Application
│   ├── sources/
│   │   ├── greenhouse.py  lever.py  ashby.py
│   │   ├── gupy.py  remotive.py
│   │   └── email_alerts.py      # alertas do LinkedIn/Indeed via Gmail
│   ├── matcher.py
│   ├── tailor.py
│   ├── validator.py
│   ├── render.py
│   ├── apply/
│   │   ├── base.py
│   │   ├── greenhouse_form.py  lever_form.py  ashby_form.py
│   │   └── manual_pack.py       # pacote para colar à mão
│   └── tracker.py
├── output/<data>_<empresa>_<vaga>/   # cv.pdf, carta.pdf, respostas.json, screenshot.png
├── data/jobs.db
├── tests/
└── pyproject.toml
```

---

## 4. Configuração (`profile/preferences.yaml`)

```yaml
busca:
  cargos: ["Desenvolvedor Backend", "Engenheiro de Software", "AI Engineer"]
  palavras_chave: ["Python", "Node", "LLM"]
  localizacao: ["Remoto", "São Paulo"]
  modalidade: [remoto, hibrido]
  senioridade: [pleno, senior]
  periodo: semana            # 24h | semana | mes   (Indeed: 1, 3, 7, 14 dias)
  paginas_por_busca: 3
  fontes: [linkedin, indeed, gupy, greenhouse, lever, ashby]
  empresas_alvo_ats:         # para as APIs públicas de ATS
    greenhouse: ["nubank", "..."]
    lever: ["..."]

filtros:
  blacklist_empresas: []
  blacklist_termos: ["estágio", "PJ sem CLT"]
  idiomas_vaga: [pt, en]
  salario_minimo: null

triagem:
  nota_minima: 70
  priorizar: [recentes, poucos_candidatos]

limites:
  candidaturas_por_dia: 15
  sessoes_por_dia: 2
  pausa_entre_acoes_seg: [3, 8]   # ritmo humano

envio:
  confirmacao_humana: sempre      # nunca mudar para LinkedIn/Indeed
```

**Período recomendado:** `mes` na primeira rodada e depois `semana` (rodando 1 a 2 vezes por semana) ou `24h` (rodando todo dia). A deduplicação no SQLite evita repetir vagas.

---

## 5. Fases

### Fase 0: setup (0,5 dia)
- [x] `pyproject.toml` (uv): `mcp`, `pydantic`, `sqlmodel`, `httpx`, `playwright`, `pyyaml`, `jinja2`, `typst` ou `weasyprint`, `pypdf`, `python-docx`
- [x] `.gitignore` com `profile/`, `data/`, `output/` e `.env`
- [x] `playwright install chromium`

### Fase 1: perfil-mestre (1–2 dias)
- [x] Schema `Profile` em `models.py`: experiências → conquistas com `id`, métricas e tags de skill
- [x] Tool `import_cv(path)`: lê o CV atual (PDF ou DOCX) e gera um rascunho de `master_profile.yaml`
- [ ] Revisão manual: completar métricas e detalhes que o CV não tem
- [ ] `answers_bank.yaml` com pretensão salarial, disponibilidade, visto, PCD, links, "por que esta empresa" (modelo) etc.

**Pronto quando** o perfil tiver cada conquista com `id` único e pelo menos uma métrica, quando houver.

### Fase 2: coleta de vagas (2–3 dias)
- [x] Schema `Job` normalizado: `id`, `fonte`, `url`, `titulo`, `empresa`, `local`, `modalidade`, `descricao`, `publicada_em`, `n_candidatos`, `tipo_aplicacao` (`easy_apply`, `ats_externo` ou `manual`), `ats`
- [x] Fontes via API: Greenhouse, Lever, Ashby (endpoints públicos por empresa), Remotive e Gupy
- [ ] LinkedIn e Indeed via navegador (subagente `job-scout`), usando o filtro de período e no máximo `paginas_por_busca`
- [x] Opcional: `email_alerts.py`, que lê alertas de vaga do Gmail
- [x] Detectar quando "Candidatar-se" leva a um ATS externo e guardar a URL do ATS
- [x] Deduplicação por hash(`empresa` + `titulo` + `local`) e por URL

### Fase 3: triagem (1–2 dias)
- [x] Filtro duro com `preferences.yaml`
- [x] Nota do LLM em JSON: `{nota, requisitos_atendidos[], gaps[], justificativa}`
- [x] Ordenação: nota, recência e poucos candidatos
- [x] Lista curta apresentada como tabela numerada

### Fase 4: personalização (3–4 dias)
- [x] `tailor.py` seleciona de 4 a 6 conquistas por experiência, reescreve com as palavras-chave da vaga (só as verdadeiras) e adapta o resumo
- [x] Idioma automático: vaga em inglês gera CV em inglês
- [x] Carta de 150 a 250 palavras, específica para a empresa e a vaga
- [x] Respostas às perguntas do formulário a partir do `answers_bank` e do perfil
- [x] **`validator.py`**: cada bullet traz `source_ids`; ids inexistentes ou afirmações sem lastro fazem regenerar
- [x] `render.py` gera o PDF, que é validado com `pypdf` (texto extraível = ATS consegue ler)

### Fase 5: preenchimento + confirmação (4–6 dias)
- **5a. ATS de empresas (Playwright)**
  - [x] Adaptadores para Greenhouse, Lever e Ashby; Gupy e Workday na v2
  - [x] `fill_application(job_id, dry_run=True)` preenche, anexa e tira screenshot, **sem enviar**
- **5b. LinkedIn Easy Apply e Indeed (seu Chrome)**
  - [ ] O subagente `application-filler` usa o Claude in Chrome (ou o navegador do Antigravity)
  - [x] Os dados vêm da tool MCP `get_application_payload(job_id)`
  - [ ] Ele para no último passo, antes de "Enviar"
- **Para ambos**
  - [x] Captcha ou login: o agente pausa e pede sua ação, nunca contorna
  - [x] Campo desconhecido: o agente pergunta e salva a resposta no `answers_bank`
  - [x] Depois que você confirmar: `mark_submitted(job_id)`
  - [x] Sem adaptador: `manual_pack` gera uma pasta com tudo pronto para colar

### Fase 6: servidor MCP (1–2 dias)

| Tool | Descrição |
|---|---|
| `get_profile()` / `get_preferences()` | contexto para os agentes |
| `import_cv(path)` | rascunho do perfil-mestre |
| `search_api_sources(query?)` | coleta via APIs públicas |
| `save_jobs(jobs[])` | grava as vagas coletadas pelo navegador (com deduplicação) |
| `list_jobs(status?, min_score?)` | consulta o pipeline |
| `save_score(job_id, score_json)` | grava a triagem |
| `save_tailored(job_id, cv_json, letter, answers)` | valida, renderiza PDF e grava |
| `get_application_payload(job_id)` | dados prontos para preencher |
| `fill_application(job_id, dry_run)` | Playwright para os ATS |
| `mark_submitted(job_id)` / `update_status(job_id, status, note)` | pipeline |
| `get_stats()` | métricas |
| `remember_answer(question, answer)` | alimenta o `answers_bank` |

O raciocínio (nota, redação) é feito **pelo próprio agente** (Claude ou Gemini). O MCP só fornece dados, valida e executa ações. Assim não é preciso uma API de LLM separada.

### Fase 7: integração com os agentes (1 dia)
- [x] `AGENTS.md` (fluxo, regras, tom) e `CLAUDE.md` com `@AGENTS.md`
- [x] `.claude/agents/`: `job-scout`, `job-matcher`, `resume-tailor`, `application-filler`, `pipeline-tracker`
- [x] `.claude/skills/`: `/buscar-vagas`, `/aplicar`, `/status`
- [x] `.mcp.json`: `{"mcpServers":{"job-agent":{"command":"uv","args":["run","python","-m","job_agent.mcp_server"]}}}`
- [x] Antigravity: registrar o mesmo servidor MCP na config de MCP e criar workflows equivalentes às skills em `.agent/` (conferir os caminhos na documentação da versão instalada)

### Fase 8: rotina e acompanhamento (1–2 dias)
- [ ] Agendamento (Agendador de Tarefas do Windows ou `/schedule`) só para busca, triagem e preparo. **O envio nunca é agendado.**
- [x] `/status`: funil (vistas → aprovadas → enviadas → entrevistas → ofertas) e taxa de resposta por fonte
- [x] Opcional: ler respostas de recrutadores no Gmail e atualizar o status

---

## 6. Status das vagas

```
found → scored → shortlisted → tailored → filled → submitted → interview → offer
                     └→ rejected_by_me          └→ needs_manual      └→ rejected
```

---

## 7. Regras de segurança da conta (LinkedIn e Indeed)

1. Navegar só no **seu Chrome logado**, nunca com Playwright headless logado.
2. Ritmo humano: pausas de 3 a 8 s, no máximo `paginas_por_busca` por busca e 1 a 2 sessões por dia.
3. No máximo 15 candidaturas por dia.
4. **O envio é sempre feito por você.**
5. Nada de stealth, falsificação de fingerprint ou contorno de captcha.
6. Vagas com ATS externo são aplicadas direto no ATS.

O risco é baixo, mas não é zero: os termos do LinkedIn proíbem automação.

---

## 8. Cronograma (MVP ≈ 3 semanas)

| Semana | Entregas |
|---|---|
| 1 | Fases 0–3: perfil, coleta (APIs + LinkedIn via navegador), triagem |
| 2 | Fase 4 + Fase 6: personalização, validador, PDF, servidor MCP |
| 3 | Fases 5, 7 e 8: preenchimento com confirmação, integração com Claude/Antigravity, `/status` |

**MVP pronto quando** `/buscar-vagas` gerar uma lista curta real, e pelo menos uma candidatura de Greenhouse ou Lever e uma de LinkedIn Easy Apply chegarem ao botão "Enviar" com o CV personalizado e validado.

---

## 9. Próximos passos
1. Enviar o currículo atual (PDF ou DOCX) → `import_cv`
2. Preencher `preferences.yaml` (cargos, local, período)
3. Começar a Fase 0
