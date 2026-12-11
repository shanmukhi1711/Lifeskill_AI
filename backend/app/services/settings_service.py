"""Settings service: preference updates, share-link revocation, JSON export, and deletion."""

import shutil
from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import verify_password
from app.models.assessment import DiagnosticSession, EvidenceEvent
from app.models.governance import (
    CodeSubmission,
    DocumentPageChunk,
    KnowledgePassport,
    PassportShareToken,
    UploadedDocument,
)
from app.models.knowledge_graph import Concept, ConceptEdge, TargetRole
from app.models.learner_state import (
    LearningIntervention,
    RetentionSchedule,
    RootCauseHypothesis,
    UserConceptState,
)
from app.models.user import User, UserGoal
from app.schemas.phase8 import (
    DeleteAccountRequest,
    DeleteAccountResponse,
    RevokeAllPassportsResponse,
    SettingsGoalOut,
    SettingsOverviewResponse,
    SettingsRoleOptionOut,
    UpdateSettingsRequest,
    UserDataExportResponse,
)
from app.services import pdf_kg_service

PRIVACY_DISCLOSURE = (
    "Your evidence logs, code submissions, and uploaded PDFs are isolated via backend service "
    "authorization and PostgreSQL Row-Level Security policies. You can export your full JSON archive "
    "or permanently erase your account and files at any time."
)


