"""Cryptographic Knowledge Passport service (SHA-256 + Ed25519 signing, verification, revocation, PDF)."""

import base64
import json
import os
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import sha256_hex
from app.models.assessment import DiagnosticSession, EvidenceEvent
from app.models.governance import KnowledgePassport, PassportShareToken
from app.models.knowledge_graph import Concept, Domain
from app.models.learner_state import UserConceptState
from app.schemas.phase6 import (
    IssuePassportRequest,
    PassportOut,
    PassportSkillClaimOut,
    PublicPassportVerifyResponse,
)

ACCREDITATION_DISCLOSURE = (
    "Cryptographic SHA-256 + Ed25519 verification proves evidence payload integrity and "
    "LIFESKILL AI issuer authenticity—it does NOT represent external academic/industry "
    "accreditation or guaranteed employability."
)

KEY_DIR = Path(__file__).resolve().parents[2] / ".keys"
PRIVATE_KEY_FILE = KEY_DIR / "passport_ed25519.pem"


def _load_or_create_signing_key() -> tuple[Ed25519PrivateKey, str, str]:
    """Load protected server-side Ed25519 signing key from env or local key store."""
    env_pem = os.environ.get("PASSPORT_ED25519_PRIVATE_KEY_PEM")
    if env_pem:
        priv = serialization.load_pem_private_key(env_pem.encode("utf-8"), password=None)
        assert isinstance(priv, Ed25519PrivateKey)
    elif PRIVATE_KEY_FILE.exists():
        priv = serialization.load_pem_private_key(PRIVATE_KEY_FILE.read_bytes(), password=None)
        assert isinstance(priv, Ed25519PrivateKey)
    else:
        KEY_DIR.mkdir(parents=True, exist_ok=True)
        priv = Ed25519PrivateKey.generate()
        pem_bytes = priv.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
        PRIVATE_KEY_FILE.write_bytes(pem_bytes)

    pub_pem = (
        priv.public_key()
        .public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        .decode("utf-8")
    )
    key_id = sha256_hex(pub_pem)[:16]
    return priv, pub_pem, key_id


def _canonical_json_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def _map_provenance_label(session_kind: str, exec_prov: str) -> str:
    if session_kind in ("retention_7d", "retention_21d"):
        return "Delayed Retention Check"
    if session_kind == "practice" or exec_prov in (
        "server_sandbox",
        "client_pyodide_wasm",
        "client_sqlite_wasm",
    ):
        return "Practice Lab"
    return "Adaptive Diagnostic"


def build_passport_pdf_bytes(passport: KnowledgePassport) -> bytes:
    """Build a minimal standards-compliant PDF 1.4 dossier without external binary deps."""
    payload = passport.payload_json or {}
    claims = payload.get("claims", [])

    lines = [
        "LIFESKILL AI - CRYPTOGRAPHIC KNOWLEDGE PASSPORT",
        f"Passport ID: {passport.id}",
        f"Subject Pseudonym: {payload.get('subject_pseudonym', 'anonymous')}",
        f"Issued At (UTC): {passport.issued_at.isoformat()}",
        f"Model Version: {passport.model_version}",
        f"Signing Key ID: {passport.signing_key_id} ({passport.signature_alg})",
        f"SHA-256 Digest: {passport.payload_sha256}",
        f"Status: {'REVOKED' if passport.revoked_at else 'ACTIVE'}",
        "------------------------------------------------------------------",
        "Disclosure: Cryptographic integrity proves record authenticity only;",
        "not external accreditation or guaranteed employability.",
        "------------------------------------------------------------------",
        f"Verified Skill Claims ({len(claims)}):",
    ]
    for c in claims[:28]:
        prov = ", ".join(c.get("evidence_provenance", [])) or "Prior"
        lines.append(
            f"- {c['concept_name']} [{c['domain_name']}]: "
            f"P(L)={int(c['mastery_prob']*100)}% CI[{c['ci_lower']:.2f},{c['ci_upper']:.2f}] "
            f"{c['knowledge_state']} ({prov})"
        )

    def _pdf_escape(text: str) -> str:
        clean = text.encode("latin-1", "replace").decode("latin-1")
        return clean.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    text_ops = ["BT", "/F1 9 Tf", "40 760 Td", "13 TL"]
    for idx, line in enumerate(lines):
        if idx == 0:
            text_ops.append(f"({_pdf_escape(line)}) Tj")
        else:
            text_ops.append(f"T* ({_pdf_escape(line)}) Tj")
    text_ops.append("ET")
    stream_bytes = "\n".join(text_ops).encode("latin-1")

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n",
        b"4 0 obj\n<< /Length " + str(len(stream_bytes)).encode("ascii") + b" >>\nstream\n" + stream_bytes + b"\nendstream\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>\nendobj\n",
    ]

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)

    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "ascii"
        )
    )
    return bytes(pdf)


