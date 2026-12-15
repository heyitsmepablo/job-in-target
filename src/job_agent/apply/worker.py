"""Processo que preenche o formulário e mantém a janela aberta para o usuário.

Uso: python -m job_agent.apply.worker <payload.json> <result.json>

Escreve o resultado assim que termina de preencher e depois fica vivo até o
usuário fechar a janela (é ele quem revisa e clica em Enviar).
"""

import json
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

from . import get_adapter_by_name
from .base import GUARD_JS


def _write(path: Path, data: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def main(payload_path: str, result_path: str) -> None:
    payload = json.loads(Path(payload_path).read_text(encoding="utf-8"))
    result = Path(result_path)
    adapter = get_adapter_by_name(payload["ats"])
    visible = bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY") or sys.platform in ("win32", "darwin"))
    if os.environ.get("JOB_AGENT_HEADLESS"):
        visible = False
    testing = bool(os.environ.get("JOB_AGENT_TEST"))
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=not visible)
            page = browser.new_page(no_viewport=visible)
            page.add_init_script(GUARD_JS)
            page.goto(payload["url"], wait_until="load", timeout=45000)
            page.wait_for_timeout(500 if testing else 3000)
            if not adapter.owns(page.url) and not (testing and page.url.startswith("file://")):
                _write(result, {"ok": False, "erro": f"a página redirecionou para fora do {adapter.name}: {page.url}"})
                return
            report = adapter.fill(page, payload)
            shot = Path(payload["pasta"]) / "screenshot.png"
            page.screenshot(path=str(shot), full_page=True)
            page.evaluate("window.__jobAgentFilling = false")
            _write(result, {
                "ok": True, "url": page.url, "screenshot": str(shot), "janela_aberta": visible,
                "preenchidos": report.preenchidos, "pendentes": report.pendentes,
            })
            if visible:
                page.wait_for_event("close", timeout=0)
            browser.close()
    except Exception as exc:
        if not result.exists():
            _write(result, {"ok": False, "erro": f"{type(exc).__name__}: {exc}"})


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
