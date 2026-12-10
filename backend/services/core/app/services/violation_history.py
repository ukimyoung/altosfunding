"""백오피스 트레이더 관리 > 규정 위반 이력 (챌린지 계좌 / 펀디드 계좌 탭).

표의 한 줄 = 위반 1건. 아래 출처를 한 목록으로 합쳐 감지 시각 최신순으로 보여 준다 (2026-12-10 사용자 결정).
새 테이블은 만들지 않고 원래 기록을 그대로 읽는다.

출처(source)            규정(rule_key)                          구분(kind)
RULE  자동 감지           MAX_DRAWDOWN                             VIOLATION (계좌 탈락·종료)
      core.rule_violations DAILY_LOSS (펀디드)                     HALT (그날만 정지)
                          CONSISTENCY 경고 (챌린지, 계좌당 1줄로 묶음) WARNING
EVALUATION 최종 판정      CONSISTENCY 최종 위반 (경고 줄과 합침)      VIOLATION
      core.challenge_evaluations PROFIT_TARGET·MIN_TRADING_DAYS 미달 SHORTFALL
                          MAX_DRAWDOWN (자동 감지 기록이 없을 때만)    VIOLATION
HEDGE 양방향 거래 위반 확정 HEDGE (core.hedge_reviews CONFIRMED)    VIOLATION
ADMIN 관리자 조치         FREEZE(비활성)·BAN(영구정지) (계좌 상태 이력)  ADMIN

최종 판정 = 대회가 끝난 뒤 종료 시각까지 본 판정 중 마지막 것 (challenge_evaluation.final_of_member와 같은 기준).
event_id: rv:<위반 id> | cs:<계좌 id> | ev:<판정 id>:<룰 키> | hd:<검토 id> | st:<상태 이력 id>
"""

import json
import uuid
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError

KST = ZoneInfo("Asia/Seoul")

TIERS = ("CHALLENGE", "FUNDED")
RULE_KEYS = (
    "MAX_DRAWDOWN", "DAILY_LOSS", "CONSISTENCY", "PROFIT_TARGET", "MIN_TRADING_DAYS", "HEDGE", "FREEZE", "BAN",
)
KINDS = ("VIOLATION", "HALT", "WARNING", "SHORTFALL", "ADMIN")
RESULTS = ("PENDING", "HOLD", "PASSED", "FAILED")