async def issue_knowledge_passport(
    db: AsyncSession,
    user_id: UUID,
    payload_req: IssuePassportRequest,
) -> PassportOut:
    """Generate, SHA-256 hash, and Ed25519-sign a PII-free Knowledge Passport."""
    domains = {d.id: d.name for d in (await db.execute(select(Domain))).scalars().all()}
    concepts = {c.id: c for c in (await db.execute(select(Concept))).scalars().all()}

    stmt = select(UserConceptState).where(UserConceptState.user_id == user_id)
    if payload_req.include_only_assessed:
        stmt = stmt.where(UserConceptState.last_evidence_at.is_not(None))
    states = (await db.execute(stmt)).scalars().all()

    ev_rows = (
        await db.execute(
            select(EvidenceEvent, DiagnosticSession)
            .join(DiagnosticSession, DiagnosticSession.id == EvidenceEvent.session_id)
            .where(EvidenceEvent.user_id == user_id)
        )
    ).all()

    prov_by_concept: dict[UUID, set[str]] = {}
    prov_counts: dict[str, int] = {
        "Adaptive Diagnostic": 0,
        "Practice Lab": 0,
        "Delayed Retention Check": 0,
    }
    for ev, sess in ev_rows:
        label = _map_provenance_label(sess.session_kind, ev.execution_provenance)
        prov_by_concept.setdefault(ev.concept_id, set()).add(label)
        prov_counts[label] = prov_counts.get(label, 0) + 1

    claims: list[dict[str, Any]] = []
    for st in sorted(states, key=lambda s: s.mastery_prob, reverse=True):
        c = concepts.get(st.concept_id)
        if c is None:
            continue
        claims.append(
            {
                "concept_name": c.name,
                "domain_name": domains.get(c.domain_id, "General"),
                "mastery_prob": round(st.mastery_prob, 4),
                "epistemic_uncertainty": round(st.epistemic_uncertainty, 4),
                "ci_lower": round(st.ci_lower, 4),
                "ci_upper": round(st.ci_upper, 4),
                "knowledge_state": st.knowledge_state,
                "evidence_provenance": sorted(prov_by_concept.get(c.id, {"Adaptive Diagnostic"})),
                "last_evidence_at": st.last_evidence_at.isoformat() if st.last_evidence_at else None,
            }
        )

    now = datetime.now(UTC)
    subject_pseudonym = f"learner-{sha256_hex(str(user_id))[:12]}"
    model_version = "bkt_wilson_0.6.0"

    passport_payload = {
        "schema_version": "1.0",
        "subject_pseudonym": subject_pseudonym,
        "issued_at": now.isoformat(),
        "model_version": model_version,
        "provenance_summary": prov_counts,
        "claims": claims,
        "accreditation_disclosure": ACCREDITATION_DISCLOSURE,
    }

    canonical_bytes = _canonical_json_bytes(passport_payload)
    digest_hex = sha256_hex(canonical_bytes)

    priv_key, _, key_id = _load_or_create_signing_key()
    sig_bytes = priv_key.sign(canonical_bytes)
    sig_b64 = base64.b64encode(sig_bytes).decode("ascii")

    kp = KnowledgePassport(
        user_id=user_id,
        payload_json=passport_payload,
        payload_sha256=digest_hex,
        signature_alg="Ed25519",
        signature_b64=sig_b64,
        signing_key_id=key_id,
        model_version=model_version,
        issued_at=now,
    )
    db.add(kp)
    await db.flush()

    raw_token = secrets.token_urlsafe(24)
    expires_at = (
        now + timedelta(days=payload_req.expires_days)
        if payload_req.expires_days
        else None
    )
    share = PassportShareToken(
        passport_id=kp.id,
        user_id=user_id,
        token_hash=sha256_hex(raw_token),
        expires_at=expires_at,
    )
    db.add(share)
    await db.flush()

    return PassportOut(
        passport_id=kp.id,
        payload_sha256=kp.payload_sha256,
        signature_alg=kp.signature_alg,
        signature_b64=kp.signature_b64,
        signing_key_id=kp.signing_key_id,
        model_version=kp.model_version,
        issued_at=kp.issued_at,
        revoked_at=kp.revoked_at,
        share_token=raw_token,
        claims_count=len(claims),
        provenance_summary=prov_counts,
        claims=[PassportSkillClaimOut(**c) for c in claims],
        accreditation_disclosure=ACCREDITATION_DISCLOSURE,
    )


