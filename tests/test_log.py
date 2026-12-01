from httpd.log import escape_log


def test_escape_quotes_backslashes_and_control_characters():
    escaped = escape_log('quote"\\line\r\n\x01')
    assert escaped == 'quote\\"\\\\line\\x0d\\x0a\\x01'
    assert "\r" not in escaped and "\n" not in escaped