# 최종 판정: 대회 종료 뒤 종료 시각(관리자가 먼저 종료했으면 그 시각)까지 본 판정 중 마지막 것
_FINAL_EVAL = """
fe as (
  select distinct on (ev.account_id) ev.*
  from core.challenge_evaluations ev
  join core.challenges c on c.id = ev.challenge_id
  where c.status = 'CLOSED'
    and ev.period_end >= case when c.closed_at is not null and c.closed_at < c.end_at then c.closed_at else c.end_at end
  order by ev.account_id, ev.created_at desc, ev.id desc
),
fc as (
  select fe.id, fe.account_id, fe.created_at, fe.period_start, fe.period_end, fe.evaluated_by, chk
  from fe cross join lateral jsonb_array_elements(fe.checks) chk
),
cw as (
  select v.account_id, count(*) as days, min(v.trading_date) as date_from, max(v.trading_date) as date_to,
         max(v.detected_at) as last_at,
         (array_agg(v.observed_value order by v.trading_date desc))[1] as observed,
         (array_agg(v.limit_value order by v.trading_date desc))[1] as lim,
         (array_agg(v.detail order by v.trading_date desc))[1] as detail
  from core.rule_violations v
  where v.rule_key = 'CONSISTENCY' and v.status <> 'DISMISSED'
  group by v.account_id
),
cf as (
  select * from fc where fc.chk->>'key' = 'consistency'
),
cs_accounts as (
  select account_id from cw
  union
  select account_id from cf where (cf.chk->>'passed')::boolean = false
),
events as (
  -- 자동 감지 (Consistency 경고는 아래에서 계좌당 1줄로)
  select 'rv:' || v.id as event_id, 'RULE' as source, v.rule_key,
         case when v.rule_key = 'DAILY_LOSS' then 'HALT' else 'VIOLATION' end as kind,
         v.account_id, v.detected_at, v.trading_date as date_from, v.trading_date as date_to, 1 as days,
         v.observed_value as observed, v.limit_value as lim, v.detail, v.action, null::uuid as actor_id
  from core.rule_violations v
  where v.rule_key <> 'CONSISTENCY' and v.status <> 'DISMISSED'

  union all
  -- Consistency: 기간 중 경고 묶음 + 최종 판정 (최종 위반이면 VIOLATION)
  select 'cs:' || x.account_id, case when cf_failed then 'EVALUATION' else 'RULE' end, 'CONSISTENCY',
         case when cf_failed then 'VIOLATION' else 'WARNING' end,
         x.account_id, greatest(cw.last_at, case when cf_failed then cf.created_at end),
         cw.date_from, cw.date_to, coalesce(cw.days, 0),
         coalesce(case when cf_failed then (cf.chk->'values'->>'ratio')::numeric end, cw.observed),
         coalesce(case when cf_failed then (cf.chk->'values'->>'limit')::numeric end, cw.lim),
         coalesce(case when cf_failed then cf.chk->>'detail' end, cw.detail),
         case when cf_failed then 'FINAL_EVALUATION' else 'NONE' end,
         case when cf_failed then cf.evaluated_by end
  from cs_accounts x
  left join cw on cw.account_id = x.account_id
  left join cf on cf.account_id = x.account_id
  cross join lateral (select coalesce((cf.chk->>'passed')::boolean = false, false) as cf_failed) f

  union all
  -- 최종 판정 미달 (수익 목표·최소 거래일) + 자동 감지 기록이 없는 Max Drawdown
  select 'ev:' || fc.id || ':' || (fc.chk->>'key'), 'EVALUATION', upper(fc.chk->>'key'),
         case when fc.chk->>'key' = 'max_drawdown' then 'VIOLATION' else 'SHORTFALL' end,
         fc.account_id, fc.created_at, null, null, 0,
         case fc.chk->>'key'
           when 'profit_target' then (fc.chk->'values'->>'profit')::numeric
           when 'min_trading_days' then (fc.chk->'values'->>'days')::numeric
           else (fc.chk->'values'->>'equity')::numeric end,
         case fc.chk->>'key'
           when 'profit_target' then (fc.chk->'values'->>'target')::numeric
           when 'min_trading_days' then (fc.chk->'values'->>'required')::numeric
           else (fc.chk->'values'->>'floor')::numeric end,
         fc.chk->>'detail', 'FINAL_EVALUATION', fc.evaluated_by
  from fc
  where (fc.chk->>'passed')::boolean = false
    and (
      fc.chk->>'key' in ('profit_target', 'min_trading_days')
      or (fc.chk->>'key' = 'max_drawdown' and not exists (
        select 1 from core.rule_violations m
        where m.account_id = fc.account_id and m.rule_key = 'MAX_DRAWDOWN' and m.status <> 'DISMISSED'))
    )

  union all
  -- 양방향 거래 위반 확정
  select 'hd:' || r.id, 'HEDGE', 'HEDGE', 'VIOLATION', r.account_id, coalesce(r.decided_at, r.updated_at),
         null, null, 0, r.pairs_count, null, r.decision_reason, 'FAILED', r.decided_by
  from core.hedge_reviews r
  where r.status = 'CONFIRMED'

  union all
  -- 관리자 비활성·영구정지
  select 'st:' || h.id, 'ADMIN', h.action, 'ADMIN', h.account_id, h.created_at, null, null, 0, null, null,
         h.reason, h.to_status, h.changed_by
  from core.trading_account_status_history h
  where h.action in ('FREEZE', 'BAN')
),
dl as (
  select account_id, count(*) as cnt
  from core.rule_violations where rule_key = 'DAILY_LOSS' and status <> 'DISMISSED'
  group by account_id
)
"""

