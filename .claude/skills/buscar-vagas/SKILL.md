---
name: buscar-vagas
description: Busca vagas, faz a triagem, mostra a lista curta e prepara as candidaturas escolhidas
---

Execute o "Fluxo padrão" do `AGENTS.md`, do começo ao fim:

1. `get_profile()` e `get_preferences()`. Se o perfil ou as preferências não existirem, pare e conduza a configuração inicial descrita no `README.md`.
2. Papel `job-scout` (`.claude/agents/job-scout.md`): `search_api_sources()` e depois LinkedIn/Indeed pelo navegador do usuário, se estiverem em `busca.fontes`.
3. Papel `job-matcher` (`.claude/agents/job-matcher.md`): nota para cada vaga `found`.
4. Mostre a lista curta numerada e **pare até o usuário escolher**. Guarde a correspondência entre o número da linha e o `id` da vaga.
5. Para cada vaga escolhida: papel `resume-tailor` e depois `application-filler`.
6. **Nunca envie.** Espere o usuário enviar e confirmar antes de `mark_submitted(job_id)`.
7. Feche com o resumo: preparadas, preenchidas, enviadas e pendentes.
