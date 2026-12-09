from threading import RLock
from app.schemas import InsightEdit
import hashlib
import json
from app.services.application_pitch import fingerprint as pitch_fingerprint
from app.services.llm import write_application_insights
from app.services.job_links import fetch_job_link, validate_job_url, JobLinkError
import re
import base64
import secrets
import unicodedata
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

from app import __version__
from app.admin_routes import register_admin_routes
from app.auth import (
    check_password,
    csrf_token,
    current_user,
    hash_password,
    impersonating_payload,
    label_from_filename,
    normalize_email,
    require_csrf,
    require_user,
    sync_admin_flag,
    user_by_email,
    user_payload,
    verify_password,
)
from app.config import MAX_JOB_CHARS, Settings, ensure_sqlite_parent, load_settings
from app.cv_chat_routes import register_cv_chat
from app.cv_editor_routes import register_cv_editor
from app.database import Base, ensure_schema, make_engine, make_session_factory
from app.models import Application, CV, CvPhoto, CvShare, ProfileShare, User, utcnow
from app.schemas import CvDocument, GapReport, Profile, ResumeDesign
from app.services.design import designed_html
from app.services.llm import ModelError, OllamaCloudClient, write_gap
from app.services.logos import CompanyLogos
from app.services.parser import UploadError, extract_text
from app.services.pdf import render_pdf
from app.services.photos import MAX_PHOTO_BYTES, PhotoError, github_avatar, github_handle, square_jpeg
from app.services.pipeline import analyze_role, build_profile

DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
PRESENTATION = Path(__file__).resolve().parent.parent / "presentation"


class Credentials(BaseModel):
    email: str
    password: str


class ApplyBody(BaseModel):
    cv_id: int
    role_title: str = Field(min_length=1, max_length=200)
    job_description: str = Field(min_length=1)
    job_url: str = Field(default="", max_length=2048)


class JobLinkBody(BaseModel):
    url: str = Field(min_length=1, max_length=2048)


