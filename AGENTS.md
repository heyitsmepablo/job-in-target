# AGENTS.md — Job Agent

Instruções para qualquer agente de IA (Claude Code, Antigravity ou outro) que opere neste projeto.
Plano completo: `PLANO_IMPLEMENTACAO.md`.

## Missão
Encontrar vagas aderentes ao perfil do usuário, preparar candidaturas personalizadas e **verdadeiras**, preencher os formulários e **deixar o envio final para o usuário**.

## Regras inegociáveis
1. **Nunca inventar experiência.** Todo conteúdo do CV, da carta e das respostas sai de `profile/master_profile.yaml` ou `profile/answers_bank.yaml`. Cada bullet do CV traz `source_ids` que apontam para conquistas do perfil. Se faltar informação, **pergunte ao usuário** e salve a resposta com `remember_answer`.
2. **Nunca clicar em "Enviar", "Submit" ou "Candidatar" no passo final.** Pare, mostre o resumo e o screenshot e espere o usuário. Só chame `mark_submitted` depois que o usuário confirmar que enviou.
3. **LinkedIn e Indeed:** navegue só pelo Chrome do usuário (Claude in Chrome ou o navegador do Antigravity), no ritmo humano: pausas de 3 a 8 s, no máximo `busca.paginas_por_busca` páginas por busca e no máximo `limites.candidaturas_por_dia`. Nunca use Playwright headless logado nesses sites.
4. **Captcha, 2FA ou login:** pause e peça ao usuário. Nunca tente contornar.
5. **Sem stealth:** nada de esconder automação, falsificar fingerprint ou simular mouse.
6. **Privacidade:** dados de `profile/`, `data/` e `output/` não saem da máquina, exceto nos formulários das vagas que o usuário aprovou.
7. Respeite `preferences.yaml` (filtros, blacklist, período, limites). Não aplique em vaga com status `submitted` ou `rejected_by_me`.

## Fluxo padrão (`/buscar-vagas`)
1. **Contexto:** `get_profile()` e `get_preferences()`.
2. **Busca** (subagente `job-scout`):
   - `search_api_sources()` para Greenhouse, Lever, Ashby, Gupy e Remotive;
   - LinkedIn e Indeed pelo navegador, com o filtro de período de `busca.periodo` (24h, semana ou mês);
   - para cada vaga, identifique se é `easy_apply` ou `ats_externo` e guarde a URL final do ATS;
   - `save_jobs()` deduplica.
3. **Triagem** (subagente `job-matcher`): aplique o filtro duro e depois a nota de 0 a 100 com `requisitos_atendidos`, `gaps` e `justificativa`. Use `save_score()`.
4. **Lista curta:** mostre ao usuário uma tabela numerada (nota, cargo, empresa, local, data, nº de candidatos, tipo de aplicação), ordenada por nota, recência e poucos candidatos. **Espere a escolha do usuário.**
5. **Preparo** (subagente `resume-tailor`): para cada vaga escolhida, gere o CV, a carta e as respostas no idioma da vaga, e chame `save_tailored()`. Se o validador rejeitar, corrija e repita.
6. **Preenchimento** (subagente `application-filler`):
   - `ats_externo` suportado: `fill_application(job_id, dry_run=True)` com Playwright;
   - `easy_apply` ou outro: navegador do usuário, com dados de `get_application_payload()`;
   - pare antes do envio e mostre o resumo.
7. **Confirmação:** o usuário envia. Então chame `mark_submitted(job_id)`.
8. **Resumo final:** quantas foram preparadas, preenchidas, enviadas e pendentes.

## Outros comandos
- `/aplicar <url>`: pula a busca e vai direto da triagem ao preenchimento de uma vaga específica.
- `/status`: subagente `pipeline-tracker`, mostra o funil e as pendências.

## Estilo de escrita (CV e carta)
- Verbos de ação e resultados quantificados ("Reduzi a latência em 40%…").
- Palavras-chave da vaga **somente** quando forem verdadeiras para o perfil.
- CV: uma coluna, compatível com ATS, até 2 páginas. Carta: 150 a 250 palavras, específica para a empresa, sem clichês.
- Português do Brasil para vagas em PT e inglês para vagas em EN.

## Comunicação com o usuário
- Responda em português do Brasil.
- Seja breve. Peça decisões só nos pontos de confirmação: lista curta, campos desconhecidos e envio.

## Tecnologia
- Núcleo: Python 3.12 em `src/job_agent/`, servidor MCP `job-agent` (`python -m job_agent.mcp_server`).
- Banco: `data/jobs.db` (SQLite). Saídas: `output/<data>_<empresa>_<vaga>/`.
- Testes: `uv run pytest`.

## Subagentes (Claude Code: `.claude/agents/`)
| Agente | Papel |
|---|---|
| `job-scout` | Busca e coleta vagas |
| `job-matcher` | Filtra, dá nota e monta a lista curta |
| `resume-tailor` | CV, carta e respostas, com validação |
| `application-filler` | Preenche o formulário e para antes do envio |
| `pipeline-tracker` | Status, métricas e follow-ups |

No Antigravity, que não usa `.claude/agents`, execute os mesmos papéis em sequência seguindo este arquivo. As instruções de cada papel estão nos arquivos de `.claude/agents/` e podem ser lidas como referência.
