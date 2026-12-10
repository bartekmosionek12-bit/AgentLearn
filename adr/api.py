from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from adr.catalog import ROOT, catalog
from adr.engine import AnalysisLimit, analyze, markdown
from adr.io import MAX_BYTES, dumps, load, loads
from adr import storage
from adr.lessons import lessons, evaluate

app = FastAPI(title="Agent Defense Range", version="0.1.0")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])


@app.middleware("http")
async def local_boundary(request: Request, call_next):
    origin = request.headers.get("origin")
    if origin and origin != f"{request.url.scheme}://{request.headers.get('host')}":
        return JSONResponse({"detail": "Foreign browser origin rejected"}, status_code=403)
    if request.headers.get("sec-fetch-site") == "cross-site":
        return JSONResponse({"detail": "Cross-site request rejected"}, status_code=403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


async def project_body(request):
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > MAX_BYTES:
            raise HTTPException(413, "Project exceeds 1 MiB")
    try:
        return loads(raw.decode("utf-8-sig"))
    except ValidationError as exc:
        errors = [{"path": ".".join(str(p) for p in e["loc"]), "message": e["msg"]}
                  for e in exc.errors(include_input=False, include_url=False)]
        raise HTTPException(422, errors) from exc
    except (ValueError, UnicodeError) as exc:
        # Do not reflect input/possible credentials in validation errors.
        raise HTTPException(422, "Invalid project; validate locally with CLI for details") from exc


@app.exception_handler(AnalysisLimit)
async def analysis_limit(request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=422)


@app.get("/health")
def health():
    return {"status": "ok", "mode": "deterministic-model"}


@app.get("/catalog")
def get_catalog():
    return catalog()


@app.post("/validate")
async def validate_project(request: Request):
    """Validate JSON/YAML without persistence; used for draft import and explicit validation."""
    return await project_body(request)


@app.get("/schema")
def schema():
    from adr.models import Project
    return Project.model_json_schema()


@app.get("/templates/{name}")
def template(name: Literal["customer-service", "customer-service-hardened", "blank", "live-demo"]):
    return load(ROOT / "templates" / f"{name}.yaml")


@app.get("/projects")
def projects():
    return storage.list_projects()


@app.put("/projects/{project_id}")
async def save_project(project_id: str, request: Request):
    project = await project_body(request)
    if project.id != project_id:
        raise HTTPException(422, "Path ID and project ID differ")
    storage.save(project)
    return {"id": project.id, "saved": True}


@app.get("/projects/{project_id}")
def read_project(project_id: str, format: Literal["json", "yaml"] = "json"):
    project = storage.read(project_id)
    if project is None:
        raise HTTPException(404, "Project not found")
    return Response(dumps(project, format), media_type="application/json" if format == "json"
                    else "application/yaml")


@app.post("/analyze")
async def analyze_project(request: Request, format: Literal["json", "markdown"] = "json"):
    project = await project_body(request)
    # Bounded CPU work in worker thread, keeping the event loop responsive.
    from starlette.concurrency import run_in_threadpool
    result = await run_in_threadpool(analyze, project)
    return PlainTextResponse(markdown(result), media_type="text/markdown") if format == "markdown" else result


def get_lesson(lesson_id):
    lesson = lessons().get(lesson_id)
    if lesson is None:
        raise HTTPException(404, "Lesson not found")
    return lesson


@app.get("/lessons")
def lesson_list():
    progress = {p["id"]: p for p in storage.lesson_progress()}
    return [{**{k: v for k, v in lesson.items() if k != "project"},
             "progress": {k: v for k, v in progress.get(lesson["id"], {}).items()
                          if k not in {"project", "result"}}
             if progress.get(lesson["id"], {}).get("version") == lesson["version"] else None}
            for lesson in lessons().values()]


@app.get("/lessons/{lesson_id}")
def lesson_detail(lesson_id: str):
    lesson = get_lesson(lesson_id)
    progress = storage.lesson_progress(lesson_id)
    return {"lesson": lesson, "progress": progress[0] if progress and progress[0]["version"] == lesson["version"] else None}


@app.post("/lessons/{lesson_id}/evaluate")
async def lesson_evaluate(lesson_id: str, request: Request):
    get_lesson(lesson_id)
    project = await project_body(request)
    from starlette.concurrency import run_in_threadpool

    def grade_and_save():
        result = evaluate(lesson_id, project)
        storage.save_attempt(lesson_id, project, result)
        return result

    return await run_in_threadpool(grade_and_save)


@app.post("/live/plan")
async def live_plan(request: Request):
    from adr.live import plan
    project = await project_body(request)
    try:
        return plan(project)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/live/export")
async def live_export(request: Request):
    from adr.live import bundle
    project = await project_body(request)
    try:
        data = bundle(project)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return Response(data, media_type="application/zip", headers={
        "Content-Disposition": f'attachment; filename="{project.id}-live.zip"'})


@app.get("/pipeline")
def pipeline_status():
    import yaml
    from adr.pipeline import latest
    education = yaml.safe_load((ROOT / "content/pipeline.yaml").read_text(encoding="utf-8"))
    return JSONResponse({**latest(), "education": education},
                        headers={"Cache-Control": "no-store"})


@app.post("/terraform/import")
async def terraform_import(request: Request):
    from adr.terraform import import_terraform, parse
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > 9 * 1024 * 1024:
            raise HTTPException(413, "Import request exceeds 9 MiB")
    try:
        envelope = parse(raw.decode("utf-8-sig"), 9 * 1024 * 1024)
        if set(envelope) - {"terraform", "annotations"} or not isinstance(envelope.get("terraform"), str):
            raise ValueError("Invalid import request")
        from starlette.concurrency import run_in_threadpool
        return await run_in_threadpool(import_terraform, envelope["terraform"], envelope.get("annotations", ""))
    except (ValueError, TypeError, AttributeError, KeyError, IndexError, RecursionError):
        # Terraform may contain credentials even when marked sensitive. Never reflect input.
        raise HTTPException(422, "Nieprawidłowy import. Wymagany terraform show -json 1.x, "
                            "poprawne adnotacje i graf do 100 węzłów / 300 krawędzi.") from None


@app.post("/terraform/fixes")
async def terraform_fixes(request: Request):
    from adr.terraform_fixes import generate
    from starlette.concurrency import run_in_threadpool
    project = await project_body(request)
    return await run_in_threadpool(generate, project)


@app.post("/terraform/compare")
async def terraform_compare(request: Request):
    from adr.models import Project
    from adr.terraform import parse
    from adr.terraform_fixes import compare
    from starlette.concurrency import run_in_threadpool
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > MAX_BYTES:
            raise HTTPException(413, "Comparison exceeds 1 MiB; use smaller projects")
    try:
        body = parse(raw.decode("utf-8-sig"), MAX_BYTES)
        if set(body) != {"before", "after"}:
            raise ValueError("Expected two projects")
        before, after = Project.model_validate(body["before"]), Project.model_validate(body["after"])
    except (ValueError, TypeError, RecursionError):
        raise HTTPException(422, "Invalid before/after projects") from None
    return await run_in_threadpool(compare, before, after)


@app.get("/packs")
def pack_catalog():
    from adr.packs import packs, NOTICE
    return {"packs": list(packs().values()), "notice": NOTICE}


@app.post("/packs/evaluate")
async def pack_evaluate(request: Request):
    from adr.models import Project
    from adr.terraform import parse
    from adr.checkov import CheckovReport
    from adr.packs import evaluate
    from starlette.concurrency import run_in_threadpool
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > MAX_BYTES:
            raise HTTPException(413, "Pack request exceeds 1 MiB; use a smaller graph/report")
    try:
        body = parse(raw.decode("utf-8-sig"), MAX_BYTES)
        if set(body) - {"project", "packs", "checkov"} or not isinstance(body.get("packs"), list) or not all(isinstance(x, str) for x in body["packs"]):
            raise ValueError("Invalid pack request")
        project = Project.model_validate(body["project"])
        report = CheckovReport.model_validate(body["checkov"]) if body.get("checkov") is not None else None
        return await run_in_threadpool(evaluate, project, body["packs"], report)
    except (ValueError, KeyError, TypeError, RecursionError):
        raise HTTPException(422, "Nieprawidłowy projekt, pack lub znormalizowany raport Checkov.") from None


@app.post("/otel/import")
async def otel_import(request: Request):
    from adr.otel import import_otel
    from adr.models import Project
    from adr.terraform import parse
    from starlette.concurrency import run_in_threadpool
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > MAX_BYTES:
            raise HTTPException(413, "Import OTel przekracza 1 MiB; podziel plik.")
    try:
        body = parse(raw.decode("utf-8-sig"), MAX_BYTES)
        if set(body) - {"project", "trace", "content_mode"} or not isinstance(body.get("trace"), str):
            raise ValueError("Invalid envelope")
        return await run_in_threadpool(import_otel, body["trace"], Project.model_validate(body["project"]), body.get("content_mode", "redacted"))
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError, OverflowError):
        raise HTTPException(422, "Nieprawidłowy OTLP JSON lub graf. Limit 500 spanów, 128 atrybutów/zdarzeń i 12 poziomów zagnieżdżenia; bez duplikatów i cykli.") from None


