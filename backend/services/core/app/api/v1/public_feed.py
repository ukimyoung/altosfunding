"""로그인 없이 보는 공개 API.

- GET /public/challenge-passes: 홈 'Passed Challenge' 스크롤 띠.
  core.challenge_pass_feed를 읽는다. 챌린지 계좌가 PASSED가 되면 자동으로 들어가고(app.services.pass_feed),
  관리자가 직접 넣은 임시 데이터도 함께 보인다. 이름은 서버에서 가려서 보낸다.
"""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import text

from app.api.v1.auth import Session

router = APIRouter(prefix="/public", tags=["public"])

MASK_VISIBLE = 3


class ChallengePassOut(BaseModel):
    name: str
    passed_at: datetime


def mask_name(name: str) -> str:
    """영문은 앞 3글자 + *** (Daiv Kim → Dai***, Lee → Lee***).
    한글 등은 첫 글자·끝 글자만 (홍길동 → 홍*동, 남궁민수 → 남**수, 이순 → 이*) — 2026-12-15 사용자 결정."""
    name = name.strip()
    if name.isascii():
        return name[:MASK_VISIBLE] + "***"
    full = "".join(name.split())
    return full[0] + "*" if len(full) <= 2 else full[0] + "*" * (len(full) - 2) + full[-1]


@router.get("/challenge-passes", response_model=list[ChallengePassOut], summary="챌린지 통과 띠 (최근 순)")
async def list_challenge_passes(
    session: Session, limit: Annotated[int, Query(ge=1, le=50)] = 20
) -> list[ChallengePassOut]:
    """통과 시각이 지금 이전인 것만 최근 순으로. 이름은 가린 값."""
    rows = await session.execute(
        text(
            "select name, passed_at from core.challenge_pass_feed"
            " where passed_at <= now() order by passed_at desc, id desc limit :limit"
        ),
        {"limit": limit},
    )
    return [ChallengePassOut(name=mask_name(r.name), passed_at=r.passed_at) for r in rows]