_ROWS = """
select e.*, a.tier, a.mt4_login, a.status as account_status, a.capital, a.trading_halted_until,
       a.challenge_id, a.product_id, a.user_id,
       u.uid as user_uid, u.email, nullif(trim(concat_ws(' ', u.first_name, u.last_name)), '') as user_name,
       p.name as product_name, c.name as challenge_name,
       sa.id as source_account_id, sa.mt4_login as source_mt4_login,
       coalesce(dl.cnt, 0) as daily_loss_count,
       case
         when a.tier <> 'CHALLENGE' then null
         when a.status in ('PASSED', 'FAILED') then a.status
         when fe.id is null then 'PENDING'
         when fe.result = 'PASSED' then 'HOLD'
         else fe.result
       end as final_result,
       actor.email as actor_email,
       nullif(trim(concat_ws(' ', actor.first_name, actor.last_name)), '') as actor_name
from events e
join core.trading_accounts a on a.id = e.account_id
join core.users u on u.id = a.user_id
join core.products p on p.id = a.product_id
left join core.challenges c on c.id = a.challenge_id
left join core.trading_accounts sa on sa.id = a.source_account_id
left join fe on fe.account_id = a.id
left join dl on dl.account_id = a.id
left join core.users actor on actor.id = e.actor_id
"""


def kst_range(date_from: date | None, date_to: date | None) -> tuple[datetime | None, datetime | None]:
    """KST 날짜(양 끝 포함) → UTC 시각 범위 [시작, 끝)."""
    start = datetime.combine(date_from, time(0), tzinfo=KST) if date_from else None
    end = datetime.combine(date_to + timedelta(days=1), time(0), tzinfo=KST) if date_to else None
    return start, end


def _upper_list(values: list[str] | None, allowed: tuple[str, ...], name: str) -> list[str]:
    out = [part.strip().upper() for value in values or [] for part in value.split(",") if part.strip()]
    bad = [v for v in out if allowed and v not in allowed]
    if bad:
        raise AppError(400, "invalid_filter", f"{name} 값이 올바르지 않습니다: {', '.join(bad)}")
    return out


def _where(f: dict) -> tuple[str, dict, list]:
    conds, params, expanding = ["true"], {}, []

    def add(cond: str, **kw):
        conds.append(cond)
        params.update(kw)

    if f.get("tier"):
        add("a.tier = :tier", tier=f["tier"])
    start, end = kst_range(f.get("date_from"), f.get("date_to"))
    if start:
        add("e.detected_at >= :start", start=start)
    if end:
        add("e.detected_at < :end", end=end)
    for key, column in (("rule_keys", "e.rule_key"), ("kinds", "e.kind"), ("account_statuses", "a.status")):
        if f.get(key):
            add(f"{column} in :{key}", **{key: f[key]})
            expanding.append(key)
    if f.get("results"):
        add("final_result in :results", results=f["results"])
        expanding.append("results")
    if f.get("product_id"):
        add("a.product_id = :product_id", product_id=f["product_id"])
    if f.get("challenge_id"):
        add("a.challenge_id = :challenge_id", challenge_id=f["challenge_id"])
    if f.get("account_id"):
        add("a.id = :account_id", account_id=f["account_id"])
    if f.get("event_id"):
        add("e.event_id = :event_id", event_id=f["event_id"])
    if f.get("halted_only"):
        add("a.trading_halted_until > now()")
    if f.get("min_daily_loss"):
        add("coalesce(dl.cnt, 0) >= :min_daily_loss", min_daily_loss=f["min_daily_loss"])
    if f.get("keyword"):
        add(
            "(cast(a.mt4_login as text) ilike :kw or u.email ilike :kw or u.uid ilike :kw"
            " or concat_ws(' ', u.first_name, u.last_name) ilike :kw or c.name ilike :kw)",
            kw=f"%{f['keyword'].strip()}%",
        )
    return " and ".join(conds), params, expanding