@app.post("/cai/compare")
async def cai_compare(request: Request):
    from adr.cai import compare
    from adr.models import Project
    from adr.terraform import parse
    from starlette.concurrency import run_in_threadpool
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > MAX_BYTES:
            raise HTTPException(413, "Import CAI przekracza 1 MiB; podziel pliki.")
    try:
        body = parse(raw.decode("utf-8-sig"), MAX_BYTES)
        if set(body) - {"project", "cai", "bindings", "trace"} or not isinstance(body.get("cai"), str):
            raise ValueError("Invalid envelope")
        return await run_in_threadpool(compare, Project.model_validate(body["project"]), body["cai"], body.get("bindings"), body.get("trace"))
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError, OverflowError):
        raise HTTPException(422, "Nieprawidłowy CAI Asset, mapowanie, OTLP lub graf. Limit 200 zasobów, 100 węzłów i 300 krawędzi łącznie; bez niepełnych stron i sprzecznych duplikatów.") from None


async def bounded_json(request):
    from adr.terraform import parse
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > MAX_BYTES:
            raise HTTPException(413, "Request exceeds 1 MiB")
    try:
        return parse(raw.decode("utf-8-sig"), MAX_BYTES)
    except (ValueError, RecursionError):
        raise HTTPException(422, "Invalid JSON") from None