async def get_settings_overview(db: AsyncSession, user: User) -> SettingsOverviewResponse:
    """Return user profile, active learning goal, role options, and data footprint counts."""
    roles = (await db.execute(select(TargetRole).order_by(TargetRole.name))).scalars().all()
    roles_by_id = {r.id: r for r in roles}

    goal = (
        await db.execute(
            select(UserGoal)
            .where(UserGoal.user_id == user.id)
            .order_by(UserGoal.updated_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    role_obj = roles_by_id.get(goal.target_role_id) if (goal and goal.target_role_id) else None

    passports = (
        await db.execute(
            select(KnowledgePassport).where(
                KnowledgePassport.user_id == user.id,
                KnowledgePassport.revoked_at.is_(None),
            )
        )
    ).scalars().all()
    tokens = (
        await db.execute(
            select(PassportShareToken).where(
                PassportShareToken.user_id == user.id,
                PassportShareToken.revoked_at.is_(None),
            )
        )
    ).scalars().all()
    docs = (
        await db.execute(select(UploadedDocument.id).where(UploadedDocument.user_id == user.id))
    ).scalars().all()
    events = (
        await db.execute(select(EvidenceEvent.id).where(EvidenceEvent.user_id == user.id))
    ).scalars().all()

    return SettingsOverviewResponse(
        user_id=user.id,
        email=user.email,
        display_name=user.display_name,
        created_at=user.created_at,
        goal=SettingsGoalOut(
            target_role_id=goal.target_role_id if goal else None,
            target_role_slug=role_obj.slug if role_obj else None,
            target_role_name=role_obj.name if role_obj else None,
            experience_level=goal.experience_level if goal else "intermediate",
            weekly_minutes_budget=goal.weekly_minutes_budget if goal else 300,
            target_deadline=goal.target_deadline if goal else None,
        ),
        available_roles=[
            SettingsRoleOptionOut(id=r.id, slug=r.slug, name=r.name) for r in roles
        ],
        active_passports_count=len(passports),
        active_share_tokens_count=len(tokens),
        uploaded_documents_count=len(docs),
        evidence_events_count=len(events),
        privacy_disclosure=PRIVACY_DISCLOSURE,
    )


async def update_settings_and_goal(
    db: AsyncSession,
    user: User,
    payload: UpdateSettingsRequest,
) -> SettingsOverviewResponse:
    """Update profile display name and learning goal preferences."""
    db_user = await db.get(User, user.id)
    if db_user is None or not db_user.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    if payload.display_name is not None:
        db_user.display_name = payload.display_name.strip()

    goal = (
        await db.execute(
            select(UserGoal)
            .where(UserGoal.user_id == user.id)
            .order_by(UserGoal.updated_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if goal is None:
        goal = UserGoal(user_id=user.id)
        db.add(goal)

    if payload.target_role_id is not None:
        role_exists = await db.get(TargetRole, payload.target_role_id)
        if role_exists is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target role not found.")
        goal.target_role_id = payload.target_role_id
    if payload.experience_level is not None:
        goal.experience_level = payload.experience_level
    if payload.weekly_minutes_budget is not None:
        goal.weekly_minutes_budget = payload.weekly_minutes_budget
    if payload.target_deadline is not None:
        goal.target_deadline = payload.target_deadline

    await db.flush()
    return await get_settings_overview(db, db_user)


async def revoke_all_passports_and_tokens(
    db: AsyncSession, user_id: UUID
) -> RevokeAllPassportsResponse:
    """Immediately revoke every Knowledge Passport and public verification link owned by user."""
    now = datetime.now(UTC)
    passports = (
        await db.execute(
            select(KnowledgePassport).where(
                KnowledgePassport.user_id == user_id,
                KnowledgePassport.revoked_at.is_(None),
            )
        )
    ).scalars().all()
    for kp in passports:
        kp.revoked_at = now

    tokens = (
        await db.execute(
            select(PassportShareToken).where(
                PassportShareToken.user_id == user_id,
                PassportShareToken.revoked_at.is_(None),
            )
        )
    ).scalars().all()
    for tok in tokens:
        tok.revoked_at = now

    await db.flush()
    return RevokeAllPassportsResponse(
        revoked_passports_count=len(passports),
        revoked_tokens_count=len(tokens),
        message=(
            f"Revoked {len(passports)} passport(s) and {len(tokens)} public verification link(s). "
            "Public verification tokens now report REVOKED."
        ),
    )


async def export_user_data_archive(
    db: AsyncSession, user: User
) -> UserDataExportResponse:
    """Export all user-scoped records cleanly as a structured JSON archive (no secrets/hashes)."""
    concepts_map = {
        c.id: c.name for c in (await db.execute(select(Concept))).scalars().all()
    }
    goals = (await db.execute(select(UserGoal).where(UserGoal.user_id == user.id))).scalars().all()
    states = (
        await db.execute(select(UserConceptState).where(UserConceptState.user_id == user.id))
    ).scalars().all()
    sessions = (
        await db.execute(select(DiagnosticSession).where(DiagnosticSession.user_id == user.id))
    ).scalars().all()
    events = (
        await db.execute(select(EvidenceEvent).where(EvidenceEvent.user_id == user.id))
    ).scalars().all()
    hypotheses = (
        await db.execute(select(RootCauseHypothesis).where(RootCauseHypothesis.user_id == user.id))
    ).scalars().all()
    interventions = (
        await db.execute(select(LearningIntervention).where(LearningIntervention.user_id == user.id))
    ).scalars().all()
    schedules = (
        await db.execute(select(RetentionSchedule).where(RetentionSchedule.user_id == user.id))
    ).scalars().all()
    submissions = (
        await db.execute(select(CodeSubmission).where(CodeSubmission.user_id == user.id))
    ).scalars().all()
    docs = (
        await db.execute(select(UploadedDocument).where(UploadedDocument.user_id == user.id))
    ).scalars().all()
    chunks = (
        await db.execute(select(DocumentPageChunk).where(DocumentPageChunk.user_id == user.id))
    ).scalars().all()
    priv_concepts = (
        await db.execute(select(Concept).where(Concept.user_id == user.id))
    ).scalars().all()
    priv_edges = (
        await db.execute(select(ConceptEdge).where(ConceptEdge.user_id == user.id))
    ).scalars().all()
    passports = (
        await db.execute(select(KnowledgePassport).where(KnowledgePassport.user_id == user.id))
    ).scalars().all()

    return UserDataExportResponse(
        exported_at=datetime.now(UTC),
        schema_version="1.0.0",
        profile={
            "id": str(user.id),
            "email": user.email,
            "display_name": user.display_name,
            "created_at": user.created_at.isoformat(),
        },
        goals=[
            {
                "id": str(g.id),
                "target_role_id": str(g.target_role_id) if g.target_role_id else None,
                "experience_level": g.experience_level,
                "weekly_minutes_budget": g.weekly_minutes_budget,
                "target_deadline": g.target_deadline.isoformat() if g.target_deadline else None,
                "updated_at": g.updated_at.isoformat(),
            }
            for g in goals
        ],
        concept_states=[
            {
                "concept_id": str(s.concept_id),
                "concept_name": concepts_map.get(s.concept_id),
                "mastery_prob": s.mastery_prob,
                "epistemic_uncertainty": s.epistemic_uncertainty,
                "ci_lower": s.ci_lower,
                "ci_upper": s.ci_upper,
                "fragile_risk_score": s.fragile_risk_score,
                "knowledge_state": s.knowledge_state,
                "practical_validated": s.practical_validated,
                "model_name": s.model_name,
                "model_version": s.model_version,
                "updated_at": s.updated_at.isoformat(),
            }
            for s in states
        ],
        diagnostic_sessions=[
            {
                "id": str(ds.id),
                "session_kind": ds.session_kind,
                "target_concept_id": str(ds.target_concept_id) if ds.target_concept_id else None,
                "model_version": ds.model_version,
                "started_at": ds.started_at.isoformat(),
                "completed_at": ds.completed_at.isoformat() if ds.completed_at else None,
            }
            for ds in sessions
        ],
        evidence_events=[
            {
                "id": str(ev.id),
                "concept_id": str(ev.concept_id),
                "concept_name": concepts_map.get(ev.concept_id),
                "item_id": str(ev.item_id),
                "is_correct": ev.is_correct,
                "score": ev.score,
                "response_latency_ms": ev.response_latency_ms,
                "self_confidence": ev.self_confidence,
                "execution_provenance": ev.execution_provenance,
                "created_at": ev.created_at.isoformat(),
            }
            for ev in events
        ],
        root_cause_hypotheses=[
            {
                "id": str(h.id),
                "target_concept_id": str(h.target_concept_id),
                "candidate_ancestor_id": str(h.candidate_ancestor_id),
                "rank_order": h.rank_order,
                "posterior_score": h.posterior_score,
                "status": h.status,
                "created_at": h.created_at.isoformat(),
            }
            for h in hypotheses
        ],
        learning_interventions=[
            {
                "id": str(li.id),
                "concept_id": str(li.concept_id),
                "intervention_arm": li.intervention_arm,
                "is_randomized_assignment": li.is_randomized_assignment,
                "baseline_mastery": li.baseline_mastery,
                "immediate_post_score": li.immediate_post_score,
                "created_at": li.created_at.isoformat(),
            }
            for li in interventions
        ],
        retention_schedules=[
            {
                "id": str(rs.id),
                "concept_id": str(rs.concept_id),
                "due_7d_at": rs.due_7d_at.isoformat(),
                "retention_7d_score": rs.retention_7d_score,
                "due_21d_at": rs.due_21d_at.isoformat(),
                "retention_21d_score": rs.retention_21d_score,
                "status": rs.status,
            }
            for rs in schedules
        ],
        code_submissions=[
            {
                "id": str(cs.id),
                "item_id": str(cs.item_id),
                "execution_mode": cs.execution_mode,
                "code_sha256": cs.code_sha256,
                "passed_tests": cs.passed_tests,
                "total_tests": cs.total_tests,
                "runtime_ms": cs.runtime_ms,
                "memory_kb": cs.memory_kb,
                "created_at": cs.created_at.isoformat(),
            }
            for cs in submissions
        ],
        uploaded_documents=[
            {
                "id": str(d.id),
                "original_filename": d.original_filename,
                "sha256_hex": d.sha256_hex,
                "byte_size": d.byte_size,
                "page_count": d.page_count,
                "extraction_status": d.extraction_status,
                "created_at": d.created_at.isoformat(),
            }
            for d in docs
        ],
        document_page_chunks=[
            {
                "id": str(ch.id),
                "document_id": str(ch.document_id),
                "page_number": ch.page_number,
                "text_excerpt": ch.text_excerpt,
            }
            for ch in chunks
        ],
        private_concepts=[
            {
                "id": str(c.id),
                "name": c.name,
                "summary": c.summary,
                "review_status": c.review_status,
                "source_page_start": c.source_page_start,
            }
            for c in priv_concepts
        ],
        private_edges=[
            {
                "id": str(e.id),
                "source_concept_id": str(e.source_concept_id),
                "target_concept_id": str(e.target_concept_id),
                "edge_kind": e.edge_kind,
                "weight": e.weight,
                "review_status": e.review_status,
                "source_page": e.source_page,
            }
            for e in priv_edges
        ],
        knowledge_passports=[
            {
                "id": str(kp.id),
                "payload_sha256": kp.payload_sha256,
                "signature_alg": kp.signature_alg,
                "signing_key_id": kp.signing_key_id,
                "model_version": kp.model_version,
                "issued_at": kp.issued_at.isoformat(),
                "revoked_at": kp.revoked_at.isoformat() if kp.revoked_at else None,
                "payload_json": kp.payload_json,
            }
            for kp in passports
        ],
    )


async def delete_user_account_and_files(
    db: AsyncSession,
    user: User,
    payload: DeleteAccountRequest,
) -> DeleteAccountResponse:
    """Verify password + confirmation phrase, delete uploaded files, and purge user records."""
    if payload.confirmation_phrase.strip() != "DELETE MY ACCOUNT":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='Confirmation phrase must equal "DELETE MY ACCOUNT".',
        )

    db_user = await db.get(User, user.id)
    if db_user is None or not verify_password(payload.password, db_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid account password.",
        )

    # Remove uploaded PDF binaries from private user directory on disk
    user_upload_dir = (pdf_kg_service.UPLOAD_ROOT / str(user.id)).resolve()
    removed_files = 0
    if user_upload_dir.exists() and pdf_kg_service.UPLOAD_ROOT.resolve() in user_upload_dir.parents:
        removed_files = sum(1 for p in user_upload_dir.rglob("*") if p.is_file())
        shutil.rmtree(user_upload_dir, ignore_errors=True)

    # Purge private graph children explicitly before cascading user deletion
    priv_edges = (await db.execute(select(ConceptEdge).where(ConceptEdge.user_id == user.id))).scalars().all()
    for e in priv_edges:
        await db.delete(e)
    priv_concepts = (await db.execute(select(Concept).where(Concept.user_id == user.id))).scalars().all()
    for c in priv_concepts:
        await db.delete(c)
    await db.flush()

    await db.delete(db_user)
    await db.flush()

    return DeleteAccountResponse(
        deleted=True,
        removed_upload_files=removed_files,
        message="Account, learning records, passports, and uploaded PDFs permanently deleted.",
    )
