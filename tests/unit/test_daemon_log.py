import re

from noisy_studio.listener.log import log


def test_a_log_line_starts_with_its_local_date_and_time(capsys):
    log("[mic] listening on system default")

    assert re.fullmatch(
        r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d \[mic\] listening on system default\n", capsys.readouterr().out,
    )