def create_app(settings: Settings | None = None, model=None) -> FastAPI:
    settings = settings or load_settings()
    ensure_sqlite_parent(settings.database_url)
    engine = make_engine(settings.database_url)
    Base.metadata.create_all(engine)
    ensure_schema(engine)
    session_factory = make_session_factory(engine)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        Base.metadata.create_all(engine)
        ensure_schema(engine)
        yield

    app = FastAPI(title="Job Ready", lifespan=lifespan)
    app.state.settings = settings
    app.state.engine = engine
    app.state.Session = session_factory
    app.state.model = model
    app.state.logos = CompanyLogos()

    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.session_secret,
        session_cookie="gg_session",
        max_age=60 * 60 * 24 * 14,
        same_site="lax",
        https_only=settings.cookie_secure,
    )

    def get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    def model_client():
        if app.state.model is not None:
            return app.state.model
        if not settings.ollama_api_key:
            raise HTTPException(
                status_code=503,
                detail="Add OLLAMA_API_KEY before checking a role.",
            )
        return OllamaCloudClient(
            api_key=settings.ollama_api_key,
            model=settings.ollama_model,
            host=settings.ollama_host,
        )

    def owned_cv(db: Session, user: User, cv_id: int) -> CV:
        cv = db.get(CV, cv_id)
        if cv is None or cv.user_id != user.id:
            raise HTTPException(status_code=404, detail="That CV was not found.")
        return cv

    def owned_application(db: Session, user: User, application_id: int) -> Application:
        row = db.get(Application, application_id)
        if row is None or row.user_id != user.id:
            raise HTTPException(status_code=404, detail="That check was not found.")
        return row

    register_cv_chat(app, get_db, owned_application, model_client, _application_detail)
    register_cv_editor(app, get_db, owned_application, model_client, _application_detail, lambda cv, **kw: _design_photo(cv, **kw))
    register_admin_routes(app, get_db)

    @app.get("/health")
    def health():
        return {"ok": True, "version": __version__}

    @app.get("/api/session")
    def session(request: Request, db: Session = Depends(get_db)):
        user = current_user(request, db)
        return {
            "csrf": csrf_token(request),
            "user": None if user is None else user_payload(user),
            "impersonating": impersonating_payload(request, db),
        }

    @app.post("/api/register", status_code=201)
    def register(body: Credentials, request: Request, db: Session = Depends(get_db)):
        require_csrf(request)
        email = normalize_email(body.email)
        password = check_password(body.password)
        if user_by_email(db, email) is not None:
            raise HTTPException(status_code=409, detail="That email is already registered.")
        user = User(email=email, password_hash=hash_password(password))
        sync_admin_flag(user, settings.admin_emails)
        db.add(user)
        db.commit()
        db.refresh(user)
        request.session.pop("impersonator_id", None)
        request.session["user_id"] = user.id
        return user_payload(user)

    @app.post("/api/login")
    def login(body: Credentials, request: Request, db: Session = Depends(get_db)):
        require_csrf(request)
        email = normalize_email(body.email)
        user = user_by_email(db, email)
        if user is None or not verify_password(body.password, user.password_hash):
            raise HTTPException(status_code=400, detail="Email or password does not match.")
        sync_admin_flag(user, settings.admin_emails)
        db.commit()
        db.refresh(user)
        request.session.pop("impersonator_id", None)
        request.session["user_id"] = user.id
        return user_payload(user)

    @app.post("/api/logout")
    def logout(request: Request):
        require_csrf(request)
        request.session.clear()
        csrf_token(request)
        return {"ok": True}

    @app.get("/api/cvs")
    def list_cvs(request: Request, db: Session = Depends(get_db)):
        user = require_user(request, db)
        rows = (
            db.query(CV)
            .filter(CV.user_id == user.id)
            .order_by(CV.created_at.desc())
            .all()
        )
        return [_cv_summary(row) for row in rows]

    @app.post("/api/cvs", status_code=201)
    async def upload_cv(
        request: Request,
        file: UploadFile = File(...),
        db: Session = Depends(get_db),
    ):
        require_csrf(request)
        user = require_user(request, db)
        data = await _read_upload(file, settings.max_upload_bytes, "This file is larger than 5 MB.")
        try:
            text = extract_text(file.filename or "", data, settings.max_upload_bytes)
            profile = build_profile(model_client(), text)
        except UploadError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except ModelError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        if not profile.contact.name:
            profile.contact.name = label_from_filename(file.filename or "CV")
        row = CV(
            user_id=user.id,
            label=label_from_filename(file.filename or "CV"),
            source_filename=(file.filename or "cv")[:255],
            extracted_text=text,
            profile_json=profile.model_dump(),
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        _ensure_cv_share(db, row)
        return _cv_detail(row)

    @app.get("/api/cvs/{cv_id}")
    def get_cv(cv_id: int, request: Request, db: Session = Depends(get_db)):
        user = require_user(request, db)
        cv = owned_cv(db, user, cv_id)
        _ensure_cv_share(db, cv)
        return _cv_detail(cv)

    @app.delete("/api/cvs/{cv_id}", status_code=204)
    def delete_cv(cv_id: int, request: Request, db: Session = Depends(get_db)):
        require_csrf(request)
        user = require_user(request, db)
        cv = owned_cv(db, user, cv_id)
        for row in list(cv.applications):
            db.delete(row)
        db.delete(cv)
        db.commit()
        return Response(status_code=204)

    def set_photo(db: Session, cv: CV, source: str, data: bytes | None = None) -> None:
        if cv.photo is None:
            cv.photo = CvPhoto(source=source, data=data)
        else:
            cv.photo.source = source
            cv.photo.data = data
            cv.photo.updated_at = utcnow()
        db.commit()
        db.refresh(cv)

    @app.post("/api/cvs/{cv_id}/photo")
    async def upload_photo(
        cv_id: int,
        request: Request,
        file: UploadFile = File(...),
        db: Session = Depends(get_db),
    ):
        require_csrf(request)
        user = require_user(request, db)
        cv = owned_cv(db, user, cv_id)
        data = await _read_upload(file, MAX_PHOTO_BYTES, "This photo is larger than 3 MB.")
        try:
            jpeg = square_jpeg(data)
        except PhotoError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        set_photo(db, cv, "upload", jpeg)
        return {"photo": _photo(cv, cv.profile_json, f"/api/cvs/{cv.id}/photo")}

    @app.post("/api/cvs/{cv_id}/photo/github")
    def use_github_photo(cv_id: int, request: Request, db: Session = Depends(get_db)):
        require_csrf(request)
        user = require_user(request, db)
        cv = owned_cv(db, user, cv_id)
        if not _github_for(cv.profile_json):
            raise HTTPException(status_code=400, detail="This CV has no GitHub link to take a photo from.")
        set_photo(db, cv, "github")
        return {"photo": _photo(cv, cv.profile_json, f"/api/cvs/{cv.id}/photo")}

    @app.delete("/api/cvs/{cv_id}/photo", status_code=204)
    def remove_photo(cv_id: int, request: Request, db: Session = Depends(get_db)):
        require_csrf(request)
        user = require_user(request, db)
        set_photo(db, owned_cv(db, user, cv_id), "none")
        return Response(status_code=204)

    @app.get("/api/cvs/{cv_id}/photo")
    def cv_photo(cv_id: int, request: Request, db: Session = Depends(get_db)):
        user = require_user(request, db)
        return _photo_bytes(owned_cv(db, user, cv_id))

    @app.get("/api/applications")
    def list_applications(request: Request, db: Session = Depends(get_db)):
        user = require_user(request, db)
        rows = (
            db.query(Application)
            .filter(Application.user_id == user.id)
            .order_by(Application.created_at.desc())
            .all()
        )
        return [_application_summary(row) for row in rows]

    @app.post("/api/job-description")
    def import_job_description(body: JobLinkBody, request: Request, db: Session = Depends(get_db)):
        require_csrf(request)
        require_user(request, db)
        try:
            return fetch_job_link(body.url)
        except JobLinkError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/applications", status_code=201)
    def create_application(body: ApplyBody, request: Request, db: Session = Depends(get_db)):
        require_csrf(request)
        user = require_user(request, db)
        try:
            job_url = validate_job_url(body.job_url) if body.job_url.strip() else None
        except JobLinkError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        role = body.role_title.strip()
        description = body.job_description.strip()
        if not role:
            raise HTTPException(status_code=400, detail="Enter the role title.")
        if not description:
            raise HTTPException(status_code=400, detail="Paste the job description.")
        if len(description) > MAX_JOB_CHARS:
            raise HTTPException(status_code=400, detail="That job description is too long. Shorten it and try again.")
        cv = owned_cv(db, user, body.cv_id)
        profile = Profile.model_validate(cv.profile_json)
        try:
            fit, result = analyze_role(model_client(), profile, role, description)
        except ModelError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if isinstance(result, CvDocument):
            payload = {"kind": "cv", "document": result.model_dump()}
        elif isinstance(result, GapReport):
            payload = {"kind": "gap", "report": result.model_dump()}
        else:
            raise HTTPException(status_code=500, detail="The check did not finish.")
        row = Application(
            user_id=user.id,
            cv_id=cv.id,
            role_title=role,
            job_description=description,
            job_url=job_url,
            fit_score=fit.score,
            suitable=fit.suitable,
            skill_board_json=fit.model_dump(),
            result_json=payload,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return _application_detail(row)

    @app.get("/api/applications/{application_id}")
    def get_application(application_id: int, request: Request, db: Session = Depends(get_db)):
        user = require_user(request, db)
        return _application_detail(owned_application(db, user, application_id))

    @app.post("/api/applications/{application_id}/insights")
    def application_insights(application_id: int, request: Request, db: Session = Depends(get_db)):
        require_csrf(request)
        row = owned_application(db, require_user(request, db), application_id)
        document = _employer_document(row)
        board = {**row.skill_board_json, "suitable": row.suitable}
        version = pitch_fingerprint(row.role_title, board, document, row.job_description)
        existing = row.result_json.get("application_insights") or {}
        if existing.get("fingerprint") == version:
            return _application_detail(row)
        try:
            insights = write_application_insights(model_client(), row.role_title, row.job_description, board, document)
        except ModelError as exc:
            raise HTTPException(422, detail=str(exc)) from exc
        db.refresh(row)
        db.refresh(row.cv)
        if version != pitch_fingerprint(row.role_title, {**row.skill_board_json, "suitable": row.suitable}, _employer_document(row), row.job_description):
            raise HTTPException(409, "The CV or role changed while drafting. Refresh and try again.")
        row.result_json = {**row.result_json, "application_insights": insights}
        db.commit()
        db.refresh(row)
        return _application_detail(row)

    insight_lock = RLock()

    def insight_version(row):
        return pitch_fingerprint(row.role_title, {**row.skill_board_json, "suitable": row.suitable}, _employer_document(row), row.job_description)

    def generate_section(application_id, section, request, db):
        require_csrf(request)
        row = owned_application(db, require_user(request, db), application_id)
        version = insight_version(row)
        before = (row.result_json.get("application_insights") or {}).get(section)
        try:
            generated = write_application_insights(model_client(), row.role_title, row.job_description,
                {**row.skill_board_json, "suitable": row.suitable}, _employer_document(row), section=section)
        except ModelError as exc:
            raise HTTPException(422, detail=str(exc)) from exc
        with insight_lock:
            db.refresh(row)
            db.refresh(row.cv)
            current = row.result_json.get("application_insights") or {}
            if version != insight_version(row) or current.get(section) != before:
                raise HTTPException(409, "This draft or its source changed while generating. Refresh before trying again.")
            if current.get("fingerprint") != version:
                current = {}
            updated = {**current, "fingerprint": version, "version": generated['version'], section: generated[section]}
            row.result_json = {**row.result_json, "application_insights": updated}
            db.commit()
            db.refresh(row)
            return _application_detail(row)

    @app.post("/api/applications/{application_id}/honest-review")
    def generate_review(application_id: int, request: Request, db: Session = Depends(get_db)):
        return generate_section(application_id, "honest_review", request, db)

    @app.post("/api/applications/{application_id}/cover-letter")
    def generate_letter(application_id: int, request: Request, db: Session = Depends(get_db)):
        return generate_section(application_id, "cover_letter", request, db)

    def edit_section(application_id, section, body, request, db):
        require_csrf(request)
        row = owned_application(db, require_user(request, db), application_id)
        with insight_lock:
            db.refresh(row)
            db.refresh(row.cv)
            current = _application_detail(row).get(section)
            if not current or current['revision'] != body.expected_revision:
                raise HTTPException(409, "This draft or its source changed. Refresh before saving your edits.")
            if not body.text.strip():
                raise HTTPException(422, "Enter some text before saving.")
            payload = row.result_json['application_insights']
            updated = {**payload[section], "text": body.text.strip(), "edited_by_user": True}
            row.result_json = {**row.result_json, "application_insights": {**payload, section: updated}}
            db.commit()
            db.refresh(row)
            return _application_detail(row)

    @app.patch("/api/applications/{application_id}/honest-review")
    def edit_review(application_id: int, body: InsightEdit, request: Request, db: Session = Depends(get_db)):
        return edit_section(application_id, "honest_review", body, request, db)

    @app.patch("/api/applications/{application_id}/cover-letter")
    def edit_letter(application_id: int, body: InsightEdit, request: Request, db: Session = Depends(get_db)):
        return edit_section(application_id, "cover_letter", body, request, db)

    @app.post("/api/applications/{application_id}/design")
    def save_design(application_id: int, body: ResumeDesign, request: Request, db: Session = Depends(get_db)):
        require_csrf(request)
        row = owned_application(db, require_user(request, db), application_id)
        row.result_json = {**row.result_json, "design": body.model_dump()}
        _sync_cv_design(db, row.cv_id, body)
        db.commit()
        db.refresh(row)
        return _application_detail(row)

    @app.post("/api/applications/{application_id}/design-preview")
    def preview_design(application_id: int, body: ResumeDesign, request: Request, db: Session = Depends(get_db)):
        require_csrf(request)
        row = owned_application(db, require_user(request, db), application_id)
        html = designed_html(CvDocument.model_validate(_employer_document(row)), body, _design_photo(row.cv, web=True))
        return Response(html, media_type="text/html")

    @app.post("/api/applications/{application_id}/learning-plan")
    def application_learning_plan(application_id: int, request: Request, db: Session = Depends(get_db)):
        require_csrf(request)
        user = require_user(request, db)
        row = owned_application(db, user, application_id)
        cached = row.result_json.get("learning_plan") or {}
        if cached.get("gaps") and all(
            gap.get("learn") and gap.get("verify", "").strip() and gap.get("resources")
            for gap in cached["gaps"]
        ):
            return _application_detail(row)
        board = row.skill_board_json or {}
        source_profile = row.cv.profile_json
        required = board.get("required") or []
        major = [mark["name"] for mark in required if not mark["present"]]
        minor = [mark["name"] for mark in board.get("preferred", []) if not mark["present"]]
        # The fixed no-requirements and years-only outcomes remain the server's decision.
        if not required or (not row.suitable and not major) or not (major or minor):
            return _application_detail(row)
        try:
            report = write_gap(
                model_client(), row.role_title, major, minor,
                Profile.model_validate(row.cv.profile_json), row.job_description,
            )
        except ModelError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        # A design or CV update may have finished while the model was running.
        db.refresh(row)
        db.refresh(row.cv)
        if row.skill_board_json != board or row.cv.profile_json != source_profile:
            raise HTTPException(409, "The CV changed while preparing this plan. Refresh and try again.")
        row.result_json = {**row.result_json, "learning_plan": report.model_dump()}
        db.commit()
        db.refresh(row)
        return _application_detail(row)

    @app.delete("/api/applications/{application_id}", status_code=204)
    def delete_application(application_id: int, request: Request, db: Session = Depends(get_db)):
        require_csrf(request)
        user = require_user(request, db)
        row = owned_application(db, user, application_id)
        db.delete(row)
        db.commit()
        return Response(status_code=204)

    @app.get("/api/applications/{application_id}/pdf")
    def application_pdf(application_id: int, request: Request, db: Session = Depends(get_db)):
        user = require_user(request, db)
        row = owned_application(db, user, application_id)
        if not row.suitable or row.result_json.get("kind") != "cv":
            raise HTTPException(status_code=404, detail="A PDF is available when the CV is ready to send.")
        document = CvDocument.model_validate(row.result_json["document"])
        try:
            if row.result_json.get("design"):
                pdf = render_pdf(document, ResumeDesign.model_validate(row.result_json["design"]), _design_photo(row.cv))
            else:
                pdf = render_pdf(document)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        filename = _pdf_filename(row.role_title)
        return Response(
            content=pdf,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.post("/api/applications/{application_id}/profile")
    def publish_profile(application_id: int, request: Request, db: Session = Depends(get_db)):
        require_csrf(request)
        user = require_user(request, db)
        row = owned_application(db, user, application_id)
        share = _publish_profile(db, row)
        return {"share_path": f"/profiles/{share.token}"}

    @app.delete("/api/applications/{application_id}/profile", status_code=204)
    def unpublish_profile(application_id: int, request: Request, db: Session = Depends(get_db)):
        require_csrf(request)
        user = require_user(request, db)
        row = owned_application(db, user, application_id)
        if row.share is not None:
            row.share = None
            db.commit()
        return Response(status_code=204)

    @app.get("/api/profiles/{token}")
    def public_profile(token: str, request: Request, db: Session = Depends(get_db)):
        share = db.query(ProfileShare).filter(ProfileShare.token == token).one_or_none()
        if share is None:
            raise HTTPException(status_code=404, detail="That profile was not found.")
        document = share.document_json or {}
        contact = document.get("contact") or {}
        body = {
            "name": contact.get("name") or "Candidate",
            "role_title": share.role_title,
            "document": document,
            "photo": None,
        }
        if share.application is not None:
            body["photo"] = _photo(share.application.cv, document, f"/api/profiles/{token}/photo")
        if share.application is not None and share.application.result_json.get("design"):
            design = ResumeDesign.model_validate(share.application.result_json["design"])
            body["design"] = design.model_dump()
            body["design_html"] = designed_html(CvDocument.model_validate(document), design, _design_photo(share.application.cv, web=True), shared_for=share.role_title)
        user = current_user(request, db)
        if user is not None and share.application is not None and share.application.user_id == user.id:
            body["cv_id"] = share.application.cv_id
            body["application_id"] = share.application.id
        return body

    def company_logo(document: dict, index: int, design=None):
        roles = document.get("experience") or []
        if index < 0 or index >= len(roles):
            raise HTTPException(status_code=404, detail="That employer was not found.")
        employer = roles[index].get("employer") or ""
        overrides = (design or {}).get('company_logos', {})
        key = ' '.join(employer.lower().split())
        if key in overrides:
            return JSONResponse({'url': overrides[key] or None, 'source': 'upload'}, headers={'Cache-Control': 'private, no-store'})
        logo = app.state.logos.lookup(employer)
        return JSONResponse(logo or {"url": None, "source": None}, headers={"Cache-Control": "private, no-store"})

    @app.get("/api/cvs/{cv_id}/logos/{index}")
    def cv_logo(cv_id: int, index: int, request: Request, employer: str | None = None, db: Session = Depends(get_db)):
        user = require_user(request, db)
        profile = owned_cv(db, user, cv_id).profile_json
        if employer is not None:
            names = [role.get('employer', '') for role in profile.get('experience', [])]
            if employer not in names:
                return JSONResponse({'url': None, 'source': None}, headers={'Cache-Control': 'private, no-store'})
            index = names.index(employer)
        return company_logo(profile, index)

    @app.get("/api/applications/{application_id}/logos/{index}")
    def application_logo(application_id: int, index: int, request: Request, db: Session = Depends(get_db)):
        user = require_user(request, db)
        row = owned_application(db, user, application_id)
        return company_logo(_employer_document(row), index, row.result_json.get("design"))

    @app.get("/api/profiles/{token}/logos/{index}")
    def profile_logo(token: str, index: int, db: Session = Depends(get_db)):
        share = db.query(ProfileShare).filter(ProfileShare.token == token).one_or_none()
        if share is None:
            raise HTTPException(status_code=404, detail="That profile was not found.")
        return company_logo(share.document_json or {}, index, share.application.result_json.get("design") if share.application else None)

    @app.get("/api/profiles/{token}/photo")
    def profile_photo(token: str, db: Session = Depends(get_db)):
        share = db.query(ProfileShare).filter(ProfileShare.token == token).one_or_none()
        if share is None or share.application is None:
            raise HTTPException(status_code=404, detail="That profile was not found.")
        return _photo_bytes(share.application.cv)

    @app.get("/api/cv-pages/{token}")
    def public_cv_page(token: str, request: Request, view: str = "", db: Session = Depends(get_db)):
        share = _cv_share_by_token(db, token)
        cv = share.cv
        document = _source_cv_document(cv)
        body = {
            "name": (document.get("contact") or {}).get("name") or cv.label,
            "document": document,
            "photo": _photo(cv, document, f"/api/cv-pages/{token}/photo"),
        }
        if view == "design":
            design = _design_for_public(share, request.query_params)
            body["design_html"] = designed_html(
                CvDocument.model_validate(document),
                design,
                _design_photo(cv, web=True),
            )
        return body

    @app.get("/api/cv-pages/{token}/logos/{index}")
    def public_cv_logo(token: str, index: int, request: Request, db: Session = Depends(get_db)):
        share = _cv_share_by_token(db, token)
        document = _source_cv_document(share.cv)
        design = _design_for_public(share, request.query_params)
        return company_logo(document, index, design.model_dump())

    @app.get("/api/cv-pages/{token}/photo")
    def public_cv_photo(token: str, db: Session = Depends(get_db)):
        share = _cv_share_by_token(db, token)
        return _photo_bytes(share.cv)

    @app.get("/presentation")
    def presentation_root():
        return RedirectResponse("/presentation/", status_code=307)

    @app.get("/presentation/{file_path:path}")
    def presentation_file(file_path: str = ""):
        if not file_path:
            index = PRESENTATION / "index.html"
            if index.is_file():
                return FileResponse(index)
        candidate = (PRESENTATION / file_path).resolve()
        if PRESENTATION.resolve() in candidate.parents and candidate.is_file():
            return FileResponse(candidate)
        if candidate.is_dir() and (candidate / "index.html").is_file():
            return FileResponse(candidate / "index.html")
        index = PRESENTATION / "index.html"
        if index.is_file():
            return FileResponse(index)
        raise HTTPException(status_code=404, detail="Presentation file not found.")

    @app.get("/")
    @app.get("/{full_path:path}")
    def spa(full_path: str = ""):
        if full_path.startswith("api"):
            raise HTTPException(status_code=404, detail="Not found.")
        if full_path:
            candidate = (DIST / full_path).resolve()
            if DIST.resolve() in candidate.parents and candidate.is_file():
                return FileResponse(candidate)
        index = DIST / "index.html"
        if index.is_file():
            return FileResponse(index)
        return JSONResponse(
            {"detail": "The Svelte app is not built yet. From frontend/, run npm install and npm run build."},
            status_code=503,
        )

    return app


def _candidate_name(row: Application) -> str:
    contact = (row.cv.profile_json or {}).get("contact") or {}
    return contact.get("name") or row.cv.label


def _employer_document(row: Application) -> dict:
    """Facts an employer can read. A gap result keeps the saved profile, not a rewrite."""
    raw = row.cv.profile_json or {}
    if row.suitable and (row.result_json or {}).get("kind") == "cv":
        raw = row.result_json.get("document") or raw
    profile = Profile.model_validate(raw)
    return CvDocument(
        contact=profile.contact,
        summary=profile.summary,
        skills=profile.skills,
        experience=profile.experience,
        education=profile.education,
        custom_sections=profile.custom_sections,
    ).model_dump()


def _publish_profile(db: Session, row: Application) -> ProfileShare:
    if row.share is not None:
        row.share = None
        db.flush()
    document = _employer_document(row)
    share = ProfileShare(
        application_id=row.id,
        token=_fresh_profile_token(db, (document.get("contact") or {}).get("name") or ""),
        role_title=row.role_title,
        document_json=document,
    )
    row.share = share
    db.commit()
    db.refresh(row)
    return row.share


def _cv_summary(row: CV) -> dict:
    profile = row.profile_json or {}
    contact = profile.get("contact") or {}
    return {
        "id": row.id,
        "label": row.label,
        "name": contact.get("name") or row.label,
        "created_at": row.created_at.isoformat(),
    }


def _cv_detail(row: CV) -> dict:
    versions = sorted(row.applications, key=lambda item: item.created_at, reverse=True)
    payload = {
        **_cv_summary(row),
        "profile": row.profile_json,
        "photo": _photo(row, row.profile_json, f"/api/cvs/{row.id}/photo"),
        "github": _github_for(row.profile_json) or None,
        "versions": [_version_summary(item) for item in versions],
    }
    if row.public_share is not None:
        payload["public_links"] = _cv_public_links(row.public_share.token)
        payload["public_design"] = dict(row.public_share.design_json or {})
    return payload


def _github_for(document: dict | None) -> str:
    contact = (document or {}).get("contact") or {}
    return github_handle(contact.get("links"))


def _photo(cv: CV, document: dict | None, upload_url: str) -> dict | None:
    """Which photo an employer sees. With no choice saved, a GitHub link on the CV supplies one."""
    choice = cv.photo.source if cv.photo is not None else "github"
    if choice == "upload" and cv.photo is not None and cv.photo.data:
        version = int(cv.photo.updated_at.timestamp())
        return {"url": f"{upload_url}?v={version}", "source": "upload"}
    if choice == "github":
        handle = _github_for(document)
        if handle:
            return {"url": github_avatar(handle), "source": "github"}
    return None


def _photo_bytes(cv: CV) -> Response:
    if cv.photo is None or cv.photo.source != "upload" or not cv.photo.data:
        raise HTTPException(status_code=404, detail="No photo was uploaded for this CV.")
    return Response(
        content=cv.photo.data,
        media_type="image/jpeg",
        headers={"Cache-Control": "private, max-age=300"},
    )


def _application_summary(row: Application) -> dict:
    return {
        "id": row.id,
        "cv_id": row.cv_id,
        "role_title": row.role_title,
        "job_url": row.job_url,
        "fit_score": row.fit_score,
        "suitable": row.suitable,
        "created_at": row.created_at.isoformat(),
    }


def _version_summary(row: Application) -> dict:
    summary = _application_summary(row)
    if row.share is not None:
        summary["share_path"] = f"/profiles/{row.share.token}"
    return summary


def _application_detail(row: Application) -> dict:
    insights = row.result_json.get("application_insights") or {}
    if insights.get("fingerprint") != pitch_fingerprint(row.role_title, {**row.skill_board_json, "suitable": row.suitable}, _employer_document(row), row.job_description):
        insights = {}
    def artifact(key):
        value = insights.get(key)
        if not value:
            return None
        revision = hashlib.sha256(json.dumps([insights['fingerprint'], value], sort_keys=True).encode()).hexdigest()
        return {**value, "revision": revision}
    return {
        "honest_review": artifact("honest_review"),
        "cover_letter": artifact("cover_letter"),
        **_version_summary(row),
        "candidate_name": _candidate_name(row),
        "design": row.result_json.get("design"),
        "design_html": designed_html(CvDocument.model_validate(_employer_document(row)), ResumeDesign.model_validate(row.result_json["design"]), _design_photo(row.cv, web=True)) if row.result_json.get("design") else None,
        "skill_board": row.skill_board_json,
        "saved_document": _employer_document(row),
        "result": {key: value for key, value in row.result_json.items() if key not in ("cover_letter", "application_insights")},
    }


async def _read_upload(file: UploadFile, max_bytes: int, too_large: str) -> bytes:
    chunks: list[bytes] = []
    size = 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        size += len(chunk)
        if size > max_bytes:
            raise HTTPException(status_code=400, detail=too_large)
        chunks.append(chunk)
    return b"".join(chunks)


def _name_slug(name: str) -> str:
    """First and last name, ASCII, for a public profile path."""
    folded = unicodedata.normalize("NFKD", name or "")
    ascii_name = folded.encode("ascii", "ignore").decode("ascii")
    parts = [part for part in re.split(r"\s+", ascii_name.strip()) if part]
    if len(parts) >= 2:
        chosen = f"{parts[0]} {parts[-1]}"
    elif parts:
        chosen = parts[0]
    else:
        chosen = "profile"
    slug = "".join(ch.lower() if ch.isalnum() else "-" for ch in chosen)
    slug = "-".join(part for part in slug.split("-") if part) or "profile"
    return slug[:47].strip("-") or "profile"


def _profile_token(name: str) -> str:
    return f"{_name_slug(name)}-{secrets.token_hex(8)}"


def _fresh_profile_token(db: Session, name: str) -> str:
    for _ in range(5):
        token = _profile_token(name)
        if _public_token_taken(db, token):
            continue
        return token
    raise RuntimeError("Could not allocate a profile link.")


def _public_token_taken(db: Session, token: str) -> bool:
    if db.query(ProfileShare.id).filter(ProfileShare.token == token).first():
        return True
    return db.query(CvShare.id).filter(CvShare.token == token).first() is not None


def _cv_public_links(token: str) -> dict:
    return {"raw_path": f"/cv/{token}", "design_path": f"/cv/{token}/design"}


def _source_cv_document(cv: CV) -> dict:
    profile = Profile.model_validate(cv.profile_json or {})
    return CvDocument(
        contact=profile.contact,
        summary=profile.summary,
        skills=profile.skills,
        experience=profile.experience,
        education=profile.education,
        custom_sections=profile.custom_sections,
    ).model_dump()


def _ensure_cv_share(db: Session, cv: CV) -> CvShare:
    if cv.public_share is not None:
        return cv.public_share
    contact = (cv.profile_json or {}).get("contact") or {}
    share = CvShare(cv_id=cv.id, token=_fresh_profile_token(db, contact.get("name") or cv.label))
    cv.public_share = share
    db.add(share)
    db.commit()
    db.refresh(cv)
    return share


def _cv_share_by_token(db: Session, token: str) -> CvShare:
    share = db.query(CvShare).filter(CvShare.token == token).one_or_none()
    if share is None:
        raise HTTPException(status_code=404, detail="That CV link was not found.")
    return share


def _sync_cv_design(db: Session, cv_id: int, design: ResumeDesign) -> None:
    share = db.query(CvShare).filter(CvShare.cv_id == cv_id).one_or_none()
    if share is not None:
        share.design_json = design.model_dump()


def _design_query_overrides(params) -> dict:
    overrides: dict = {}
    for key in ("template", "accent", "palette", "font", "photo_size", "photo_shape", "text_size", "spacing"):
        value = params.get(key)
        if value:
            overrides[key] = value
    if "show_photo" in params:
        overrides["show_photo"] = str(params.get("show_photo", "")).lower() in ("1", "true", "yes")
    sections = params.get("sections")
    if sections:
        overrides["sections"] = [part.strip() for part in str(sections).split(",") if part.strip()]
    return overrides


def _design_for_public(share: CvShare, params) -> ResumeDesign:
    merged = {**(share.design_json or {}), **_design_query_overrides(params)}
    try:
        return ResumeDesign.model_validate(merged)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail="Those design settings are not valid.") from exc


def _pdf_filename(role_title: str) -> str:
    slug = "".join(ch.lower() if ch.isalnum() else "-" for ch in role_title).strip("-")
    slug = "-".join(part for part in slug.split("-") if part) or "cv"
    return f"{slug}.pdf"


app = create_app()


def _design_photo(cv: CV, *, web: bool = False) -> str:
    # PDFs embed uploads only; browser profiles also honor the GitHub preference.
    if cv.photo is not None and cv.photo.source == "upload" and cv.photo.data:
        return "data:image/jpeg;base64," + base64.b64encode(cv.photo.data).decode("ascii")
    if web:
        selected = _photo(cv, cv.profile_json, "")
        if selected and selected["source"] == "github":
            return selected["url"]
    return ""
