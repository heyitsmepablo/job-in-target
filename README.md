# Job Agent

Agente de IA que **busca vagas**, **avalia a aderência** ao seu perfil, **gera currículo e carta** para cada vaga, **preenche a candidatura** e **para antes do envio para você confirmar**.

Funciona no **Claude Code** e no **Antigravity CLI**, a partir do mesmo servidor MCP.

## Índice

- [Como funciona](#como-funciona)
- [Requisitos](#requisitos)
- [Instalação](#instalação)
- [Configuração](#configuração)
- [Uso](#uso)
- [Fontes suportadas](#fontes-suportadas)
- [Tools MCP](#tools-mcp)
- [Arquitetura](#arquitetura)
- [Segurança, privacidade e limitações](#segurança-privacidade-e-limitações)
- [Recursos opcionais](#recursos-opcionais)
- [Desenvolvimento](#desenvolvimento)
- [Solução de problemas](#solução-de-problemas)

## Como funciona

```
/buscar-vagas
   │
   ├─ 1. Busca          APIs públicas + LinkedIn/Indeed no seu Chrome
   ├─ 2. Triagem        filtro duro + nota de 0 a 100 → lista curta
   │                    ► você escolhe as vagas
   ├─ 3. Personalização CV e carta no idioma da vaga, validados contra o seu perfil
   ├─ 4. Preenchimento  abre o formulário, preenche e anexa os PDFs
   │                    ► para antes do botão "Enviar"
   ├─ 5. Envio          você revisa e envia
   └─ 6. Registro       a vaga é marcada como enviada
```

O raciocínio (dar nota, escrever o CV e a carta) é feito pelo agente que você usa, Claude ou Gemini. O servidor MCP fornece os dados, valida o resultado, gera os PDFs e guarda o histórico. **Não é necessária uma chave de API de LLM.**

## Requisitos

- Python 3.12
- [uv](https://docs.astral.sh/uv/)
- Claude Code ou Antigravity CLI (`agy`)
- Ambiente gráfico para revisar os formulários preenchidos (no Windows, o WSLg atende)
- Para LinkedIn e Indeed: Chrome com o Claude in Chrome, ou o navegador do Antigravity

## Instalação

A partir da pasta do projeto:

```bash
uv sync
uv run playwright install chromium
uv run pytest        # confere se está tudo certo
```

## Configuração

Seus dados ficam em `profile/`, que não é versionado.

### 1. Preferências e respostas padrão

```bash
mkdir -p profile
cp -n templates/examples/preferences.yaml templates/examples/answers_bank.yaml profile/
```

Edite `profile/preferences.yaml`. Os campos principais:

| Campo | O que define | Exemplo |
|---|---|---|
| `busca.cargos` | Cargos procurados em vagas nacionais | `["Desenvolvedor Backend"]` |
| `busca.cargos_internacionais` | Cargos procurados em vagas internacionais (em inglês) | `["Backend Engineer"]` |
| `busca.vagas.nacionais` | Modalidades aceitas no Brasil (`[]` = nenhuma) | `[remoto, hibrido, presencial]` |
| `busca.vagas.internacionais` | Modalidades aceitas fora do Brasil (`[]` = nenhuma) | `[remoto]` |
| `busca.localizacao` | Cidades aceitas para híbrido e presencial | `["São Paulo"]` |
| `busca.palavras_chave` | Termos adicionais de relevância | `["Python", "LLM"]` |
| `busca.periodo` | Idade máxima da vaga | `24h`, `semana` ou `mes` |
| `busca.fontes` | Onde procurar | `[linkedin, gupy, greenhouse]` |
| `busca.empresas_alvo_ats` | Empresas a consultar em cada ATS | `greenhouse: ["gitlab"]` |
| `filtros.blacklist_empresas` | Empresas descartadas | `["Empresa X"]` |
| `filtros.blacklist_termos` | Termos que descartam a vaga | `["estágio"]` |
| `triagem.nota_minima` | Nota para entrar na lista curta | `70` |
| `limites.candidaturas_por_dia` | Teto diário de candidaturas | `15` |

Alguns cenários comuns:

| Quero | `nacionais` | `internacionais` |
|---|---|---|
| Tudo no Brasil + internacional remoto | `[remoto, hibrido, presencial]` | `[remoto]` |
| Só remoto, de qualquer lugar | `[remoto]` | `[remoto]` |
| Só internacional remoto | `[]` | `[remoto]` |
| Só presencial e híbrido no Brasil | `[hibrido, presencial]` | `[]` |

A vaga é classificada pelo local anunciado. Quando o local não deixa claro, ela passa pelo filtro e o agente decide na triagem, onde também verifica se a vaga internacional aceita quem mora no Brasil.

> O slug de `empresas_alvo_ats` é o nome da empresa na URL do ATS: `job-boards.greenhouse.io/<slug>`, `jobs.lever.co/<slug>` ou `jobs.ashbyhq.com/<slug>`.

Depois edite `profile/answers_bank.yaml` com pretensão salarial, disponibilidade, visto e outras perguntas comuns dos formulários. Valores que começam com `PREENCHA` são ignorados no preenchimento automático.

### 2. Perfil-mestre

É a **única fonte** do que pode aparecer no seu currículo. Peça ao agente:

```
importa meu currículo de /caminho/para/cv.pdf
```

Ele aceita PDF ou DOCX e cria `profile/master_profile.draft.yaml`. Complete as métricas, revise e salve como `profile/master_profile.yaml`.

Cada conquista tem um `id`, que os bullets do CV gerado precisam citar:

```yaml
experiencias:
  - id: acme
    empresa: "Acme"
    cargo: "Desenvolvedora Backend"
    inicio: "03/2022"
    fim: null                      # null = emprego atual
    conquistas:
      - id: acme-latencia
        texto: "Reduzi a latência p95 da API de pedidos de 800ms para 480ms com cache em Redis"
        metricas: ["40%", "800ms", "480ms"]
        skills: ["Python", "Redis"]
```

O modelo completo está em [`templates/examples/master_profile.yaml`](templates/examples/master_profile.yaml).

### 3. Conectar o agente

**Claude Code:** abra o Claude Code nesta pasta e aprove o servidor `job-agent`, já declarado no `.mcp.json`. Para LinkedIn e Indeed, conecte o Claude in Chrome com `/chrome`.

**Antigravity CLI:** registre o servidor uma vez, a partir da pasta do projeto:

```bash
agy mcp add job-agent -- "$(command -v uv)" --directory "$PWD" run python -m job_agent.mcp_server
```

## Uso

| Comando | O que faz |
|---|---|
| `/buscar-vagas` | Fluxo completo: busca, triagem, lista curta, personalização e preenchimento |
| `/aplicar <url>` | O mesmo fluxo para uma vaga específica, sem a etapa de busca |
| `/status` | Funil, taxa de resposta por fonte e pendências |

Também dá para conversar normalmente:

- `aplica na 1, 3 e 5`
- `descarta a 2, não quero essa empresa`
- `enviei a candidatura da Acme`
- `a Acme me chamou para entrevista`

### Onde ficam os arquivos

Cada vaga preparada ganha uma pasta:

```
output/2026-12-15_acme_desenvolvedor-backend-42/
├── cv.pdf
├── carta.pdf
├── respostas.json
├── screenshot.png   # após o preenchimento via Playwright
└── colar.md         # tudo pronto para aplicar à mão, se precisar
```

### Status de uma vaga

```
found ──► scored (nota abaixo do mínimo)
  │
  └─────► shortlisted ──► tailored ──► filled ──► submitted ──► interview ──► offer
                                          │
                                          └──► needs_manual
```

Há ainda `filtered_out` (barrada por um filtro), `rejected_by_me` (você descartou) e `rejected` (a empresa recusou).

## Fontes suportadas

| Fonte | Busca | Preenchimento |
|---|---|---|
| Greenhouse | API pública, por empresa | Playwright |
| Lever | API pública, por empresa | Playwright |
| Ashby | API pública, por empresa | Playwright |
| Gupy | Portal público, por cargo (1ª página) | Navegador do agente ou manual |
| Remotive | API pública, por cargo | Navegador do agente ou manual |
| LinkedIn | Agente, no seu Chrome logado | Agente, no seu Chrome |
| Indeed | Agente, no seu Chrome logado | Agente, no seu Chrome |

## Tools MCP

| Tool | Descrição |
|---|---|
| `get_profile` | Perfil-mestre e banco de respostas |
| `get_preferences` | Preferências de busca, filtros e limites |
| `import_cv` | Cria o rascunho do perfil a partir de um PDF ou DOCX |
| `search_api_sources` | Busca nas fontes públicas e salva as vagas |
| `save_jobs` | Salva vagas coletadas pelo navegador, com deduplicação |
| `list_jobs` | Consulta o pipeline |
| `save_score` | Grava a nota da triagem |
| `save_tailored` | Valida CV, carta e respostas e gera os PDFs |
| `get_application_payload` | Dados para preencher no navegador |
| `fill_application` | Preenche Greenhouse, Lever ou Ashby, sem enviar |
| `mark_submitted` | Marca como enviada, após a sua confirmação |
| `update_status` | Atualiza o status de uma vaga |
| `get_stats` | Funil e métricas |
| `remember_answer` | Guarda uma resposta para os próximos formulários |
| `search_email_alerts` | Links de vagas nos alertas do Gmail (opcional) |
| `check_recruiter_replies` | E-mails de empresas às quais você se candidatou (opcional) |

## Arquitetura

```
├── AGENTS.md               # instruções e regras para qualquer agente
├── CLAUDE.md               # importa o AGENTS.md
├── .mcp.json               # servidor MCP para o Claude Code
├── .claude/
│   ├── agents/             # subagentes: scout, matcher, tailor, filler, tracker
│   └── skills/             # /buscar-vagas, /aplicar, /status
├── .agent/workflows/       # os mesmos comandos para o Antigravity
├── src/job_agent/
│   ├── mcp_server.py       # tools MCP
│   ├── models.py           # schemas e tabelas
│   ├── config.py           # caminhos e leitura do profile/
│   ├── tracker.py          # SQLite, deduplicação, status, métricas
│   ├── matcher.py          # filtro duro e ordenação
│   ├── validator.py        # validador anti-alucinação
│   ├── tailor.py           # valida e grava a personalização
│   ├── render.py           # PDFs com Typst
│   ├── cv_import.py        # leitura de PDF/DOCX
│   ├── sources/            # um módulo por fonte de vagas
│   └── apply/              # adaptadores de formulário e Playwright
├── templates/              # templates de CV e carta, e exemplos de configuração
├── scripts/rotina.sh       # rotina agendável
├── tests/
├── profile/                # seus dados            (não versionado)
├── data/                   # banco SQLite          (não versionado)
└── output/                 # PDFs e screenshots    (não versionado)
```

## Segurança, privacidade e limitações

**Envio**
- `fill_application` não clica em Enviar, não marca checkboxes (termos e consentimentos) e só responde perguntas cujo rótulo bate exatamente com uma resposta conhecida. O resto volta como pendência.
- No LinkedIn e no Indeed quem opera o navegador é o agente. Ali o "não enviar" é uma **instrução** do `AGENTS.md`, não uma trava de código. Acompanhe a sessão.
- Os termos do LinkedIn proíbem automação. O uso é por sua conta e risco.

**Veracidade**
- O validador barra `source_ids` inválidos, números, tecnologias e nomes sem lastro, skills fora do perfil e afirmações de liderança sem base.
- Ele não faz análise semântica: uma frase falsa sem nenhum desses elementos passa. **Leia o CV e a carta antes de enviar.**

**Privacidade**
- `profile/`, `data/`, `output/` e `.env` ficam fora do git.
- O que o agente lê pelas tools, incluindo o seu perfil, vai para o provedor do modelo em uso (Anthropic ou Google).

**Maturidade**
- O preenchimento por Playwright é testado com formulários locais; formulários reais variam e podem deixar campos pendentes.
- O fluxo de LinkedIn/Indeed e a leitura do Gmail ainda não foram validados contra contas reais.
- A Gupy não tem API pública: a busca lê o portal e pode quebrar se o site mudar.

## Recursos opcionais

### Gmail

Para `search_email_alerts` e `check_recruiter_replies`, crie um `.env` na raiz com uma [senha de app do Google](https://support.google.com/accounts/answer/185833):

```dotenv
GMAIL_USER=voce@gmail.com
GMAIL_APP_PASSWORD=xxxx
```

O acesso é por IMAP, em modo somente leitura.

### Rotina agendada

`scripts/rotina.sh` roda busca, triagem e preparo com o Claude Code em modo não interativo, sem acesso ao preenchimento nem ao envio. O log fica em `data/rotina.log`.

Para agendar no Windows com WSL (PowerShell, ajuste o caminho):

```powershell
schtasks /Create /TN "JobAgent" /SC WEEKLY /D MON,THU /ST 09:00 `
  /TR "wsl.exe bash -lc '/home/SEU_USUARIO/job-in-target/scripts/rotina.sh'"
```

## Desenvolvimento

```bash
uv run pytest                            # testes (usam diretórios temporários, não tocam nos seus dados)
uv run python -m job_agent.mcp_server    # sobe o servidor MCP por stdio
```

- **Nova fonte de vagas:** crie um módulo em `src/job_agent/sources/` com uma função `fetch()` e registre em `sources/__init__.py`.
- **Novo ATS:** crie uma subclasse de `Adapter` em `src/job_agent/apply/` e registre em `ADAPTERS`, em `apply/__init__.py`.
- **Layout do CV:** edite `templates/cv_pt.typ` e `templates/cv_en.typ`.

O plano original do projeto está em [`PLANO_IMPLEMENTACAO.md`](PLANO_IMPLEMENTACAO.md).

## Solução de problemas

| Problema | O que fazer |
|---|---|
| `master_profile.yaml não existe` | Faça o passo [Perfil-mestre](#2-perfil-mestre) |
| `preferences.yaml não existe` | Copie o exemplo, como no [passo 1](#1-preferências-e-respostas-padrão) |
| O agente não vê as tools | Confirme que o `uv` está no `PATH`, reinicie o agente e aprove o servidor `job-agent` |
| `Executable doesn't exist` do Playwright | Rode `uv run playwright install chromium` |
| Só gerou screenshot, sem abrir janela | Não há display disponível. No WSL, confira se o WSLg está ativo (`echo $DISPLAY`) |
| Vaga ficou em `needs_manual` | Abra o `colar.md` na pasta da vaga em `output/` e aplique à mão |
| `limite diário atingido` | Ajuste `limites.candidaturas_por_dia` ou continue no dia seguinte |
