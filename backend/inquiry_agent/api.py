"""REST API for the web console."""
from __future__ import annotations

import csv
import io
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from . import __version__, ai
from .auth import COOKIE, SESSION_DAYS, Auth
from .channels import FeishuClient, TelegramClient
from .contacts import refresh_company_search, refresh_contact_search
from .core import CATEGORIES, CONTACT_CATEGORIES, JUNK_CATEGORIES
from .mailbox import MailClient
from .service import TICKET_STATUS, Agent
from .workers import Supervisor

TZ = os.getenv("TZ", "Asia/Shanghai")


class PasswordBody(BaseModel):
    password: str


class ChangePasswordBody(BaseModel):
    old_password: str
    new_password: str


class SettingsBody(BaseModel):
    values: dict[str, Any]


class EditBody(BaseModel):
    category: str | None = None
    notes: str | None = None
    name: str | None = None
    country: str | None = None


def _page(request: Request) -> tuple[int, int]:
    try:
        page = max(1, int(request.query_params.get("page", 1)))
        size = min(200, max(1, int(request.query_params.get("page_size", 20))))
    except ValueError:
        page, size = 1, 20
    return page, size


def _ser(row: dict) -> dict:
    out = {}
    for k, v in row.items():
        out[k] = v.isoformat() if isinstance(v, datetime) else (float(v) if v.__class__.__name__ == "Decimal" else v)
    return out


