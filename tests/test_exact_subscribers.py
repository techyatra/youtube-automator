from engine.channel_snapshot import exact_subscribers, rounding_step


def test_rounding_step():
    assert rounding_step(None) == 1
    assert rounding_step(999) == 1
    assert rounding_step(3820) == 10
    assert rounding_step(12300) == 100
    assert rounding_step(1230000) == 10000


def test_exact_inside_range():
    assert exact_subscribers(3820, 3828) == 3828
    assert exact_subscribers(3820, 3820) == 3820


def test_exact_outside_range_falls_back():
    assert exact_subscribers(3820, 3815) is None  # Analytics behind
    assert exact_subscribers(3820, 3901) is None  # old spam removals never counted as lost
    assert exact_subscribers(3820, None) is None


def test_small_channel_is_already_exact():
    assert exact_subscribers(640, 600) == 640