def _query(sql: str, params: dict, expanding: list):
    stmt = text(sql)
    if expanding:
        stmt = stmt.bindparams(*[bindparam(k, expanding=True) for k in expanding])
    return stmt.bindparams(**params) if params else stmt


async def _rows(session: AsyncSession, f: dict, *, order: str = "desc", page: int | None = None, size: int | None = None):
    where, params, expanding = _where(f)
    sql = f"with {_FINAL_EVAL} select * from ({_ROWS} where {_where_rows(where)}) r" + f" order by r.detected_at {order} nulls last, r.event_id {order}"
    if page is not None and size is not None:
        sql += " offset :offset limit :limit"
        params |= {"offset": (page - 1) * size, "limit": size}
    rows = (await session.execute(_query(sql, params, expanding))).mappings().all()
    return [dict(r) for r in rows]


def _where_rows(where: str) -> str:
    # final_result는 select 별칭이라 where에서 못 쓰므로 같은 식으로 바꾼다
    return where.replace(
        "final_result in :results",
        "(case when a.tier <> 'CHALLENGE' then null when a.status in ('PASSED', 'FAILED') then a.status"
        " when fe.id is null then 'PENDING' when fe.result = 'PASSED' then 'HOLD' else fe.result end) in :results",
    )


async def _count(session: AsyncSession, f: dict) -> int:
    where, params, expanding = _where(f)
    sql = f"with {_FINAL_EVAL} select count(*) from ({_ROWS} where {_where_rows(where)}) r"
    return int(await session.scalar(_query(sql, params, expanding)) or 0)


def _num(value) -> float | None:
    return None if value is None else float(value)


def item_out(row: dict) -> dict:
    return {
        "event_id": row["event_id"],
        "source": row["source"],
        "rule_key": row["rule_key"],
        "kind": row["kind"],
        "detected_at": row["detected_at"],
        "trading_date_from": row["date_from"],
        "trading_date_to": row["date_to"],
        "days": row["days"],
        "observed_value": _num(row["observed"]),
        "limit_value": _num(row["lim"]),
        "detail": row["detail"],
        "action": row["action"],
        "actor_email": row["actor_email"],
        "actor_name": row["actor_name"],
        "account_id": str(row["account_id"]),
        "tier": row["tier"],
        "mt4_login": row["mt4_login"],
        "account_status": row["account_status"],
        "capital": _num(row["capital"]),
        "trading_halted_until": row["trading_halted_until"],
        "daily_loss_count": row["daily_loss_count"],
        "final_result": row["final_result"],
        "product_id": row["product_id"],
        "product_name": row["product_name"],
        "challenge_id": row["challenge_id"],
        "challenge_name": row["challenge_name"],
        "source_account_id": str(row["source_account_id"]) if row["source_account_id"] else None,
        "source_mt4_login": row["source_mt4_login"],
        "user_id": str(row["user_id"]),
        "user_uid": row["user_uid"],
        "user_name": row["user_name"],
        "email": row["email"],
    }


def filters(
    *, tier: str | None = None, date_from: date | None = None, date_to: date | None = None,
    rule_keys: list[str] | None = None, kinds: list[str] | None = None, results: list[str] | None = None,
    account_statuses: list[str] | None = None, product_id: str | None = None, challenge_id: str | None = None,
    halted_only: bool = False, min_daily_loss: int | None = None, keyword: str | None = None,
) -> dict:
    if tier is not None and tier.upper() not in TIERS:
        raise AppError(400, "invalid_filter", "tier는 CHALLENGE 또는 FUNDED입니다.")
    if date_from and date_to and date_from > date_to:
        raise AppError(400, "invalid_filter", "시작일이 종료일보다 늦습니다.")
    return {
        "tier": tier.upper() if tier else None,
        "date_from": date_from,
        "date_to": date_to,
        "rule_keys": _upper_list(rule_keys, RULE_KEYS, "rule_key"),
        "kinds": _upper_list(kinds, KINDS, "kind"),
        "results": _upper_list(results, RESULTS, "result"),
        "account_statuses": _upper_list(account_statuses, (), "account_status"),
        "product_id": product_id or None,
        "challenge_id": challenge_id or None,
        "halted_only": halted_only,
        "min_daily_loss": min_daily_loss,
        "keyword": (keyword or "").strip() or None,
    }


