import pytest

from muraqib.ledger import Ledger


def _filled(n=5):
    led = Ledger()
    for i in range(n):
        led.append("event", {"i": i})
    return led


def test_intact_chain():
    assert _filled().verify_chain() is None


def test_empty_chain():
    assert Ledger().verify_chain() is None


@pytest.mark.parametrize("seq", [1, 3, 5])  # first, middle, last
def test_tamper_detected_at_exact_row(seq):
    led = _filled()
    led._tamper(seq, '{"i":999}')
    assert led.verify_chain() == seq


def test_deleted_row_detected():
    led = _filled()
    led._db.execute("DELETE FROM entries WHERE seq=3")
    led._db.commit()
    assert led.verify_chain() == 4


def test_no_update_or_delete_api():
    public = {m for m in dir(Ledger) if not m.startswith("_")}
    assert public == {"append", "entries", "verify_chain"}
