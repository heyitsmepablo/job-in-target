"""Preenchimento genérico de formulários de ATS com Playwright.

Invariantes:
  - nunca clica em botão de envio e nunca pressiona Enter;
  - enquanto preenche, eventos `submit` são bloqueados na página;
  - nunca marca checkbox (consentimentos e termos ficam para o usuário);
  - só responde pergunta cujo rótulo bate exatamente com uma resposta conhecida.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from ..text import normalize

GUARD_JS = """
window.__jobAgentFilling = true;
document.addEventListener('submit', e => {
  if (window.__jobAgentFilling) { e.preventDefault(); e.stopImmediatePropagation(); }
}, true);
"""

SCAN_JS = r"""
() => {
  const clean = s => (s || '').replace(/[*✱]/g, ' ').replace(/\s+/g, ' ').trim();
  const textOf = node => {
    if (!node) return '';
    const c = node.cloneNode(true);
    c.querySelectorAll('input,select,textarea,button').forEach(x => x.remove());
    return clean(c.textContent);
  };
  const out = [];
  let n = 0;
  for (const e of document.querySelectorAll('input,textarea,select')) {
    const type = e.tagName === 'SELECT' ? 'select' : (e.type || 'text');
    if (['hidden','submit','button','image','reset','search'].includes(type)) continue;
    if (e.name === 'g-recaptcha-response' || e.name === 'h-captcha-response') continue;
    if (e.disabled || e.getAttribute('aria-hidden') === 'true') continue;
    if (type !== 'file' && type !== 'radio' && type !== 'checkbox' && e.getClientRects().length === 0) continue;
    const forLabel = e.id ? document.querySelector(`label[for="${CSS.escape(e.id)}"]`) : null;
    let own = textOf(forLabel) || textOf(e.closest('label')) || clean(e.getAttribute('aria-label'));
    let group = '';
    if (type === 'radio' || type === 'checkbox') {
      const fs = e.closest('fieldset, [role=radiogroup], [role=group], .application-question');
      if (fs) group = textOf(fs.querySelector('legend, .application-label')) || clean(fs.getAttribute('aria-label'))
                      || textOf(fs.querySelector('label:not(:has(input))'));
    }
    e.setAttribute('data-jobagent', String(n));
    out.push({
      idx: n++, type, id: e.id || '', name: e.name || '', label: own, group,
      role: e.getAttribute('role') || '',
      options: type === 'select' ? [...e.options].map(o => clean(o.textContent)) : [],
    });
  }
  return out;
}
"""


@dataclass
class FillReport:
    preenchidos: list[dict[str, str]] = field(default_factory=list)
    pendentes: list[dict[str, Any]] = field(default_factory=list)

    def done(self, label: str, value: str) -> None:
        self.preenchidos.append({"campo": label, "valor": value})

    def todo(self, label: str, reason: str, options: list[str] | None = None) -> None:
        item: dict[str, Any] = {"campo": label, "motivo": reason}
        if options:
            item["opcoes"] = options[:40]
        self.pendentes.append(item)


class Adapter:
    name = "generic"
    domains: tuple[str, ...] = ()
    resume_selectors: tuple[str, ...] = ()
    cover_selectors: tuple[str, ...] = ()

    def form_url(self, url: str) -> str:
        return url

    def owns(self, url: str) -> bool:
        parts = urlsplit(url)
        host = (parts.hostname or "").casefold()
        return parts.scheme == "https" and any(host == d or host.endswith("." + d) for d in self.domains)

    # -- valores conhecidos -------------------------------------------------

    def standard_values(self, dados: dict[str, Any]) -> dict[str, str]:
        name = dados.get("nome", "").strip()
        first, _, rest = name.partition(" ")
        links = dados.get("links") or {}
        values: dict[str, str] = {}

        def add(value: str | None, *labels: str) -> None:
            if value:
                values.update({normalize(label): value for label in labels})

        add(name, "name", "full name", "nome", "nome completo")
        add(first, "first name", "primeiro nome")
        add(rest, "last name", "sobrenome")
        add(dados.get("email"), "email", "e-mail")
        add(dados.get("telefone"), "phone", "telefone", "celular", "phone number")
        add(dados.get("cidade"), "current location", "location", "cidade", "localização")
        add(links.get("linkedin"), "linkedin", "linkedin url", "linkedin profile")
        add(links.get("github"), "github", "github url", "github profile")
        add(links.get("portfolio"), "portfolio", "portfolio url", "website", "portfólio")
        return values

    def known_values(self, payload: dict[str, Any]) -> dict[str, str]:
        values = self.standard_values(payload["dados"])
        for item in payload.get("answers_bank") or []:
            answer = str(item.get("resposta") or "")
            if not answer or answer.startswith("PREENCHA"):
                continue
            for q in [item.get("pergunta", ""), *(item.get("sinonimos") or [])]:
                if normalize(q):
                    values[normalize(q)] = answer
        # As respostas escritas para esta vaga têm prioridade sobre o banco.
        for q, answer in (payload.get("respostas") or {}).items():
            if normalize(q) and answer:
                values[normalize(q)] = str(answer)
        return values

    # -- preenchimento ------------------------------------------------------

    def fill(self, page, payload: dict[str, Any]) -> FillReport:
        report = FillReport()
        values = self.known_values(payload)
        files_done = self._attach(page, payload, report)
        fields = page.evaluate(SCAN_JS)
        radios: dict[str, list[dict[str, Any]]] = {}
        checkboxes: set[str] = set()

        for f in fields:
            kind, label = f["type"], f["label"] or f["name"] or f["id"]
            if kind == "file":
                if not files_done:
                    report.todo(label or "arquivo", "campo de arquivo não reconhecido")
                continue
            if kind == "checkbox":
                title = f["group"] or label
                if title not in checkboxes:
                    checkboxes.add(title)
                    report.todo(title, "checkbox: marque você mesmo, se for o caso")
                continue
            if kind == "radio":
                radios.setdefault(f["name"] or f["group"], []).append(f)
                continue
            if not label:
                continue
            value = values.get(normalize(label))
            if value is None:
                report.todo(label, "sem resposta conhecida", f["options"])
                continue
            loc = page.locator(f'[data-jobagent="{f["idx"]}"]')
            try:
                if kind == "select":
                    match = [o for o in f["options"] if normalize(o) == normalize(value)]
                    if len(match) != 1:
                        report.todo(label, f"a resposta {value!r} não é uma das opções", f["options"])
                        continue
                    loc.select_option(label=match[0])
                elif f["role"] == "combobox":
                    if not self._pick(page, loc, value):
                        report.todo(label, f"a resposta {value!r} não é uma das opções da lista")
                        continue
                else:
                    loc.fill(value, timeout=5000)
            except Exception as exc:  # o campo falha sozinho; o resto continua
                report.todo(label, f"falha ao preencher: {type(exc).__name__}")
                continue
            report.done(label, value)

        for options in radios.values():
            question = options[0]["group"]
            choices = [o["label"] for o in options]
            value = values.get(normalize(question)) if question else None
            match = [o for o in options if value is not None and normalize(o["label"]) == normalize(value)]
            if len(match) != 1:
                report.todo(question or " / ".join(choices), "escolha sem resposta conhecida", choices)
                continue
            try:
                page.locator(f'[data-jobagent="{match[0]["idx"]}"]').check(timeout=5000)
                report.done(question, match[0]["label"])
            except Exception as exc:
                report.todo(question, f"falha ao selecionar: {type(exc).__name__}", choices)
        return report

    def _pick(self, page, loc, value: str) -> bool:
        loc.click(timeout=5000)
        loc.press_sequentially(value, delay=20)
        options = page.get_by_role("option")
        try:
            options.first.wait_for(timeout=3000)
        except Exception:
            pass
        for i in range(min(options.count(), 100)):
            option = options.nth(i)
            if normalize(option.inner_text()) == normalize(value):
                option.click(timeout=3000)
                return True
        loc.fill("")
        loc.press("Escape")
        return False

    def _attach(self, page, payload: dict[str, Any], report: FillReport) -> bool:
        ok = False
        for selectors, key, label in (
            (self.resume_selectors, "cv_pdf", "Currículo"),
            (self.cover_selectors, "carta_pdf", "Carta"),
        ):
            path = payload.get(key)
            for selector in selectors:
                loc = page.locator(selector)
                if path and Path(path).is_file() and loc.count() == 1:
                    loc.set_input_files(path)
                    report.done(label, Path(path).name)
                    ok = ok or key == "cv_pdf"
                    break
            else:
                if key == "cv_pdf":
                    report.todo(label, "não encontrei onde anexar o CV; anexe manualmente")
        return ok