async def list_events(session: AsyncSession, f: dict, page: int, size: int) -> tuple[list[dict], int]:
    total = await _count(session, f)
    rows = await _rows(session, f, page=page, size=size)
    return [item_out(r) for r in rows], total


# ── 요약 카드 ──────────────────────────────────────────────────────


async def summary(session: AsyncSession, date_from: date | None, date_to: date | None) -> dict:
    """두 탭의 요약 카드 숫자 (선택 기간 = 감지일 KST). '지금 정지 중'·'양방향 검토 대기'는 기간과 무관."""
    where, params, expanding = _where({"date_from": date_from, "date_to": date_to})
    sql = f"""
    with {_FINAL_EVAL}
    select a.tier,
      count(*) as total,
      count(distinct a.id) as accounts,
      count(distinct a.id) filter (where e.rule_key = 'MAX_DRAWDOWN') as max_drawdown_accounts,
      count(distinct a.id) filter (where e.rule_key = 'CONSISTENCY' and e.kind = 'WARNING' and a.status = 'ACTIVE')
        as consistency_warning_active,
      count(distinct a.id) filter (where e.rule_key = 'CONSISTENCY' and e.kind = 'VIOLATION') as consistency_failed,
      count(distinct a.id) filter (where e.rule_key = 'HEDGE') as hedge_confirmed,
      count(distinct a.id) filter (where e.rule_key = 'PROFIT_TARGET') as profit_target_shortfall,
      count(distinct a.id) filter (where e.rule_key = 'MIN_TRADING_DAYS') as min_trading_days_shortfall,
      count(*) filter (where e.rule_key = 'DAILY_LOSS') as daily_loss_events,
      count(distinct a.id) filter (where e.rule_key = 'DAILY_LOSS') as daily_loss_accounts,
      count(distinct a.id) filter (where e.kind = 'ADMIN') as admin_action_accounts
    from events e
    join core.trading_accounts a on a.id = e.account_id
    join core.users u on u.id = a.user_id
    left join core.challenges c on c.id = a.challenge_id
    left join fe on fe.account_id = a.id
    left join dl on dl.account_id = a.id
    where {where}
    group by a.tier
    """
    rows = {r["tier"]: dict(r) for r in (await session.execute(_query(sql, params, expanding))).mappings().all()}
    halted = int(await session.scalar(text(
        "select count(*) from core.trading_accounts where tier = 'FUNDED' and trading_halted_until > now()"
    )) or 0)
    hedge_open = int(await session.scalar(text(
        "select count(*) from core.hedge_reviews where status in ('OPEN', 'INFO_REQUESTED')"
    )) or 0)

    def pick(tier: str, keys: list[str]) -> dict:
        row = rows.get(tier, {})
        return {k: int(row.get(k) or 0) for k in keys}

    challenge = pick("CHALLENGE", [
        "total", "accounts", "max_drawdown_accounts", "consistency_warning_active", "consistency_failed",
        "hedge_confirmed", "profit_target_shortfall", "min_trading_days_shortfall", "admin_action_accounts",
    ])
    funded = pick("FUNDED", [
        "total", "accounts", "max_drawdown_accounts", "daily_loss_events", "daily_loss_accounts", "admin_action_accounts",
    ])
    challenge["hedge_reviews_open"] = hedge_open
    funded["halted_now"] = halted
    return {"date_from": date_from, "date_to": date_to, "challenge": challenge, "funded": funded}


