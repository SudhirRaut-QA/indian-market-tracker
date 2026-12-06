"""
Security helpers
================
* SSL_VERIFY        - TLS certificate verification is ON by default. It used to be
                      disabled (verify=False) on 12 calls, which allows
                      man-in-the-middle tampering of market data. Behind a
                      TLS-inspecting corporate proxy set TRACKER_INSECURE_SSL=1
                      (opt-in, logged loudly) instead of editing code.
* RedactingFilter   - masks Telegram bot tokens / API keys / private keys that can
                      appear in exception text (requests puts the full URL, which
                      contains the bot token, into error messages) before they hit
                      the console or the public GitHub Actions log.
* install_log_redaction() - attaches the filter to every root log handler.
* sanitize_cell     - spreadsheet formula-injection guard. Scraped text (corporate
                      announcements etc.) starting with = + - @ would otherwise be
                      stored as a live formula by openpyxl and executed when the
                      workbook is opened.
"""
import logging
import os
import re

_TRUE = ("1", "true", "yes", "on")

INSECURE_SSL = os.getenv("TRACKER_INSECURE_SSL", "").strip().lower() in _TRUE
SSL_VERIFY = not INSECURE_SSL

if INSECURE_SSL:
    logging.getLogger(__name__).warning(
        "TRACKER_INSECURE_SSL is set - TLS certificate verification is DISABLED. "
        "Use only behind a trusted TLS-inspecting proxy."
    )

_PATTERNS = [
    (re.compile(r"bot\d{6,}:[A-Za-z0-9_\-]{20,}"), "bot<REDACTED>"),                    # Telegram token in URL
    (re.compile(r"\b\d{8,}:[A-Za-z0-9_\-]{30,}\b"), "<REDACTED_TOKEN>"),               # bare Telegram token
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)", re.S),
     "<REDACTED_PRIVATE_KEY>"),
    (re.compile(r'("private_key(?:_id)?"\s*:\s*")[^"]+(")'), r"\1<REDACTED>\2"),
    (re.compile(r"(?i)\b(api[_-]?key|access[_-]?token|secret|password)\b(\s*[=:]\s*)[^\s,;&\"']+"),
     r"\1\2<REDACTED>"),
]


def redact(text: str) -> str:
    for pat, repl in _PATTERNS:
        text = pat.sub(repl, text)
    return text


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
            red = redact(msg)
            if red != msg:
                record.msg, record.args = red, ()
            if record.exc_info and record.exc_info[1] is not None:
                # render + redact the traceback text too
                import traceback
                record.exc_text = redact("".join(traceback.format_exception(*record.exc_info)))
        except Exception:
            pass
        return True


def install_log_redaction() -> None:
    f = RedactingFilter()
    root = logging.getLogger()
    for h in root.handlers:
        h.addFilter(f)


_PLAIN_NUMBER = re.compile(r"^[+-]?\s?[\d.,]+\s?%?$")
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def sanitize_cell(value):
    """Return value safe to write into a spreadsheet cell (str only is touched)."""
    if isinstance(value, str) and value.startswith(_FORMULA_START):
        if _PLAIN_NUMBER.match(value):      # "-0.74%", "+1,234.5" are harmless text
            return value
        return "'" + value                  # neutralise =cmd|..., @SUM(..), +cmd, -cmd
    return value
