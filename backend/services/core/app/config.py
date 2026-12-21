from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "local"  # local | sandbox | live
    database_url: str = ""
    # 테스트처럼 이벤트 루프가 자주 바뀌는 환경에서는 연결 풀을 쓰지 않는다.
    database_null_pool: bool = False
    # 프로세스 하나가 여는 DB 연결 수 = pool_size + max_overflow.
    # Supabase 풀러(session 모드, 5432)는 프로젝트 전체 동시 연결이 15개로 제한된다.
    # Core 5개 + Worker 5개 = 10개로 두어, 배포 중 새·옛 인스턴스가 잠시 겹쳐도 15개를 넘지 않게 한다.
    db_pool_size: int = 3
    db_max_overflow: int = 2
    # 연결이 모두 사용 중이면 이만큼 기다린 뒤 실패한다 (풀러 한도 초과로 바로 실패하는 대신).
    db_pool_timeout: float = 30
    redis_url: str = "redis://localhost:6379/0"

    # 이메일 인증코드 HMAC, JWT 서명 등에 쓰는 비밀 값. 배포 환경에서는 반드시 바꾼다.
    secret_key: str = "change-me-local-only"

    # 로그인 토큰. access token은 짧게 두고, 만료되면 프론트가 refresh 쿠키로 다시 받는다.
    jwt_access_expire_minutes: int = 30
    # 회원 로그인 유지(refresh token). 마지막 갱신 후 이 분 동안 갱신이 없으면 끝난다(유휴 만료).
    # 웹 화면 유휴 시간(60분) + access token 수명(30분). 2026-12-16 사용자 결정.
    member_refresh_idle_minutes: int = 90
    # 회원은 계속 사용 중이어도 처음 로그인 후 이 시간이 지나면 다시 로그인한다(최대 유지).
    member_session_max_hours: int = 24
    jwt_2fa_temp_expire_minutes: int = 10
    # refresh 쿠키. Render rewrite 덕분에 프론트와 API가 같은 도메인이라 lax로 충분하다.
    cookie_secure: bool = True
    cookie_samesite: str = "lax"

    # Google reCAPTCHA 서버 키. 비어 있으면 local/sandbox에서는 검증을 건너뛴다. live에서는 필수.
    recaptcha_secret_key: str = ""
    recaptcha_min_score: float = 0.5

    # 사용자 웹 주소. 비밀번호 재설정 메일의 링크에 쓴다.
    web_base_url: str = "http://localhost:5173"
    password_reset_ttl_minutes: int = 30
    password_reset_cooldown_seconds: int = 60

    # 2FA 코드를 연속으로 틀리면 잠시 잠근다.
    two_factor_max_failures: int = 5
    two_factor_lock_minutes: int = 15

    # Google 로그인 (OAuth 2.0 인가 코드 방식)
    google_client_id: str = ""
    google_client_secret: str = ""
    # Google 콘솔에 등록한 콜백 주소. 예: https://altosfunding-web-sandbox.onrender.com/api/v1/auth/google/callback
    google_redirect_uri: str = ""
    # 로그인 뒤 돌아갈 수 있는 사용자 웹 주소 (쉼표로 구분). web_base_url은 항상 허용된다.
    frontend_allowed_origins: str = ""

    # 외부 스케줄러가 내부 작업 API(/internal/jobs/...)를 부를 때 X-System-Api-Key 헤더로 보내는 값.
    # 비어 있으면 내부 작업 API를 막는다.
    system_api_key: str = ""

    # Background Worker (python -m app.worker)
    # 챌린지 회차·예약 메일을 확인하는 주기(초)
    worker_tick_seconds: float = 60
    # 작업 큐(core.jobs)를 확인하는 주기(초)
    worker_poll_seconds: float = 5
    # 한 번에 꺼내는 작업 수
    worker_job_batch_size: int = 10
    # RUNNING 작업이 이 시간(초)보다 오래 끝나지 않으면 Worker가 죽은 것으로 보고 다시 시도한다
    worker_job_lease_seconds: int = 600

    # Core의 공개 주소. 메일 본문 이미지 주소(/api/v1/files/{id})에 쓴다.
    # 비어 있으면 Render가 넣어 주는 RENDER_EXTERNAL_URL, 그것도 없으면 요청 주소를 쓴다.
    core_public_url: str = ""
    render_external_url: str = ""
    # 수동 발송 속도 (초당 통수). SES 계정 발송 한도(샌드박스 1, 기본 14)보다 낮게 둔다.
    manual_email_rate_per_second: float = 10.0

    # MT4 API (Tools For Brokers). 요청마다 X-API-KEY 헤더로 키를 보낸다.
    # demo: 챌린지·데모 계좌 서버(mexn-mt4-alto-demo), live: 펀디드·라이브 계좌 서버(mexn-mt4-alto)
    # 비어 있으면 계좌 발급 작업이 "설정되지 않음"으로 재시도하다가 환불된다.
    mt4_demo_base_url: str = ""
    mt4_demo_api_key: str = ""
    mt4_live_base_url: str = ""
    mt4_live_api_key: str = ""
    mt4_http_timeout_seconds: float = 20
    # 계좌 발급 메일·화면에 보여 주는 MT4 서버 이름
    mt4_demo_server_name: str = "MexnLimited-Demo"
    mt4_live_server_name: str = "MexnLimited-Live"
    # 거래 내역·잔고 수집 (Worker). 주기마다 거래 가능(ACTIVE) 계좌 전체를 동시에 조회한다.
    mt4_ingest_seconds: float = 60
    mt4_ingest_concurrency: int = 10
    # 1분 펀디드 수집은 잔고·평가금액·증거금이 지난번 거래 내역을 받은 뒤로 바뀐 계좌만 거래 내역(orders/all)을 받는다
    # (2026-12-17 사용자 결정). 바뀌지 않은 계좌는 일괄 잔고만 저장. 거래일 마감 뒤 첫 수집은 모든 계좌를 받는다. false면 전부 매분.
    mt4_ingest_changed_only: bool = True
    # demo 서버 호출 속도 제한 (2026-12-17 사용자 결정, 마감 직후 429 대책). 0이면 끔.
    # 대량 수집(마감 뒤 챌린지 거래 수집)만 이 속도를 지키고, 5초 감시·잠금·청산 같은 명령 호출은 기다리지 않고 먼저 나간다.
    mt4_demo_max_rps: float = 2
    # demo 서버가 429·응답 없음·503을 주면 대량 수집만 이만큼 쉬고, 다시 같은 시간 동안 절반 속도로 받는다 (0이면 쉬지 않음)
    mt4_demo_cooldown_seconds: float = 60
    # live(펀디드) 서버 대량 수집(1분 펀디드 거래 수집) 속도 제한·쉬기 (2026-12-17 사용자 결정, 펀디드 계좌 누적 대비). 0이면 끔.
    # demo와 같은 방식: 5초 평가금액 감시·잠금·청산·출금 차감 같은 호출은 절대 기다리지 않는다.
    mt4_live_max_rps: float = 5
    mt4_live_cooldown_seconds: float = 30
    # 마감 뒤 챌린지 거래 수집 동시 개수 (1분 펀디드 수집은 mt4_ingest_concurrency)
    mt4_challenge_ingest_concurrency: int = 3
    # 받아야 할 시점(마감·종료·청산 + 대기)에서 이만큼 지나도 못 받은 챌린지 계좌가 있으면 경고 로그·관리자 메일 (0이면 끔)
    mt4_challenge_ingest_warn_minutes: int = 45
    # 읽기 전용 잠금 호출이 429·응답 없음이면 이 간격으로 몇 번 더 시도한다 (작업 큐 재시도 30초보다 먼저)
    mt4_lock_retry_seconds: float = 5
    mt4_lock_retry_attempts: int = 3
    # 다음 조회는 마지막 청산 시각에서 이만큼 앞부터 다시 받는다 (늦게 기록된 청산·시간대 차이 대비).
    mt4_ingest_overlap_seconds: int = 3600
    # 잔고·평가금액 이력을 쌓는 최소 간격 (최근 값은 매 주기 계좌에 갱신)
    mt4_equity_snapshot_seconds: int = 300
    # 계좌가 ACTIVE를 벗어난 뒤(대회 종료 등) 이 시간 동안 더 수집해 마지막 청산 내역을 받는다.
    mt4_ingest_after_close_seconds: int = 1800
    # 챌린지 계좌 거래 내역 수집 (Worker, 2026-12-02 사용자 결정). 1분 수집(mt4_ingest_seconds)은 펀디드만 하고,
    # 챌린지는 거래일 마감·대회 종료·전량 청산이 끝난 뒤에만 MT4에서 받는다. 이 주기로 '받을 때가 됐는지'를 DB에서 확인한다 (0이면 끔).
    mt4_challenge_ingest_seconds: float = 60
    # 마감·종료·청산 뒤 이만큼 기다렸다가 받는다 (MT4에 청산 내역이 기록될 시간)
    mt4_challenge_ingest_delay_seconds: int = 60
    # 챌린지 잔고·평가금액은 5초 평가금액 감시가 이미 받는 일괄 조회 값을 이 간격으로 DB에 저장한다 (목록·Leaderboard용)
    mt4_challenge_equity_save_seconds: int = 60
    # 웹 Details를 열 때 MT4에서 새로 받는 간격. 이보다 최근에 받았으면 DB 값을 그대로 보여 준다 (연타 방지)
    mt4_refresh_min_seconds: int = 60
    # 백오피스 '새로 받기' 최소 간격
    mt4_admin_refresh_min_seconds: int = 10
    # MT4 서버 시각의 시간대. 조회 기간(dateFrom/dateTo)을 이 시간대로 보내고, 시간대 없는 응답 시각도 이 시간대로 읽는다.
    mt4_server_timezone: str = "Europe/Athens"
    # 전량 청산(mt4.close_all_and_lock) 재시도 (2026-12-11 사용자 결정). 장이 닫혀 청산이 안 되면 바로 읽기 전용을 걸고
    # 다음 장 시작(MT4 서버 시각)에 다시 시도한다. 그 뒤 RETRY_WINDOW 동안 RETRY_INTERVAL 간격, 그래도 안 되면 다음 장으로.
    mt4_market_open_time: str = "01:05"
    mt4_close_retry_interval_seconds: int = 300
    mt4_close_retry_window_seconds: int = 7200
    # 이 기간 안에 청산하지 못하면 작업을 FAILED로 끝내고 대시보드 '청산 실패 계좌'에 표시한다
    mt4_close_give_up_days: int = 5
    # 장 마감 전 챌린지 포지션 강제 청산 (Worker eod_flatten, 2026-12-21 사용자 결정). 기본 꺼짐 → Render 환경변수로 켠다.
    # 거래일 마감(MT4 서버 자정) 전에 ACTIVE 챌린지 계좌의 열린 포지션을 닫는다 (토·일 포함 매일, 잠그지 않음, 재시도 없음).
    # 시각은 MT4 서버 시각(MT4_SERVER_TIMEZONE). 금·지수가 21:59 UTC에 닫혀 겨울 기준 23:55:00~23:58:30 (06:55:00~06:58:30 KST).
    # 여름 시간(2027-03-28~) 전에 demo 서버 심볼 세션을 다시 확인한다.
    eod_flatten_enabled: bool = False
    eod_flatten_start: str = "23:55:00"
    eod_flatten_deadline: str = "23:58:30"
    # 청산 호출 속도 (초당·동시). 5초 감시·대회 종료 청산이 같은 demo 서버를 쓰므로 여유를 둔다.
    eod_flatten_max_rps: float = 1.5
    eod_flatten_concurrency: int = 2
    # 429·503·응답 없음이면 이 작업만 이만큼 쉬고 남은 계좌는 절반 속도로 보낸다 (그 계좌는 한 번 더 시도)
    eod_flatten_pause_seconds: float = 10
    # MT4 주문 comment. 이 comment이거나 계좌별 청산 호출 시각 ± EOD_FLATTEN_MATCH_SECONDS 안의 청산 체결은 거래일에서 뺀다.
    eod_flatten_comment: str = "End of Day Close"
    eod_flatten_match_seconds: int = 120
    # 놓친 계좌 정리 주기(초, 0이면 끔): FAILED·CLOSED인데 MT4 읽기 전용이 아닌 계좌에 전량 청산·잠금 작업을 다시 넣는다
    mt4_lock_reconcile_seconds: float = 300
    # MT4 연결 확인 (Worker, 2026-12-03 사용자 결정): 이 주기마다 demo·live 서버 시각 API를 한 번씩 부른다.
    mt4_check_seconds: float = 60
    # 연결 실패 알림 메일 받는 주소(쉼표로 구분). 비우면 보내지 않는다 (운영 Worker에만 설정, Sandbox는 같은 MT4 서버라 비움).
    mt4_alert_emails: str = ""
    # 장애가 이어지는 동안 '아직 장애' 메일을 다시 보내는 간격(분)
    mt4_alert_repeat_minutes: int = 60
    # 제휴사(10Power·xnsoft) 회원 조회 API. 비어 있으면 가져오기를 하지 않는다.
    # 'mock'이면 실제 호출 대신 개발용 가짜 회원(app.services.partner_mock)을 돌려준다 (live에서는 쓸 수 없음).
    partner_members_api_url: str = ""
    # 키 ID(X-Api-Key)와 서명 비밀값(HMAC-SHA256). staging·live 키가 따로 발급된다.
    partner_members_api_key: str = ""
    partner_members_api_secret: str = ""
    partner_members_http_timeout_seconds: float = 30
    # 변경분 자동 가져오기 주기(분). 0이면 자동 실행 끔 (백오피스 버튼은 동작). 명세 권장 10분~1시간.
    partner_sync_interval_minutes: int = 30
    # 한 번에 받을 건수 (명세 최대 1000)
    partner_sync_page_size: int = 1000
    # 분당 60회 제한이라 페이지 요청 사이를 이만큼 띄운다
    partner_sync_request_gap_seconds: float = 1.1
    # 트레이딩 룰 자동 검증 (Worker). 거래일 = 이 시간대의 날짜, 마감 = 그 날짜 다음 날 0시.
    risk_enabled: bool = True
    risk_seconds: float = 60
    # 평가금액만 따로 이 주기로 일괄 조회해 Max Drawdown·Daily Loss를 바로 판정한다 (0이면 끔)
    risk_equity_watch_seconds: float = 5
    # 5초 감시: live(펀디드) 일괄 조회가 연속 이 횟수만큼 실패하면 계좌별로 다시 받고 관리자에게 메일 (0이면 끔)
    risk_live_watch_fallback_after: int = 3
    # 계좌별 보완 조회는 5초마다 Max Drawdown·Daily Loss 한도에 가까운 순으로 이 개수까지만 (펀디드 계좌가 계속 늘어도 호출 수 고정)
    risk_live_watch_fallback_max: int = 20
    risk_trading_timezone: str = "Europe/Athens"
    # 마감 후 이만큼 기다렸다가 결산한다 (마감 직전 청산 내역이 수집될 시간)
    risk_close_grace_seconds: int = 300
    # 이보다 오래된 평가금액으로는 위반 판정을 하지 않는다 (수집 실패 계좌)
    risk_equity_max_age_seconds: int = 180
    # 대회 종료 후 이만큼 지나 자동 최종 판정을 기록한다 (종료 후 마지막 수집을 기다림)
    risk_final_delay_seconds: int = 600
    # 2단계 조치: Max Drawdown 위반 → 전량 청산·ReadOnly·FAILED, 펀디드 Daily Loss → 그날 청산·정지,
    # 대회 종료 → 전량 청산, 최종 판정 → 계좌 상태 PASSED/FAILED. false면 1단계처럼 기록만 한다.
    risk_enforce: bool = True
    # 계좌 간 양방향(반대 방향) 거래 점검 (Worker, 2026-12-04 사용자 결정). 대회가 끝나 기존 룰로 합격한 챌린지 계좌를
    # 같은 시기 다른 챌린지 계좌 거래와 비교해 짝을 기록한다. 결정은 관리자가 한다 (시스템이 상태를 바꾸지 않음). 0이면 끔.
    hedge_check_seconds: float = 60
    # 펀디드 출금 뉴스 거래 점검 (WAITING 처리 주기, 0=끔) · 거래 수집을 기다리는 최대 시간
    news_check_seconds: float = 60
    news_check_max_wait_seconds: float = 600
    # 펀디드 출금 양방(헤지) 거래 점검 (2026-12-14, WAITING 처리 주기, 0=끔) · 신청 계좌·다른 펀디드 계좌 거래 수집을 기다리는 최대 시간.
    # 짝 기준은 챌린지 점검과 같은 hedge_open_window_seconds 등을 쓴다. 비교 상대는 다른 펀디드 계좌만.
    payout_hedge_check_seconds: float = 60
    payout_hedge_check_max_wait_seconds: float = 600
    # 긴급 점검 공개 상태(GET /service-status)를 Core 메모리에 담아 두는 시간(초). 회원 수와 상관없이 DB는 이 간격에 한 번만 읽는다.
    # 구매·입금·출금 차단 검사는 이 값과 상관없이 매번 DB를 읽는다 (2026-12-09 사용자 결정).
    service_status_cache_seconds: float = 10
    # 백오피스 역할별 권한(RBAC, 2026-12-06 사용자 결정). shadow = 권한이 없어도 막지 않고 감사 로그에 '막았을 요청'으로만
    # 남긴다 (1~4단계). enforce = 권한이 없으면 403 permission_denied. 5단계(2026-12-06 사용자 승인)부터 기본 enforce.
    # 문제가 생기면 재배포 없이 Render 환경변수 RBAC_MODE=shadow로 되돌릴 수 있다.
    rbac_mode: str = "enforce"
    # 관리자 감사 로그: 이 개월 수가 지난 행은 Worker가 보관 표(admin_audit_logs_archive)로 옮긴다 (삭제 안 함,
    # 2026-12-06 사용자 결정 3개월). 확인 주기(초), 0이면 끔.
    audit_log_online_months: int = 3
    audit_archive_seconds: float = 3600
    # RBAC 4단계 보안 강화 (2026-12-06 사용자 결정, 제안서 질문 5~8·10).
    # 관리자 2FA 필수: 켜면 2FA를 안 켠 관리자는 2FA 설정 외 관리자 API가 모두 403 admin_2fa_required.
    # 기존 관리자가 먼저 2FA를 설정할 수 있도록 RBAC_MODE와 따로 Render 환경변수로 켠다.
    admin_2fa_required: bool = False
    # 재인증(OTP 다시 입력): 역할·권한 변경, 관리자 지정·해제, 입출금·펀디드 출금 승인 때 필요. 한 번 하면 이 분 동안 유효.
    admin_reauth_required: bool = True
    admin_reauth_minutes: int = 5
    # 관리자 로그인 유지 시간(refresh token). 로그인 시각부터 고정(갱신해도 늘지 않음).
    admin_refresh_expire_hours: int = 12
    # 관리자 계정은 백오피스(X-Client-App: backoffice)에서만 로그인 (웹 회원 사이트 로그인 금지)
    admin_web_login_blocked: bool = True
    # 백오피스 접속 IP 허용 목록 (쉼표로 구분한 IP 또는 CIDR, 예 "203.0.113.7,10.0.0.0/8"). 비우면 끔(기본).
    admin_ip_allowlist: str = ""
    # 짝 기준: 진입 시각 차이(초). 가산점: 청산 시각 차이(초), 손익 크기 비율(작은 쪽 ÷ 큰 쪽) 이상
    hedge_open_window_seconds: float = 5
    hedge_close_window_seconds: float = 5
    hedge_pnl_match_ratio: float = 0.8
    # 원화(KRW) 입금 기준 환율 수집 (Worker, 2026-12-05 사용자 결정: 업비트 USDT/KRW 자동 + 관리자 수동 덮어쓰기). 0이면 끔.
    # 2026-12-05 사용자 결정: 1분 → 30분 (환율이 자주 바뀌지 않음). 백오피스 '업비트 환율 지금 받기'는 그대로 즉시 받는다.
    fx_rate_seconds: float = 1800
    # 받기에 실패하면 다음 주기(30분)까지 기다리지 않고 이 간격으로 다시 시도한다
    fx_rate_retry_seconds: float = 60
    # 자동 환율이 이보다 오래되면 '오래된 환율'로 보고 원화 견적을 막는다 (주기 30분 + 여유 10분)
    fx_rate_stale_seconds: int = 2400
    # 이보다 오래된 환율 이력은 지운다 (일)
    fx_rate_retention_days: int = 30
    upbit_api_url: str = "https://api.upbit.com"
    fx_rate_http_timeout_seconds: float = 10

    # Sumsub KYC. 비어 있으면 본인 인증 시작(토큰 발급)과 웹훅을 막는다. 상태 조회는 된다.
    sumsub_app_token: str = ""
    sumsub_secret_key: str = ""
    sumsub_webhook_secret: str = ""
    sumsub_base_url: str = "https://api.sumsub.com"
    sumsub_level_name: str = "id-and-liveness"

    # 메일 발송 방식: console(로그로만 출력) | ses(AWS SES로 실제 발송)
    email_backend: str = "console"
    # AWS SES. 키는 SES 발송 권한(ses:SendEmail)만 있는 IAM 사용자 것을 쓴다.
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    aws_region: str = "ap-southeast-1"
    # SES에서 인증(verify)된 발신 주소 또는 도메인의 주소. 예: noreply@altosfunding.com
    email_from_address: str = ""
    email_from_name: str = "Altos Funding"
    # 발송 추적용 SES Configuration Set 이름 (없으면 비워 둔다)
    ses_configuration_set: str = ""
    # 메일 하단에 안내하는 고객센터 주소
    email_support_address: str = "support@altosfunding.com"

    # 이메일 인증코드 정책
    email_code_ttl_minutes: int = 30
    email_code_resend_cooldown_seconds: int = 60
    # 출금 신청 인증코드는 짧게 둔다 (출금 화면의 재전송 대기 60초와 같게). 메일 문구는 분 단위(올림)로 보인다.
    withdraw_code_ttl_seconds: int = 60
    email_code_max_attempts: int = 5
    # 인증을 마친 뒤 이 시간 안에 가입을 끝내야 한다.
    signup_verification_valid_minutes: int = 30
    # 가입(이메일·Google) 때 추천 코드를 반드시 받는다. 테스트에서만 끈다.
    signup_referral_required: bool = True

    @field_validator("database_url")
    @classmethod
    def _use_asyncpg_driver(cls, value: str) -> str:
        # Supabase 대시보드의 연결 문자열(postgresql://...)을 그대로 넣어도 되게 한다.
        for prefix in ("postgresql://", "postgres://"):
            if value.startswith(prefix):
                return "postgresql+asyncpg://" + value[len(prefix):]
        return value

    @property
    def allowed_frontend_origins(self) -> set[str]:
        origins = {o.strip().rstrip("/") for o in self.frontend_allowed_origins.split(",") if o.strip()}
        origins.add(self.web_base_url.rstrip("/"))
        return origins

    @property
    def is_live(self) -> bool:
        return self.app_env == "live"


settings = Settings()
