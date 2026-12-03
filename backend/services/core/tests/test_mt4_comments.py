from app.jobs.mt4 import close_comment


def test_close_comment_texts():
    assert close_comment("max drawdown") == "Max Drawdown Violation"
    assert close_comment("daily loss") == "Daily Loss Limit Violation"
    assert close_comment("challenge closed") == "Challenge Closed"
    assert close_comment("challenge cancelled") == "Challenge Cancelled"
    assert close_comment(None) == "Rule Violation"
