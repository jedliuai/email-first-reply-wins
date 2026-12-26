"""IMAP polling by UID, SMTP sending, and IMAP APPEND to the sent folder."""
from __future__ import annotations

import base64
import imaplib
import re
import smtplib
import ssl
import time
from dataclasses import dataclass
from email.message import EmailMessage

TRANSIENT_ERRORS = (TimeoutError, ConnectionError, ssl.SSLError, imaplib.IMAP4.abort, OSError)


class TransientMailError(RuntimeError):
    pass


class MailAuthError(RuntimeError):
    """Wrong account or password; retrying quickly could lock the mailbox."""


def imap_utf7_encode(folder: str) -> str:
    """Encode a mailbox name with IMAP modified UTF-7 (e.g. 垃圾邮件 -> &V4NXPpCuTvY-)."""
    result: list[str] = []
    buf: list[str] = []

    def flush() -> None:
        if buf:
            raw = "".join(buf).encode("utf-16-be")
            result.append("&" + base64.b64encode(raw).decode("ascii").rstrip("=").replace("/", ",") + "-")
            buf.clear()

    for ch in folder:
        if ch == "&":
            flush()
            result.append("&-")
        elif 0x20 <= ord(ch) <= 0x7E:
            flush()
            result.append(ch)
        else:
            buf.append(ch)
    flush()
    return "".join(result)


def imap_utf7_decode(name: str) -> str:
    def repl(m: re.Match) -> str:
        token = m.group(1)
        if token == "":
            return "&"
        b64 = token.replace(",", "/")
        b64 += "=" * (-len(b64) % 4)
        return base64.b64decode(b64).decode("utf-16-be")

    return re.sub(r"&([^-]*)-", repl, name)


_LIST_RE = re.compile(r'\((?P<flags>[^)]*)\)\s+(?P<delim>"[^"]*"|NIL)\s+(?P<name>.+)$')


@dataclass
class FetchResult:
    uidvalidity: int
    baseline_uid: int  # highest UID that exists right now
    messages: list[tuple[int, bytes]]


class MailClient:
    def __init__(self, cfg: dict):
        self.cfg = cfg

    # ------------------------------------------------------------------ IMAP
    def _imap(self) -> imaplib.IMAP4_SSL:
        conn = imaplib.IMAP4_SSL(self.cfg["imap_host"], int(self.cfg["imap_port"]), timeout=int(self.cfg.get("imap_timeout_seconds") or 30))
        conn.login(self.cfg["email_account"], self.cfg["email_password"])
        return conn

    @staticmethod
    def _logout(conn: imaplib.IMAP4_SSL) -> None:
        try:
            conn.logout()
        except Exception:
            # Some servers drop the socket during LOGOUT; harmless.
            pass

    @staticmethod
    def _untagged_int(conn: imaplib.IMAP4_SSL, name: str) -> int | None:
        _typ, data = conn.response(name)
        for item in data or []:
            if item:
                try:
                    return int(item.decode() if isinstance(item, bytes) else item)
                except ValueError:
                    continue
        return None

    def fetch_new(self, folder: str, last_uid: int | None, uidvalidity: int | None, batch: int = 30) -> FetchResult:
        """Return messages with UID > last_uid.

        When there is no cursor yet (or UIDVALIDITY changed) nothing is fetched;
        the caller stores the baseline so only mail arriving later is processed.
        """
        try:
            conn = self._imap()
        except TRANSIENT_ERRORS as exc:
            raise TransientMailError(f"{type(exc).__name__}: {exc}") from exc
        except imaplib.IMAP4.error as exc:
            raise MailAuthError(f"IMAP 登录失败：{exc}") from exc
        try:
            status, _ = conn.select(f'"{imap_utf7_encode(folder)}"', readonly=True)
            if status != "OK":
                raise RuntimeError(f"无法打开文件夹 {folder}")
            validity = self._untagged_int(conn, "UIDVALIDITY")
            if not validity:
                raise TransientMailError("服务器未返回 UIDVALIDITY，保留原收信位置")
            uidnext = self._untagged_int(conn, "UIDNEXT")
            if uidnext is None:
                status, data = conn.uid("search", None, "ALL")
                if status != "OK" or not data or data[0] is None:
                    raise TransientMailError("无法查询邮件列表")
                uids = [int(x) for x in data[0].split()]
                uidnext = (max(uids) + 1) if uids else 1
            baseline = uidnext - 1
            if last_uid is None or uidvalidity != validity:
                return FetchResult(validity, baseline, [])
            if baseline <= last_uid:
                return FetchResult(validity, baseline, [])
            status, data = conn.uid("search", None, f"UID {last_uid + 1}:*")
            if status != "OK" or not data or data[0] is None:
                raise TransientMailError("查询新邮件失败")
            uids = sorted(int(x) for x in data[0].split())
            uids = [u for u in uids if u > last_uid][:batch]
            messages: list[tuple[int, bytes]] = []
            for uid in uids:
                status, msg_data = conn.uid("fetch", str(uid), "(BODY.PEEK[])")
                raw = next((item[1] for item in msg_data or [] if isinstance(item, tuple) and item[1]), None)
                if status != "OK" or not raw:
                    # Retry from the last committed UID, including this message if it still exists.
                    if messages:
                        break
                    raise TransientMailError(f"下载 UID {uid} 失败，稍后重试")
                messages.append((uid, raw))
            return FetchResult(validity, baseline, messages)
        except TRANSIENT_ERRORS as exc:
            raise TransientMailError(f"{type(exc).__name__}: {exc}") from exc
        finally:
            self._logout(conn)

    def list_folders(self) -> list[str]:
        conn = self._imap()
        try:
            status, data = conn.list()
            folders = []
            for raw in data or []:
                line = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)
                m = _LIST_RE.match(line)
                if not m or "\\noselect" in m.group("flags").lower():
                    continue
                name = m.group("name").strip().strip('"')
                folders.append(imap_utf7_decode(name))
            return folders
        finally:
            self._logout(conn)

    def append_sent(self, folder: str, message: EmailMessage) -> None:
        conn = self._imap()
        try:
            conn.append(f'"{imap_utf7_encode(folder)}"', "(\\Seen)", imaplib.Time2Internaldate(time.time()), message.as_bytes())
        finally:
            self._logout(conn)

    # ------------------------------------------------------------------ SMTP
    def _smtp(self) -> smtplib.SMTP:
        host, port = self.cfg["smtp_host"], int(self.cfg["smtp_port"])
        if self.cfg.get("smtp_security") == "starttls":
            smtp = smtplib.SMTP(host, port, timeout=60)
            smtp.starttls(context=ssl.create_default_context())
        else:
            smtp = smtplib.SMTP_SSL(host, port, timeout=60)
        smtp.login(self.cfg["email_account"], self.cfg["email_password"])
        return smtp

    def check_smtp(self) -> None:
        with self._smtp():
            pass

    def send(self, message: EmailMessage) -> None:
        with self._smtp() as smtp:
            smtp.send_message(message)
