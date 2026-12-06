"""로그인 없이 보는 공개 API.

- GET /public/challenge-passes: 홈 'Passed Challenge' 스크롤 띠.
  지금은 임시 테이블 core.challenge_pass_feed를 읽는다. 이름은 서버에서 가려서 보낸다.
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
    """앞 3글자만 보이고 나머지는 ***로 (Daiv → Dai***, Lee → Lee***)."""
    return name.strip()[:MASK_VISIBLE] + "***"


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