# ── 상세 ──────────────────────────────────────────────────────────


def _parse_event_id(event_id: str) -> tuple[str, str]:
    prefix, _, rest = event_id.partition(":")
    if prefix not in ("rv", "cs", "ev", "hd", "st") or not rest:
        raise AppError(404, "violation_not_found", "위반 기록을 찾을 수 없습니다.")
    return prefix, rest


async def detail(session: AsyncSession, event_id: str) -> dict:
    prefix, rest = _parse_event_id(event_id)
    rows = await _rows(session, {"event_id": event_id})
    if not rows:
        raise AppError(404, "violation_not_found", "위반 기록을 찾을 수 없습니다.")
    row = rows[0]
    account_id = row["account_id"]
    out = item_out(row)

    timeline = [item_out(r) for r in await _rows(session, {"account_id": account_id}, order="asc")]
    history = (await session.execute(text("""
        select h.created_at, h.action, h.from_status, h.to_status, h.reason,
               u.email as actor_email, nullif(trim(concat_ws(' ', u.first_name, u.last_name)), '') as actor_name
        from core.trading_account_status_history h
        left join core.users u on u.id = h.changed_by
        where h.account_id = :aid
        order by h.created_at, h.id
    """).bindparams(aid=account_id))).mappings().all()

    out |= {
        "ruleset_snapshot": None, "daily_stat": None, "daily_warnings": [], "evaluation": None, "hedge_review": None,
        "timeline": timeline, "status_history": [dict(h) for h in history],
    }

    if prefix == "rv":
        v = (await session.execute(text(
            "select ruleset_snapshot, trading_date, mode, status from core.rule_violations where id = :id"
        ).bindparams(id=int(rest)))).mappings().first()
        if v is not None:
            out["ruleset_snapshot"] = _json(v["ruleset_snapshot"])
            out["daily_stat"] = await _daily_stat(session, account_id, v["trading_date"])
    if row["rule_key"] == "CONSISTENCY":
        warnings = (await session.execute(text("""
            select trading_date, detected_at, observed_value, limit_value, detail
            from core.rule_violations
            where account_id = :aid and rule_key = 'CONSISTENCY' and status <> 'DISMISSED'
            order by trading_date
        """).bindparams(aid=account_id))).mappings().all()
        out["daily_warnings"] = [
            {"trading_date": w["trading_date"], "detected_at": w["detected_at"], "observed_value": _num(w["observed_value"]),
             "limit_value": _num(w["limit_value"]), "detail": w["detail"]}
            for w in warnings
        ]
    if row["tier"] == "CHALLENGE":
        out["evaluation"] = await _final_evaluation(session, account_id)
    if prefix == "hd":
        r = (await session.execute(text("""
            select id, status, pairs_count, counterpart_accounts, same_user, same_ip, referral, decided_at, decision_reason
            from core.hedge_reviews where id = :id
        """).bindparams(id=uuid.UUID(rest)))).mappings().first()
        if r is not None:
            out["hedge_review"] = {**dict(r), "id": str(r["id"])}
    return out


def _json(value):
    return json.loads(value) if isinstance(value, str) else value


async def _daily_stat(session: AsyncSession, account_id, day) -> dict | None:
    s = (await session.execute(text("""
        select trading_date, start_balance, start_equity, close_balance, close_equity, day_pnl, low_equity, high_equity,
               fills_count, is_trading_day, dd_floor_before, dd_floor_after
        from core.account_daily_stats where account_id = :aid and trading_date = :day
    """).bindparams(aid=account_id, day=day))).mappings().first()
    if s is None:
        return None
    return {k: (_num(v) if k not in ("trading_date", "fills_count", "is_trading_day") else v) for k, v in s.items()}


async def _final_evaluation(session: AsyncSession, account_id) -> dict | None:
    from app.services import challenge_evaluation

    return await challenge_evaluation.final_out(session, account_id)
