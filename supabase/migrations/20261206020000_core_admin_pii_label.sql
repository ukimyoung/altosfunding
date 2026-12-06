-- 회원 개인정보 권한 이름을 실제 가림 범위(이메일·전화·주소)에 맞춘다 (2026-12-06 사용자 요청).
-- 지갑 주소·출금 계좌는 송금 처리에 필요해 가리지 않는다.
update core.admin_permissions
   set label = '회원 개인정보 보기(이메일·전화·주소) 조회'
 where key = 'member_pii.view';
