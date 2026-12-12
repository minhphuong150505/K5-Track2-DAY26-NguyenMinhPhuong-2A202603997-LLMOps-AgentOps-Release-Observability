"""Tests cho Bonus B1: StickyRouter (canary giữ nguyên bundle theo session)."""

from lab.canary import StickyRouter


def _find_session_in_bucket_range(router: StickyRouter, low: int, high: int, prefix: str = "sess") -> str:
    """Tìm một session_id có bucket nằm trong [low, high)."""
    for i in range(10000):
        sid = f"{prefix}-{i}"
        if low <= router.bucket(sid) < high:
            return sid
    raise AssertionError(f"Không tìm thấy session trong khoảng bucket [{low}, {high})")


def test_sticky_assignment_survives_ramp_up_and_ramp_down():
    """Tăng tỉ lệ 5% -> 25% -> 50% -> 100% không làm session đang ở stable nhảy sang canary,
    và giảm tỉ lệ 50% -> 5% -> 0% không làm session đang ở canary nhảy sang stable.
    Test này sẽ FAIL nếu assign() đánh giá lại theo canary_percent ở mỗi lượt.
    """
    router = StickyRouter(salt="test-ramp")

    # Session mở khi canary = 5%, có bucket trong [10, 20) -> phải vào stable
    stable_sess = _find_session_in_bucket_range(router, 10, 20, prefix="stable")
    router.set_percent(5)
    assert router.assign(stable_sess) == "stable"

    # Tăng canary lên 25%, 50%, 100%: bucket 10..19 < canary_percent, nhưng session đã gán vẫn phải ở stable
    for pct in (25, 50, 100):
        router.set_percent(pct)
        assert router.assign(stable_sess) == "stable"

    # Session mở khi canary = 50%, có bucket trong [25, 45) -> phải vào canary
    canary_sess = _find_session_in_bucket_range(router, 25, 45, prefix="canary")
    router.set_percent(50)
    assert router.assign(canary_sess) == "canary"

    # Giảm canary xuống 5% rồi 0%: session đang mở vẫn phải ở canary
    for pct in (5, 0):
        router.set_percent(pct)
        assert router.assign(canary_sess) == "canary"


def test_abort_drains_canary_sessions_in_order_and_routes_new_to_stable():
    """Khi abort():
    - Trả về danh sách session đang ở canary được sắp xếp tăng dần.
    - Đánh dấu aborted=True và canary_percent=0.
    - Session canary đang mở vẫn sticky cho tới khi end_session().
    - Mọi session mới (kể cả bucket=0 hoặc sau set_percent) đều đi stable.
    """
    router = StickyRouter(salt="test-abort")
    router.set_percent(50)

    c1 = _find_session_in_bucket_range(router, 0, 50, prefix="z-ticket")
    c2 = _find_session_in_bucket_range(router, 0, 50, prefix="a-ticket")
    s1 = _find_session_in_bucket_range(router, 50, 100, prefix="m-ticket")

    assert router.assign(c1) == "canary"
    assert router.assign(c2) == "canary"
    assert router.assign(s1) == "stable"

    to_drain = router.abort()
    assert router.aborted is True
    assert router.canary_percent == 0
    assert to_drain == sorted([c1, c2])

    # Session cũ vẫn giữ nguyên cohort sau abort để drain có kiểm soát
    assert router.assign(c1) == "canary"
    assert router.assign(c2) == "canary"
    assert router.assign(s1) == "stable"

    # Session mới phải đi stable dù bucket nhỏ hay set_percent lại
    new_low_bucket = _find_session_in_bucket_range(router, 0, 5, prefix="new")
    assert router.assign(new_low_bucket) == "stable"
    router.set_percent(100)
    another_new = _find_session_in_bucket_range(router, 0, 5, prefix="new2")
    assert router.assign(another_new) == "stable"

    # Đóng session canary -> nếu mở lại sau abort thì đi stable
    router.end_session(c1)
    assert router.assign(c1) == "stable"


def test_end_session_releases_assignment_for_future_reassignment():
    """Khi ticket đóng (end_session), session_id đó không còn bị dính cohort cũ nếu mở lại."""
    router = StickyRouter(salt="test-end")
    sess = _find_session_in_bucket_range(router, 10, 20, prefix="reuse")

    router.set_percent(5)
    assert router.assign(sess) == "stable"

    router.end_session(sess)
    router.set_percent(50)
    assert router.assign(sess) == "canary"
