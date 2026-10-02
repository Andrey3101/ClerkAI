from decimal import Decimal

from app.services.npd_limit import (
    NPD_THRESHOLDS,
    build_notice,
    pick_threshold,
    reached_thresholds,
    threshold_amount,
)

D = Decimal


def test_threshold_amounts():
    assert NPD_THRESHOLDS == (80, 100)
    assert threshold_amount(80) == D("1920000")
    assert threshold_amount(100) == D("2400000")


def test_below_80_percent():
    assert reached_thresholds(D("0")) == []
    assert reached_thresholds(D("1919999.99")) == []


def test_exactly_80_percent():
    assert reached_thresholds(D("1920000.00")) == [80]


def test_between_80_and_100():
    assert reached_thresholds(D("2399999.99")) == [80]


def test_exactly_and_above_limit():
    assert reached_thresholds(D("2400000")) == [80, 100]
    assert reached_thresholds(D("5000000")) == [80, 100]


def test_custom_limit():
    assert reached_thresholds(D("80"), limit=D("100")) == [80]


def test_pick_threshold_notifies_highest_new_only():
    assert pick_threshold([]) is None
    assert pick_threshold([80]) == 80
    # один крупный доход перешагнул оба порога — одно уведомление о 100%
    assert pick_threshold([80, 100]) == 100
    # 80% уже было отправлено ранее
    assert pick_threshold([100]) == 100


def test_notice_80():
    notice = build_notice(80, 2026, D("1950000"))
    assert notice.threshold == 80
    assert "80%" in notice.title
    assert "2026" in notice.message
    assert "1 950 000,00 ₽" in notice.message
    assert "81%" in notice.message  # 1 950 000 / 2 400 000 = 81.25% → 81


def test_notice_100():
    notice = build_notice(100, 2026, D("2500000"))
    assert notice.threshold == 100
    assert "лимит" in notice.title.lower()
    assert "2 500 000,00 ₽" in notice.message
    assert "2 400 000,00 ₽" in notice.message
