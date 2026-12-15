"""홈 'Passed Challenge' 띠 (core.challenge_pass_feed) 자동 등록.

2026-12-15 사용자 결정:
- 챌린지 계좌 상태가 PASSED로 바뀌는 순간(자동 판정·관리자 확인하기·양방향 '혐의 없음'·결정 되돌림 모두)
  같은 트랜잭션에서 한 줄 넣는다. 계좌마다 한 줄 (account_id 유일).
- PASSED에서 다른 상태로 바뀌면(재판정 FAILED·양방향 위반 확정·결정 되돌림) 그 줄을 지운다.
- 이름이 없는 회원은 넣지 않는다. 이름은 원래대로 저장하고 공개 API가 가려서 보낸다.
- 관리자가 직접 넣은 임시 데이터(account_id null)는 건드리지 않는다.

trading_rules.change_status가 부른다.
"""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import TradingAccount, User


def display_name(first: str | None, last: str | None) -> str:
    """저장할 이름. 영문은 '이름 성', 한글 등은 붙여서 (제휴 화면 mask_name과 같은 순서)."""
    first, last = (first or "").strip(), (last or "").strip()
    if (first + last).isascii():
        return f"{first} {last}".strip()
    return first + last


async def on_status_change(
    session: AsyncSession, account: TradingAccount, from_status: str, to_status: str
) -> None:
    if account.tier != "CHALLENGE" or from_status == to_status:
        return
    if to_status == "PASSED":
        await _add(session, account)
    elif from_status == "PASSED":
        await session.execute(
            text("delete from core.challenge_pass_feed where account_id = :id"),
            {"id": account.id},
        )


async def _add(session: AsyncSession, account: TradingAccount) -> None:
    user = await session.get(User, account.user_id)
    name = display_name(user.first_name, user.last_name) if user is not None else ""
    if not name:
        return
    await session.execute(
        text(
            "insert into core.challenge_pass_feed (name, passed_at, account_id, mt4_login)"
            " values (:name, now(), :id, :login)"
            " on conflict (account_id) where account_id is not null do nothing"
        ),
        {"name": name, "id": account.id, "login": account.mt4_login},
    )
