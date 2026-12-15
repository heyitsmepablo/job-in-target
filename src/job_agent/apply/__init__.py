"""Preenchimento de candidaturas. Nenhum código aqui envia formulário."""

import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from .. import config, tracker
from ..config import UserError
from ..models import Status
from . import manual_pack
from .ashby_form import Ashby
from .base import Adapter
from .greenhouse_form import Greenhouse
from .lever_form import Lever

ADAPTERS: dict[str, Adapter] = {a.name: a for a in (Greenhouse(), Lever(), Ashby())}
FILLABLE = {Status.tailored, Status.filled, Status.needs_manual}


def get_adapter_by_name(name: str) -> Adapter:
    return ADAPTERS[name]


def payload_for(job_id: int) -> dict[str, Any]:
    job = tracker.get_job(job_id)
    if job.status not in FILLABLE:
        raise UserError(f"a vaga {job_id} está em {job.status}; só dá para preencher vagas tailored, filled ou needs_manual")
    tracker.check_daily_limit(job_id)
    app = tracker.get_application(job_id)
    profile = config.load_profile()
    folder = Path(app.pasta)
    manual_pack.write(job, app, profile)
    return {
        "job_id": job_id, "titulo": job.titulo, "empresa": job.empresa,
        "url": job.url_ats or job.url, "tipo_aplicacao": job.tipo_aplicacao, "ats": job.ats,
        "pasta": str(folder), "cv_pdf": str(folder / "cv.pdf"), "carta_pdf": str(folder / "carta.pdf"),
        "carta": app.carta, "dados": profile.dados.model_dump(),
        "respostas": json.loads(app.respostas_json), "answers_bank": config.load_answers(),
    }


def fill_application(job_id: int, timeout: float = 120) -> dict[str, Any]:
    payload = payload_for(job_id)
    adapter = ADAPTERS.get(payload["ats"] or "")
    folder = payload["pasta"]
    if not adapter:
        tracker.update_status(job_id, "needs_manual", f"sem adaptador para {payload['ats'] or 'este site'}")
        return {"ok": False, "status": "needs_manual", "pasta": folder,
                "erro": "sem adaptador Playwright para esta vaga; use o navegador do usuário ou o colar.md da pasta"}
    payload["url"] = adapter.form_url(payload["url"])
    if not adapter.owns(payload["url"]):
        raise UserError(f"URL fora do domínio do {adapter.name}: {payload['url']}")
    return run_worker(payload, timeout)


def run_worker(payload: dict[str, Any], timeout: float = 120) -> dict[str, Any]:
    work = Path(tempfile.mkdtemp(prefix="fill-", dir=config.data_dir()))
    payload_path, result_path = work / "payload.json", work / "result.json"
    payload_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, "-m", "job_agent.apply.worker", str(payload_path), str(result_path)],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True,  # a janela precisa sobreviver à chamada da tool
    )
    deadline = time.monotonic() + timeout
    while not result_path.exists() and proc.poll() is None and time.monotonic() < deadline:
        time.sleep(0.3)
    if result_path.exists():
        result = json.loads(result_path.read_text(encoding="utf-8"))
    else:
        if proc.poll() is None:
            proc.kill()
        result = {"ok": False, "erro": "o preenchimento não terminou (tempo esgotado ou o processo morreu)"}
    for f in (payload_path, result_path, result_path.with_suffix(".tmp")):
        f.unlink(missing_ok=True)
    work.rmdir()

    job_id = payload["job_id"]
    if result["ok"]:
        tracker.update_status(job_id, "filled", "preenchida via Playwright")
        where = ("A janela do navegador ficou aberta com o formulário preenchido."
                 if result["janela_aberta"] else
                 "Não há display: só o screenshot foi gerado. O usuário precisa preencher no navegador dele com o colar.md.")
        result["proximo_passo"] = f"{where} Mostre o resumo e as pendências e espere o usuário revisar e enviar."
    else:
        tracker.update_status(job_id, "needs_manual", result["erro"][:300])
        result["status"] = "needs_manual"
    result["pasta"] = payload["pasta"]
    return result
