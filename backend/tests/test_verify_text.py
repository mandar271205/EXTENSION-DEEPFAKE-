from models.text_model import HARD_SIGNALS


def test_hard_signals_include_otp():
    assert "send your otp" in HARD_SIGNALS
