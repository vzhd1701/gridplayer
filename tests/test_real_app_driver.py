"""What a scenario's checks and waits say, asked of a Driver with no app: only
time goes by."""

import time

import pytest

from tests.real_app.driver import Driver


class _NoApp:
    _context = None
    app = None


@pytest.fixture
def driver(tmp_path, monkeypatch):
    made = Driver(None, _NoApp(), None, tmp_path)
    monkeypatch.setattr(made, "pump", lambda _seconds=0.05: time.sleep(0.001))
    return made


def _true_from(ask: int):
    """A question true from that time it is asked on."""

    asked = []

    def question():
        asked.append(None)
        return len(asked) >= ask

    return question


class TestWaitUntil:
    def test_passes_once_it_is_so(self, driver):
        assert driver.wait_until(_true_from(3), "it is")
        assert not driver.failures

    def test_an_error_in_asking_counts_as_not_yet(self, driver):
        answers = iter([ZeroDivisionError, True])

        def question():
            answer = next(answers)
            if answer is not True:
                raise answer
            return True

        assert driver.wait_until(question, "it is")

    def test_giving_up_tells_the_error_asking_raised(self, driver):
        driver.wait_until(lambda: [].no_such, "it is", timeout=0.01)

        (failure,) = driver.failures
        assert failure.startswith("gave up after 0.01s waiting until it is (")
        assert "AttributeError: 'list' object has no attribute 'no_such'" in failure

    def test_giving_up_tells_no_error_that_is_past(self, driver):
        answers = iter([ZeroDivisionError])

        def question():
            for error in answers:
                raise error
            return False

        driver.wait_until(question, "it is", timeout=0.01)

        assert driver.failures == ["gave up after 0.01s waiting until it is"]


class TestCheckSoon:
    def test_passes_once_it_is_so(self, driver):
        assert driver.check_soon("it is", _true_from(3))
        assert not driver.failures

    def test_is_told_as_a_check(self, driver):
        driver.check_soon("it is", lambda: True)

        assert driver.steps[-1]["step"] == "check it is"
        assert driver.steps[-1]["ok"] is True

    def test_fails_where_it_never_is(self, driver):
        assert not driver.check_soon("it is", lambda: False, timeout=0.01)
        assert driver.failures == ["it is"]

    def test_tells_the_detail_as_it_is_by_the_end(self, driver):
        seen = []

        def question():
            seen.append("asked")
            return False

        driver.check_soon("it is", question, lambda: len(seen), timeout=0.01)

        assert driver.failures == [f"it is: {len(seen)}"]

    def test_tells_the_error_asking_raised(self, driver):
        driver.check_soon("it is", lambda: 1 / 0, timeout=0.01)

        assert "ZeroDivisionError" in driver.failures[0]

    def test_asks_once_more_after_the_app_stood_still(self, driver, monkeypatch):
        monkeypatch.setattr(driver, "pump", lambda _seconds: time.sleep(0.05))

        assert driver.check_soon("it is", _true_from(2), timeout=0.01)


class TestStays:
    def test_passes_after_so_long(self, driver):
        started = time.monotonic()

        assert driver.stays("it is", lambda: True, 0.03)

        assert time.monotonic() - started >= 0.03
        assert not driver.failures

    def test_fails_where_it_is_not_so_for_a_moment(self, driver):
        answers = iter([True, False])

        assert not driver.stays("it is", lambda: next(answers, True), 0.5, "why")
        assert driver.failures == ["it is: why"]

    def test_an_error_in_asking_fails_it(self, driver):
        assert not driver.stays("it is", lambda: abs(None) < 1, 0.5)
        assert "TypeError" in driver.failures[0]