@app.post("/terraform/network-fixes")
async def network_fixes(request: Request):
    from adr.models import Project
    from adr.network_fixes import NetworkOptions, generate_network
    body = await bounded_json(request)
    try:
        if set(body) != {"project", "options"}:
            raise ValueError("Invalid envelope")
        return generate_network(Project.model_validate(body["project"]), NetworkOptions.model_validate(body["options"]))
    except (ValueError, KeyError, TypeError):
        raise HTTPException(422, "Invalid Cloud Run target or network options") from None


@app.post("/otel/live/start")
async def live_start(request: Request):
    from adr.otel_live import receiver
    return receiver.start(await project_body(request))


@app.post("/terraform/security-fixes")
async def security_fixes(request: Request):
    from adr.models import Project
    from adr.security_fixes import SecurityOptions, generate_security
    body = await bounded_json(request)
    try:
        if set(body) != {"project", "options"}:
            raise ValueError("Invalid envelope")
        return generate_security(Project.model_validate(body["project"]), SecurityOptions.model_validate(body["options"]))
    except (ValueError, KeyError, TypeError):
        raise HTTPException(422, "Invalid security export target or options") from None


@app.post("/otel/live/stop")
def live_stop(request: Request):
    from adr.otel_live import receiver
    try:
        receiver.stop_session(request.headers.get("x-agentlearn-token", ""))
    except PermissionError:
        raise HTTPException(403, "Receiver disabled or invalid token") from None
    return {"active": False}


@app.get("/otel/live")
def live_snapshot(request: Request):
    from adr.otel_live import receiver
    try:
        return receiver.session_snapshot(request.headers.get("x-agentlearn-token", ""))
    except PermissionError:
        raise HTTPException(403, "Receiver disabled or invalid token") from None


@app.post("/v1/traces")
async def live_ingest(request: Request):
    import json
    from adr.otel_live import receiver
    from starlette.concurrency import run_in_threadpool
    if request.headers.get("content-type", "").split(";")[0] != "application/json" or request.headers.get("content-encoding", "identity") != "identity":
        raise HTTPException(415, "Only uncompressed OTLP JSON supported")
    body = await bounded_json(request)
    try:
        await run_in_threadpool(receiver.ingest, request.headers.get("x-agentlearn-token", ""), json.dumps(body))
    except PermissionError:
        raise HTTPException(403, "Receiver disabled or invalid token") from None
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError, OverflowError):
        raise HTTPException(422, "Invalid OTLP batch") from None
    return {}


FRONTEND = ROOT / "frontend" / "dist"
app.mount("/assets", StaticFiles(directory=FRONTEND / "assets", check_dir=False), name="assets")


@app.get("/", include_in_schema=False)
def editor():
    if not (FRONTEND / "index.html").exists():
        raise HTTPException(503, "Build the editor first: cd frontend && npm ci && npm run build")
    return FileResponse(FRONTEND / "index.html", headers={"Cache-Control": "no-cache"})
