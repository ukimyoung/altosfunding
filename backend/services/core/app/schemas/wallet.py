from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class DepositCreate(BaseModel):
    amount: Decimal = Field(gt=0)
    tx_hash: str = Field(max_length=200)
    network: str | None = Field(default=None, max_length=50)
    # 회원 화면에 보인 입금 주소 (없으면 지금 등록된 주소를 남긴다)
    deposit_address: str | None = Field(default=None, max_length=200)


class DepositCreated(BaseModel):
    ok: bool = True
    request_id: int
    amount: float
    tx_hash: str
    network: str | None
    status: str


class WithdrawCreate(BaseModel):
    amount: Decimal = Field(gt=0)
    network: str = Field(max_length=50)
    wallet_address: str = Field(max_length=200)
    verification_code: str | None = Field(default=None, max_length=20)
    totp_code: str | None = Field(default=None, max_length=20)


class WithdrawCreated(BaseModel):
    ok: bool = True
    request_id: int
    amount: float
    fee: float
    network: str
    wallet_address: str
    status: str


class WalletOut(BaseModel):
    id: int
    wallet_type: str
    blockchain_address: str | None = None
    network: str | None = None
    balance_usdt: float
    is_active: bool


class MyAssetOut(BaseModel):
    total_asset: float
    total_live_balance: float = 0
    # Live 계좌는 지원하지 않아 항상 빈 목록 (기존 응답 형태 유지)
    live_accounts: list[dict] = []


class NetworkItem(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    desc: str = Field(default="", max_length=100)
    fee: float = Field(default=0, ge=0)
    is_active: bool = True
    # USDT 입금 주소 (백오피스 '암호화폐 입출금 설정'). 없으면 웹 입금 목록에서 빠진다.
    deposit_address: str | None = Field(default=None, max_length=200)


class CryptoNetworksUpdate(BaseModel):
    networks: list[NetworkItem] = Field(max_length=50)
    # 입금 주소를 추가·수정·삭제하면 필수
    reason: str | None = Field(default=None, max_length=500)


class CryptoNetworkChange(BaseModel):
    network: str
    # ADDED | REMOVED | DEPOSIT_ADDRESS | FEE | DESC | ACTIVE
    field: str
    old: str | float | bool | None = None
    new: str | float | bool | None = None


class CryptoNetworksHistoryItem(BaseModel):
    id: int
    changes: list[CryptoNetworkChange]
    reason: str | None
    admin_email: str | None
    changed_at: datetime


class CryptoNetworksHistoryPage(BaseModel):
    items: list[CryptoNetworksHistoryItem]
    total: int
    page: int
    size: int
    pages: int


class ProfitSplitOut(BaseModel):
    trader_pct: float
    company_pct: float


class ProfitSplitUpdate(BaseModel):
    trader_pct: float = Field(ge=50, le=100)


class PayoutRulesOut(BaseModel):
    min_payout_amount: float


class PayoutRulesUpdate(BaseModel):
    min_payout_amount: float = Field(ge=0, le=1_000_000)


class ProfitSplitHistoryItem(BaseModel):
    id: int
    old_pct: float | None
    new_pct: float
    admin_email: str | None
    changed_at: datetime


class ProfitSplitHistoryPage(BaseModel):
    items: list[ProfitSplitHistoryItem]
    total: int
    page: int
    size: int
    pages: int


class DepositApproveBody(BaseModel):
    """원화(KRW) 입금 승인 때만 쓴다. USDT 입금은 본문 없이 승인."""

    received_krw: int | None = Field(default=None, gt=0, description="실제 통장에 들어온 원화")
    received_at: datetime | None = Field(default=None, description="통장 입금 시각 (비우면 지금)")


class DepositRejectBody(BaseModel):
    reason: str = Field(max_length=500, description="반려 사유(한국어)")
    reason_en: str | None = Field(default=None, max_length=500, description="반려 사유(영어). 비면 회원에게 한국어를 보여 준다")


class WithdrawalApproveBody(BaseModel):
    """USDT 출금은 tx_hash 필수. 원화(KRW) 출금은 tx_hash 없이 은행 송금 시각(sent_at)·메모."""

    tx_hash: str | None = Field(default=None, max_length=200)
    sent_at: datetime | None = Field(default=None, description="원화 출금: 은행에서 송금한 시각 (비우면 지금)")
    memo: str | None = Field(default=None, max_length=500, description="원화 출금: 관리자 메모 (은행 거래 번호 등)")


class WithdrawalRejectBody(BaseModel):
    note: str = Field(max_length=500, description="반려 사유(한국어)")
    note_en: str | None = Field(default=None, max_length=500, description="반려 사유(영어). 비면 회원에게 한국어를 보여 준다")


class RequestProcessed(BaseModel):
    ok: bool = True
    id: int
    status: Literal["APPROVED", "REJECTED"]
    amount: float
    fee: float = 0
    tx_hash: str | None = None
    reject_reason: str | None = None