def create_app(agent: Agent, supervisor: Supervisor, auth: Auth, static_dir: str | None) -> FastAPI:
    app = FastAPI(title="询盘助手", version=__version__, docs_url=None, redoc_url=None)
    db = agent.db

    def require_auth(request: Request) -> None:
        if not auth.valid(request.cookies.get(COOKIE)):
            raise HTTPException(401, "请先登录")

    def set_cookie(response: Response) -> None:
        response.set_cookie(COOKIE, auth.issue(), max_age=SESSION_DAYS * 86400, httponly=True, samesite="lax")

    public = APIRouter(prefix="/api")
    api = APIRouter(prefix="/api", dependencies=[Depends(require_auth)])

    # ============================================================ auth
    @public.get("/health")
    def health(response: Response) -> dict:
        db.scalar("SELECT 1")
        problems = supervisor.problems()
        if problems:
            response.status_code = 503
        return {"ok": not problems, "version": __version__, "degraded": sorted(problems)}

    @public.get("/auth/me")
    def me(request: Request) -> dict:
        return {"setup_required": auth.setup_required, "authenticated": auth.valid(request.cookies.get(COOKIE)),
                "version": __version__}

    @public.post("/auth/setup")
    def setup(body: PasswordBody, response: Response) -> dict:
        if not auth.setup_required:
            raise HTTPException(400, "管理员密码已设置")
        if len(body.password) < 8:
            raise HTTPException(400, "密码至少 8 位")
        auth.set_password(body.password)
        set_cookie(response)
        agent.events.info("system", "已设置管理员密码")
        return {"ok": True}

    @public.post("/auth/login")
    def login(body: PasswordBody, request: Request, response: Response) -> dict:
        client = request.client.host if request.client else "?"
        if auth.throttled(client):
            raise HTTPException(429, "失败次数过多，请 10 分钟后再试")
        if not auth.login(body.password):
            auth.record_failure(client)
            raise HTTPException(401, "密码错误")
        set_cookie(response)
        return {"ok": True}

    @public.post("/auth/logout")
    def logout(response: Response) -> dict:
        response.delete_cookie(COOKIE)
        return {"ok": True}

    @api.post("/auth/password")
    def change_password(body: ChangePasswordBody, response: Response) -> dict:
        if not auth.login(body.old_password):
            raise HTTPException(400, "原密码不正确")
        if len(body.new_password) < 8:
            raise HTTPException(400, "新密码至少 8 位")
        auth.set_password(body.new_password)
        set_cookie(response)
        return {"ok": True}

    # ============================================================ status & control
    @api.get("/status")
    def status() -> dict:
        cfg = agent.cfg
        today = db.one(
            f"""
            SELECT
              count(*) AS received,
              count(*) FILTER (WHERE status='done') AS analyzed,
              count(*) FILTER (WHERE is_inquiry) AS inquiries,
              count(*) FILTER (WHERE category = ANY(%(junk)s)) AS junk,
              count(*) FILTER (WHERE is_valuable) AS valuable
            FROM emails WHERE received_at >= date_trunc('day', now() AT TIME ZONE %(tz)s) AT TIME ZONE %(tz)s
            """,
            {"junk": list(JUNK_CATEGORIES), "tz": TZ},
        )
        new_contacts = db.scalar(
            "SELECT count(*) FROM contacts WHERE created_at >= date_trunc('day', now() AT TIME ZONE %(tz)s) AT TIME ZONE %(tz)s "
            "AND coalesce(category,'') <> 'internal'", {"tz": TZ})
        totals = db.one(
            """SELECT
                 (SELECT count(*) FROM emails) AS emails,
                 (SELECT count(*) FROM contacts WHERE coalesce(category,'') <> 'internal') AS contacts,
                 (SELECT count(*) FROM companies) AS companies,
                 (SELECT count(*) FROM tickets WHERE status IN ('pending_review','error')) AS pending_tickets,
                 (SELECT count(*) FROM emails WHERE status IN ('pending','analyzing')) AS queue,
                 (SELECT count(*) FROM outbox WHERE status='pending') AS outbox"""
        )
        usage = db.one(
            "SELECT coalesce(sum(cost),0) AS cost, count(*) AS calls FROM ai_usage "
            "WHERE created_at >= date_trunc('day', now() AT TIME ZONE %(tz)s) AT TIME ZONE %(tz)s", {"tz": TZ})
        mailboxes = [_ser(r) for r in db.all("SELECT folder, last_uid, updated_at FROM mailbox_state ORDER BY folder")]
        warnings = list(supervisor.problems().values())
        if not all(cfg.get(k) for k in ("imap_host", "email_account", "email_password")):
            warnings.append("还没有填写邮箱信息")
        if not cfg.deepseek_api_key:
            warnings.append("还没有填写 DeepSeek API Key，邮件会排队等待分析")
        for ch in cfg.channels():
            if ch == "telegram" and not (cfg.telegram_bot_token and cfg.telegram_chat_id):
                warnings.append("Telegram 还没有配置完成（Token 或会话未绑定）")
            if ch == "feishu" and not (cfg.feishu_app_id and cfg.feishu_app_secret and cfg.feishu_chat_id):
                warnings.append("飞书还没有配置完成（App 或会话未绑定）")
        if cfg.dry_run:
            warnings.append("演练模式已开启：审核通过后不会真正发信")
        return {
            "paused": bool(cfg.get("paused")),
            "dry_run": cfg.dry_run,
            "started_at": agent.started_at.isoformat(),
            "workers": supervisor.snapshot(),
            "today": {**today, "new_contacts": new_contacts, "ai_cost": float(usage["cost"]), "ai_calls": usage["calls"]},
            "totals": totals,
            "mailboxes": mailboxes,
            "warnings": warnings,
            "channels": cfg.channels(),
        }

    @api.post("/control/{action}")
    def control(action: str) -> dict:
        if action == "pause":
            agent.settings.set_internal("paused", True)
            agent.events.info("system", "已暂停邮件处理")
        elif action == "resume":
            agent.settings.set_internal("paused", False)
            agent.events.info("system", "已恢复邮件处理")
        elif action == "restart":
            supervisor.request_reload()
        else:
            raise HTTPException(404)
        return {"ok": True}

    # ============================================================ settings
    @api.get("/settings")
    def get_settings() -> dict:
        return agent.settings.public_view()

    @api.put("/settings")
    def put_settings(body: SettingsBody) -> dict:
        try:
            changed = agent.settings.update(body.values)
        except (ValueError, TypeError) as exc:
            raise HTTPException(400, f"设置格式不正确：{exc}") from exc
        if changed:
            agent.events.info("settings", f"更新设置：{', '.join(sorted(changed))}")
        return {"ok": True, "changed": sorted(changed)}

    @api.post("/settings/test/{target}")
    def test_settings(target: str, body: SettingsBody) -> dict:
        cfg = agent.settings.merged(body.values)
        try:
            if target == "imap":
                folders = MailClient(cfg).list_folders()
                return {"ok": True, "message": f"登录成功，共 {len(folders)} 个文件夹", "folders": folders}
            if target == "smtp":
                MailClient(cfg).check_smtp()
                return {"ok": True, "message": "SMTP 登录成功"}
            if target == "telegram":
                client = TelegramClient(cfg.telegram_bot_token, cfg.telegram_proxy)
                me_ = client.get_me()
                msg = f"连接成功：@{me_.get('username')}"
                if cfg.telegram_chat_id:
                    client.send_message(cfg.telegram_chat_id, "🔔 询盘助手测试消息")
                    msg += "，已发送测试消息"
                else:
                    msg += "（尚未绑定会话）"
                return {"ok": True, "message": msg, "bot": me_.get("username")}
            if target == "feishu":
                client = FeishuClient(cfg.feishu_app_id, cfg.feishu_app_secret, cfg.feishu_domain)
                client.check()
                msg = "飞书应用鉴权成功"
                if cfg.feishu_chat_id:
                    client.send_message(cfg.feishu_chat_id, "🔔 询盘助手测试消息")
                    msg += "，已发送测试消息"
                else:
                    msg += "（尚未绑定会话）"
                return {"ok": True, "message": msg}
            if target == "deepseek":
                content, usage = ai.call_deepseek(
                    [{"role": "user", "content": "请只回复：OK"}], cfg.deepseek_api_key, cfg.deepseek_base_url,
                    cfg.deepseek_model, timeout=60, json_mode=False, max_tokens=10,
                )
                agent._record_usage(None, usage, True, None, cfg)
                return {"ok": True, "message": f"调用成功（{usage.latency_ms} ms）：{content.strip()[:40]}"}
        except Exception as exc:
            return {"ok": False, "message": str(exc) or type(exc).__name__}
        raise HTTPException(404)

    @api.post("/bind/{channel}")
    def bind(channel: str) -> dict:
        if channel not in {"telegram", "feishu"}:
            raise HTTPException(404)
        return {"code": agent.bind_codes.new(channel), "expires_in": 600}

    # ============================================================ tickets
    @api.get("/tickets")
    def list_tickets(request: Request) -> dict:
        page, size = _page(request)
        where, params = ["TRUE"], {}
        if st := request.query_params.get("status"):
            if st == "open":
                where.append("t.status IN ('pending_review','error')")
            else:
                where.append("t.status = %(status)s")
                params["status"] = st
        if q := request.query_params.get("q"):
            where.append("(e.subject ILIKE %(q)s OR e.from_email ILIKE %(q)s OR e.subject_zh ILIKE %(q)s)")
            params["q"] = f"%{q}%"
        w = " AND ".join(where)
        total = db.scalar(f"SELECT count(*) FROM tickets t JOIN emails e ON e.id=t.email_id WHERE {w}", params)
        rows = db.all(
            f"""SELECT t.*, e.subject, e.subject_zh, e.summary_zh, e.from_name, e.from_email, e.received_at,
                       e.confidence, e.category, e.folder, e.analysis->'company'->>'country' AS country
                FROM tickets t JOIN emails e ON e.id=t.email_id WHERE {w}
                ORDER BY t.ticket_no DESC LIMIT {size} OFFSET {(page - 1) * size}""",
            params,
        )
        return {"items": [_ser(r) for r in rows], "total": total, "statuses": TICKET_STATUS}

    @api.get("/tickets/{ticket_no}")
    def get_ticket(ticket_no: int) -> dict:
        row = db.one(
            "SELECT t.*, e.id AS email_id FROM tickets t JOIN emails e ON e.id=t.email_id WHERE t.ticket_no=%s", (ticket_no,)
        )
        if not row:
            raise HTTPException(404, "编号不存在")
        return {"ticket": _ser(row), "email": email_detail(row["email_id"]), "preview": agent.reply_preview(ticket_no)}

    @api.post("/tickets/{ticket_no}/{action}")
    def ticket_action(ticket_no: int, action: str) -> dict:
        if action in {"approve", "retry"}:
            ok, msg = agent.approve(ticket_no, "web")
        elif action == "skip":
            ok, msg = agent.skip(ticket_no, "web")
        else:
            raise HTTPException(404)
        return {"ok": ok, "message": msg}

    # ============================================================ emails
    @api.get("/emails")
    def list_emails(request: Request) -> dict:
        page, size = _page(request)
        qp = request.query_params
        where, params = ["TRUE"], {}
        if cat := qp.get("category"):
            if cat == "valuable":
                where.append("e.is_valuable")
            elif cat == "junk":
                where.append("e.category = ANY(%(junk)s)")
                params["junk"] = list(JUNK_CATEGORIES)
            else:
                where.append("e.category = %(cat)s")
                params["cat"] = cat
        if st := qp.get("status"):
            where.append("e.status = %(status)s")
            params["status"] = st
        if folder := qp.get("folder"):
            where.append("e.folder = %(folder)s")
            params["folder"] = folder
        if q := qp.get("q"):
            where.append("(e.subject ILIKE %(q)s OR e.from_email ILIKE %(q)s OR e.from_name ILIKE %(q)s OR e.subject_zh ILIKE %(q)s)")
            params["q"] = f"%{q}%"
        w = " AND ".join(where)
        total = db.scalar(f"SELECT count(*) FROM emails e WHERE {w}", params)
        rows = db.all(
            f"""SELECT e.id, e.folder, e.received_at, e.sent_at, e.from_name, e.from_email, e.subject, e.subject_zh,
                       e.summary_zh, e.category, e.confidence, e.status, e.skip_reason, e.is_inquiry, e.is_valuable,
                       e.used_fallback, e.last_error, cardinality(e.attachments) AS attachment_count,
                       e.analysis->'company'->>'country' AS country, t.ticket_no, t.status AS ticket_status
                FROM emails e LEFT JOIN tickets t ON t.email_id = e.id
                WHERE {w} ORDER BY e.id DESC LIMIT {size} OFFSET {(page - 1) * size}""",
            params,
        )
        return {"items": [_ser(r) for r in rows], "total": total, "categories": CATEGORIES}

    def email_detail(email_id: int) -> dict:
        row = db.one("SELECT * FROM emails WHERE id=%s", (email_id,))
        if not row:
            raise HTTPException(404, "邮件不存在")
        row = _ser(row)
        row["contacts"] = [_ser(r) for r in db.all(
            """SELECT c.id, c.email, c.name, c.category, ec.role FROM email_contacts ec JOIN contacts c ON c.id=ec.contact_id
               WHERE ec.email_id=%s ORDER BY array_position(ARRAY['from','to','cc','signature'], ec.role), c.email""",
            (email_id,))]
        ticket = db.one("SELECT ticket_no, status FROM tickets WHERE email_id=%s", (email_id,))
        row["ticket"] = ticket
        if row.get("thread_ticket_id"):
            row["thread_ticket"] = db.one("SELECT ticket_no, status FROM tickets WHERE id=%s", (row["thread_ticket_id"],))
        raw = agent.raw_dir / row["raw_path"] if row.get("raw_path") else None
        row["raw_available"] = bool(raw and raw.exists())
        return row

    @api.get("/emails/{email_id}")
    def get_email(email_id: int) -> dict:
        return email_detail(email_id)

    @api.get("/emails/{email_id}/raw")
    def get_raw(email_id: int) -> FileResponse:
        row = db.one("SELECT raw_path FROM emails WHERE id=%s", (email_id,))
        path = (agent.raw_dir / row["raw_path"]).resolve() if row and row["raw_path"] else None
        if not path or not path.exists() or agent.raw_dir.resolve() not in path.parents:
            raise HTTPException(404, "原始邮件文件不存在（可能已按保留期清理）")
        return FileResponse(path, media_type="message/rfc822", filename=f"email-{email_id}.eml")

    @api.post("/emails/{email_id}/reanalyze")
    def reanalyze(email_id: int) -> dict:
        if not agent.reanalyze(email_id):
            raise HTTPException(400, "该邮件正在排队或分析中")
        return {"ok": True}

    # ============================================================ contacts & companies
    def contact_filters(qp) -> tuple[str, dict]:
        where, params = ["TRUE"], {}
        cat = qp.get("category")
        if cat == "unknown":
            where.append("c.category IS NULL")
        elif cat:
            where.append("c.category = %(cat)s")
            params["cat"] = cat
        if cat != "internal" and qp.get("include_internal") != "1":
            where.append("coalesce(c.category,'') <> 'internal'")
        if country := qp.get("country"):
            where.append("c.country = %(country)s")
            params["country"] = country
        if qp.get("senders_only") == "1":
            where.append("c.sent_count > 0")
        if company := qp.get("company_id"):
            where.append("c.company_id = %(company_id)s")
            params["company_id"] = int(company)
        if q := qp.get("q"):
            where.append("c.search_text ILIKE %(q)s")
            params["q"] = f"%{q.lower()}%"
        return " AND ".join(where), params

    CONTACT_SORT = {"last_seen": "c.last_seen_at DESC", "sent": "c.sent_count DESC, c.last_seen_at DESC",
                    "created": "c.created_at DESC"}
    COMPANY_SORT = {"last_seen": "co.last_seen_at DESC", "emails": "co.email_count DESC, co.last_seen_at DESC",
                    "created": "co.created_at DESC"}

    CONTACT_SELECT = """SELECT c.id, c.email, c.name, c.title, c.country, c.phones, c.category, c.source, c.notes,
                               c.sent_count, c.cc_count, c.first_seen_at, c.last_seen_at, c.company_id,
                               co.name AS company_name, co.domain AS company_domain, co.main_products
                        FROM contacts c LEFT JOIN companies co ON co.id = c.company_id"""

    @api.get("/contacts")
    def list_contacts(request: Request) -> dict:
        page, size = _page(request)
        w, params = contact_filters(request.query_params)
        order = CONTACT_SORT.get(request.query_params.get("sort", ""), CONTACT_SORT["last_seen"])
        total = db.scalar(f"SELECT count(*) FROM contacts c WHERE {w}", params)
        rows = db.all(f"{CONTACT_SELECT} WHERE {w} ORDER BY {order} LIMIT {size} OFFSET {(page - 1) * size}", params)
        return {"items": [_ser(r) for r in rows], "total": total, "categories": CONTACT_CATEGORIES}

    @api.get("/contacts/{contact_id}")
    def get_contact(contact_id: int) -> dict:
        row = db.one(f"{CONTACT_SELECT} WHERE c.id=%s", (contact_id,))
        if not row:
            raise HTTPException(404, "联系人不存在")
        emails = db.all(
            """SELECT e.id, e.received_at, e.subject, e.subject_zh, e.category, ec.role
               FROM email_contacts ec JOIN emails e ON e.id = ec.email_id
               WHERE ec.contact_id=%s ORDER BY e.id DESC LIMIT 100""",
            (contact_id,),
        )
        cc_people = db.all(
            """SELECT c2.id, c2.email, c2.name, c2.category, count(*) AS times
               FROM email_contacts ec1
               JOIN email_contacts ec2 ON ec2.email_id = ec1.email_id AND ec2.role IN ('to','cc')
               JOIN contacts c2 ON c2.id = ec2.contact_id
               WHERE ec1.contact_id = %s AND ec1.role = 'from' AND c2.id <> %s
               GROUP BY c2.id ORDER BY times DESC, c2.email LIMIT 100""",
            (contact_id, contact_id),
        )
        return {"contact": _ser(row), "emails": [_ser(r) for r in emails], "cc_contacts": [_ser(r) for r in cc_people]}

    @api.patch("/contacts/{contact_id}")
    def edit_contact(contact_id: int, body: EditBody) -> dict:
        fields = {k: v for k, v in body.model_dump().items() if v is not None}
        if "category" in fields and fields["category"] not in CONTACT_CATEGORIES:
            raise HTTPException(400, "未知分类")
        if not fields:
            return {"ok": True}
        sets = ", ".join(f"{k} = %({k})s" for k in fields)
        with db.tx() as conn:
            conn.execute(f"UPDATE contacts SET {sets}, updated_at=now() WHERE id=%(id)s", {**fields, "id": contact_id})
            refresh_contact_search(conn, contact_id)
        return {"ok": True}

    def company_filters(qp) -> tuple[str, dict]:
        where, params = ["TRUE"], {}
        cat = qp.get("category")
        if cat == "unknown":
            where.append("co.category IS NULL")
        elif cat:
            where.append("co.category = %(cat)s")
            params["cat"] = cat
        if qp.get("named_only", "1") == "1" and not cat:
            where.append("(co.name <> '' OR co.email_count > 0)")
        if country := qp.get("country"):
            where.append("co.country = %(country)s")
            params["country"] = country
        if q := qp.get("q"):
            where.append("co.search_text ILIKE %(q)s")
            params["q"] = f"%{q.lower()}%"
        return " AND ".join(where), params

    COMPANY_SELECT = """SELECT co.*, (SELECT count(*) FROM contacts c WHERE c.company_id = co.id) AS contact_count
                        FROM companies co"""

    @api.get("/companies")
    def list_companies(request: Request) -> dict:
        page, size = _page(request)
        w, params = company_filters(request.query_params)
        order = COMPANY_SORT.get(request.query_params.get("sort", ""), COMPANY_SORT["last_seen"])
        total = db.scalar(f"SELECT count(*) FROM companies co WHERE {w}", params)
        rows = db.all(f"{COMPANY_SELECT} WHERE {w} ORDER BY {order} LIMIT {size} OFFSET {(page - 1) * size}", params)
        for r in rows:
            r.pop("search_text", None)
        return {"items": [_ser(r) for r in rows], "total": total, "categories": CONTACT_CATEGORIES}

    @api.get("/companies/{company_id}")
    def get_company(company_id: int) -> dict:
        row = db.one(f"{COMPANY_SELECT} WHERE co.id=%s", (company_id,))
        if not row:
            raise HTTPException(404, "公司不存在")
        row.pop("search_text", None)
        contacts = db.all(f"{CONTACT_SELECT} WHERE c.company_id=%s ORDER BY c.sent_count DESC, c.email", (company_id,))
        emails = db.all(
            """SELECT DISTINCT e.id, e.received_at, e.subject, e.subject_zh, e.category, e.from_email
               FROM contacts c JOIN email_contacts ec ON ec.contact_id = c.id AND ec.role = 'from'
               JOIN emails e ON e.id = ec.email_id WHERE c.company_id = %s ORDER BY e.id DESC LIMIT 100""",
            (company_id,),
        )
        return {"company": _ser(row), "contacts": [_ser(r) for r in contacts], "emails": [_ser(r) for r in emails]}

    @api.patch("/companies/{company_id}")
    def edit_company(company_id: int, body: EditBody) -> dict:
        fields = {k: v for k, v in body.model_dump().items() if v is not None}
        if "category" in fields and fields["category"] not in CONTACT_CATEGORIES:
            raise HTTPException(400, "未知分类")
        if not fields:
            return {"ok": True}
        sets = ", ".join(f"{k} = %({k})s" for k in fields)
        with db.tx() as conn:
            conn.execute(f"UPDATE companies SET {sets}, updated_at=now() WHERE id=%(id)s", {**fields, "id": company_id})
            refresh_company_search(conn, company_id)
        return {"ok": True}

    @api.get("/facets")
    def facets() -> dict:
        return {
            "contact_countries": [r["country"] for r in db.all(
                "SELECT country FROM contacts WHERE country <> '' GROUP BY country ORDER BY count(*) DESC LIMIT 200")],
            "company_countries": [r["country"] for r in db.all(
                "SELECT country FROM companies WHERE country <> '' GROUP BY country ORDER BY count(*) DESC LIMIT 200")],
            "folders": [r["folder"] for r in db.all("SELECT DISTINCT folder FROM emails ORDER BY folder")],
            "email_categories": CATEGORIES,
            "contact_categories": CONTACT_CATEGORIES,
        }

    # ============================================================ export
    def export(kind: str, fmt: str, rows: list[dict], columns: list[tuple[str, str]]) -> StreamingResponse:
        stamp = datetime.now().strftime("%Y%m%d-%H%M")
        header = [label for _k, label in columns]

        def cell(r: dict, k: str) -> Any:
            v = r.get(k)
            if isinstance(v, list):
                return ", ".join(str(x) for x in v)
            if isinstance(v, datetime):
                return v.strftime("%Y-%m-%d %H:%M")
            if k == "category":
                return CONTACT_CATEGORIES.get(v, "未分类") if v else "未分类"
            return v if v is not None else ""

        if fmt == "xlsx":
            from openpyxl import Workbook

            wb = Workbook(write_only=True)
            ws = wb.create_sheet(kind)
            ws.append(header)
            for r in rows:
                ws.append([cell(r, k) for k, _l in columns])
            buf = io.BytesIO()
            wb.save(buf)
            buf.seek(0)
            return StreamingResponse(
                buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                headers={"Content-Disposition": f'attachment; filename="{kind}-{stamp}.xlsx"'},
            )
        out = io.StringIO()
        out.write("﻿")  # Excel-friendly UTF-8 BOM
        writer = csv.writer(out)
        writer.writerow(header)
        for r in rows:
            writer.writerow([cell(r, k) for k, _l in columns])
        return StreamingResponse(
            iter([out.getvalue().encode("utf-8")]), media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{kind}-{stamp}.csv"'},
        )

    @api.get("/export/contacts")
    def export_contacts(request: Request) -> StreamingResponse:
        w, params = contact_filters(request.query_params)
        rows = db.all(f"{CONTACT_SELECT} WHERE {w} ORDER BY c.last_seen_at DESC LIMIT 200000", params)
        cols = [("name", "姓名"), ("email", "邮箱"), ("title", "职位"), ("company_name", "公司"),
                ("company_domain", "公司域名"), ("country", "国家"), ("phones", "电话"), ("category", "分类"),
                ("main_products", "公司主要产品"), ("sent_count", "来信次数"), ("cc_count", "被抄送次数"),
                ("first_seen_at", "首次出现"), ("last_seen_at", "最近出现"), ("notes", "备注")]
        return export("contacts", request.query_params.get("format", "csv"), rows, cols)

    @api.get("/export/companies")
    def export_companies(request: Request) -> StreamingResponse:
        w, params = company_filters(request.query_params)
        rows = db.all(f"{COMPANY_SELECT} WHERE {w} ORDER BY co.last_seen_at DESC LIMIT 200000", params)
        cols = [("name", "公司"), ("domain", "域名"), ("country", "国家"), ("category", "分类"),
                ("main_products", "主要产品"), ("website", "网站"), ("description", "简介"),
                ("contact_count", "联系人数"), ("email_count", "来信数"), ("first_seen_at", "首次出现"),
                ("last_seen_at", "最近出现"), ("notes", "备注")]
        return export("companies", request.query_params.get("format", "csv"), rows, cols)

    # ============================================================ stats & logs
    @api.get("/stats/daily")
    def stats_daily(request: Request) -> dict:
        days = min(180, max(7, int(request.query_params.get("days", 30))))
        rows = db.all(
            """SELECT to_char(date_trunc('day', received_at AT TIME ZONE %(tz)s), 'YYYY-MM-DD') AS day,
                      coalesce(category, 'pending') AS category, count(*) AS n
               FROM emails WHERE received_at >= now() - make_interval(days => %(days)s)
               GROUP BY 1, 2 ORDER BY 1""",
            {"tz": TZ, "days": days},
        )
        return {"rows": rows, "categories": CATEGORIES}

    @api.get("/stats/ai")
    def stats_ai(request: Request) -> dict:
        days = min(180, max(7, int(request.query_params.get("days", 30))))
        rows = db.all(
            """SELECT to_char(date_trunc('day', created_at AT TIME ZONE %(tz)s), 'YYYY-MM-DD') AS day,
                      count(*) AS calls, count(*) FILTER (WHERE NOT ok) AS failures,
                      sum(prompt_tokens) AS prompt_tokens, sum(completion_tokens) AS completion_tokens,
                      sum(cache_hit_tokens) AS cache_hit_tokens, sum(cost) AS cost,
                      avg(latency_ms) FILTER (WHERE ok) AS avg_latency_ms
               FROM ai_usage WHERE created_at >= now() - make_interval(days => %(days)s)
               GROUP BY 1 ORDER BY 1""",
            {"tz": TZ, "days": days},
        )
        month = db.one(
            """SELECT count(*) AS calls, coalesce(sum(cost),0) AS cost,
                      coalesce(sum(prompt_tokens + completion_tokens),0) AS tokens
               FROM ai_usage WHERE created_at >= date_trunc('month', now() AT TIME ZONE %(tz)s) AT TIME ZONE %(tz)s""",
            {"tz": TZ},
        )
        return {"rows": [_ser(r) for r in rows], "month": _ser(month)}

    @api.get("/events")
    def list_events(request: Request) -> dict:
        page, size = _page(request)
        where, params = ["TRUE"], {}
        if level := request.query_params.get("level"):
            where.append("level = %(level)s")
            params["level"] = level
        if source := request.query_params.get("source"):
            where.append("source = %(source)s")
            params["source"] = source
        w = " AND ".join(where)
        total = db.scalar(f"SELECT count(*) FROM events WHERE {w}", params)
        rows = db.all(f"SELECT * FROM events WHERE {w} ORDER BY id DESC LIMIT {size} OFFSET {(page - 1) * size}", params)
        sources = [r["source"] for r in db.all("SELECT DISTINCT source FROM events ORDER BY source")]
        return {"items": [_ser(r) for r in rows], "total": total, "sources": sources}

    app.include_router(public)
    app.include_router(api)

    # ============================================================ static frontend
    if static_dir and Path(static_dir, "index.html").exists():
        root = Path(static_dir).resolve()

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str) -> FileResponse:
            if path.startswith("api/"):
                raise HTTPException(404)
            candidate = (root / path).resolve()
            if path and candidate.is_file() and root in candidate.parents:
                return FileResponse(candidate)
            return FileResponse(root / "index.html", headers={"Cache-Control": "no-cache"})

    return app