async def list_user_passports(db: AsyncSession, user_id: UUID) -> list[PassportOut]:
    """List passports strictly owned by the authenticated user."""
    rows = (
        await db.execute(
            select(KnowledgePassport)
            .where(KnowledgePassport.user_id == user_id)
            .order_by(KnowledgePassport.issued_at.desc())
        )
    ).scalars().all()

    outs: list[PassportOut] = []
    for kp in rows:
        payload = kp.payload_json or {}
        claims = payload.get("claims", [])
        outs.append(
            PassportOut(
                passport_id=kp.id,
                payload_sha256=kp.payload_sha256,
                signature_alg=kp.signature_alg,
                signature_b64=kp.signature_b64,
                signing_key_id=kp.signing_key_id,
                model_version=kp.model_version,
                issued_at=kp.issued_at,
                revoked_at=kp.revoked_at,
                share_token=None,
                claims_count=len(claims),
                provenance_summary=payload.get("provenance_summary", {}),
                claims=[PassportSkillClaimOut(**c) for c in claims],
                accreditation_disclosure=ACCREDITATION_DISCLOSURE,
            )
        )
    return outs


async def revoke_passport(db: AsyncSession, user_id: UUID, passport_id: UUID) -> PassportOut:
    """Instantly revoke a passport and all its public share tokens."""
    kp = (
        await db.execute(
            select(KnowledgePassport).where(
                KnowledgePassport.id == passport_id,
                KnowledgePassport.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if kp is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Passport not found.")

    now = datetime.now(UTC)
    kp.revoked_at = now
    tokens = (
        await db.execute(
            select(PassportShareToken).where(
                PassportShareToken.passport_id == kp.id,
                PassportShareToken.user_id == user_id,
            )
        )
    ).scalars().all()
    for t in tokens:
        t.revoked_at = now
    await db.flush()

    payload = kp.payload_json or {}
    claims = payload.get("claims", [])
    return PassportOut(
        passport_id=kp.id,
        payload_sha256=kp.payload_sha256,
        signature_alg=kp.signature_alg,
        signature_b64=kp.signature_b64,
        signing_key_id=kp.signing_key_id,
        model_version=kp.model_version,
        issued_at=kp.issued_at,
        revoked_at=kp.revoked_at,
        share_token=None,
        claims_count=len(claims),
        provenance_summary=payload.get("provenance_summary", {}),
        claims=[PassportSkillClaimOut(**c) for c in claims],
        accreditation_disclosure=ACCREDITATION_DISCLOSURE,
    )


async def get_passport_for_pdf(
    db: AsyncSession, user_id: UUID, passport_id: UUID
) -> KnowledgePassport:
    """Fetch user-owned passport for PDF export."""
    kp = (
        await db.execute(
            select(KnowledgePassport).where(
                KnowledgePassport.id == passport_id,
                KnowledgePassport.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if kp is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Passport not found.")
    return kp


async def verify_public_token(db: AsyncSession, raw_token: str) -> PublicPassportVerifyResponse:
    """Publicly verify a Knowledge Passport via opaque share token with zero PII exposure."""
    token_hash = sha256_hex(raw_token)
    share = (
        await db.execute(
            select(PassportShareToken).where(PassportShareToken.token_hash == token_hash)
        )
    ).scalar_one_or_none()
    if share is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Verification token not found.")

    kp = await db.get(KnowledgePassport, share.passport_id)
    if kp is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Passport record not found.")

    now = datetime.now(UTC)
    is_expired = False
    if share.expires_at is not None:
        exp = share.expires_at if share.expires_at.tzinfo else share.expires_at.replace(tzinfo=UTC)
        is_expired = exp <= now

    is_revoked = bool(kp.revoked_at is not None or share.revoked_at is not None)

    payload = kp.payload_json or {}
    canonical_bytes = _canonical_json_bytes(payload)
    recomputed_sha256 = sha256_hex(canonical_bytes)
    sha256_verified = recomputed_sha256 == kp.payload_sha256

    priv_key, pub_pem, _ = _load_or_create_signing_key()
    pub_key: Ed25519PublicKey = priv_key.public_key()
    signature_valid = False
    try:
        pub_key.verify(base64.b64decode(kp.signature_b64), canonical_bytes)
        signature_valid = True
    except (InvalidSignature, ValueError):
        signature_valid = False

    if is_revoked:
        v_status = "REVOKED"
    elif is_expired:
        v_status = "EXPIRED"
    elif sha256_verified and signature_valid:
        v_status = "VERIFIED"
    else:
        v_status = "INVALID_SIGNATURE"

    claims = payload.get("claims", [])
    return PublicPassportVerifyResponse(
        passport_id=kp.id,
        verification_status=v_status,
        is_revoked=is_revoked,
        sha256_verified=sha256_verified,
        signature_valid=signature_valid,
        payload_sha256=kp.payload_sha256,
        signature_alg=kp.signature_alg,
        signing_key_id=kp.signing_key_id,
        public_key_pem=pub_pem,
        model_version=kp.model_version,
        issued_at=kp.issued_at,
        subject_pseudonym=str(payload.get("subject_pseudonym", "learner-anon")),
        provenance_summary=payload.get("provenance_summary", {}),
        claims=[PassportSkillClaimOut(**c) for c in claims],
        accreditation_disclosure=ACCREDITATION_DISCLOSURE,
    )
