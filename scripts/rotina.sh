#!/usr/bin/env bash
# Rotina agendável: busca nas APIs públicas, triagem e preparo dos PDFs.
# Não tem acesso a navegador, fill_application nem mark_submitted: o envio nunca é agendado.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$HOME/.local/bin:$PATH"
mkdir -p data

tools=""
for t in get_profile get_preferences search_api_sources list_jobs save_score save_tailored update_status get_stats; do
  tools+="mcp__job-agent__${t},"
done

claude -p "Rotina não interativa do job agent. 1) search_api_sources. 2) Dê nota às vagas com status found, conforme .claude/agents/job-matcher.md, e grave com save_score. 3) Para as vagas com status shortlisted, gere CV e carta conforme .claude/agents/resume-tailor.md e grave com save_tailored; não invente respostas para perguntas sem dado, deixe-as de fora. 4) Termine com um resumo curto. Não preencha nem envie nenhuma candidatura." \
  --mcp-config .mcp.json --strict-mcp-config \
  --allowedTools "${tools%,}" \
  --disallowedTools "Bash,Write,Edit,WebFetch,mcp__job-agent__fill_application,mcp__job-agent__mark_submitted" \
  2>&1 | tee -a "data/rotina.log"
