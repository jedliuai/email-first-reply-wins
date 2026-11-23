"""Write cleaned contact / company data extracted from emails."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from psycopg import Connection

from .core import CONTACT_CATEGORY, email_domain, is_free_mail

_SUFFIX_RE = re.compile(
    r"\b(co|company|corp|corporation|inc|ltd|limited|llc|plc|pvt|private|gmbh|ag|sa|sas|srl|spa|bv|nv|"
    r"pty|pte|sdn|bhd|jsc|ooo|llp|lp|group|holdings?)\b\.?",
    re.I,
)
_VALID_TYPES = {"customer", "forwarder", "supplier", "service", "other"}
# Lower number wins when two sources disagree on a category.
_PRIORITY_SQL = "array_position(ARRAY['customer','supplier','forwarder','service','other','internal']::text[], {})"


def normalize_company_name(name: str) -> str:
    n = (name or "").lower()
    n = _SUFFIX_RE.sub(" ", n)
    n = re.sub(r"[^\w一-鿿]+", " ", n)
    return re.sub(r"\s+", " ", n).strip()


def company_key(name: str, domain: str) -> str | None:
    if domain and not is_free_mail(domain):
        return f"domain:{domain}"
    norm = normalize_company_name(name)
    return f"name:{norm}" if len(norm) >= 3 else None


def _s(value: Any, limit: int = 300) -> str:
    return str(value or "").strip()[:limit]


_CATEGORY_MERGE = (
    "CASE WHEN {t}.category IS NULL THEN EXCLUDED.category "
    "WHEN EXCLUDED.category IS NULL THEN {t}.category "
    f"WHEN {_PRIORITY_SQL.format('EXCLUDED.category')} < {_PRIORITY_SQL.format('{t}.category')} THEN EXCLUDED.category "
    "ELSE {t}.category END"
)


def upsert_company(conn: Connection, *, key: str, name: str, domain: str | None, country: str, category: str | None,
                   products: list[str], website: str, description: str, seen_at: datetime, count: int) -> tuple[int, bool]:
    row = conn.execute(
        f"""
        INSERT INTO companies(dedupe_key, name, domain, country, category, main_products, website, description,
                              email_count, first_seen_at, last_seen_at)
        VALUES (%(key)s, %(name)s, %(domain)s, %(country)s, %(category)s, %(products)s, %(website)s, %(description)s,
                %(count)s, %(seen)s, %(seen)s)
        ON CONFLICT (dedupe_key) DO UPDATE SET
            name = CASE WHEN companies.name = '' THEN EXCLUDED.name ELSE companies.name END,
            domain = COALESCE(companies.domain, EXCLUDED.domain),
            country = CASE WHEN companies.country = '' THEN EXCLUDED.country ELSE companies.country END,
            category = {_CATEGORY_MERGE.format(t='companies')},
            main_products = (SELECT COALESCE(array_agg(p), '{{}}') FROM (
                SELECT DISTINCT ON (lower(p)) p FROM unnest(companies.main_products || EXCLUDED.main_products) AS p
                ORDER BY lower(p) LIMIT 60) s),
            website = CASE WHEN companies.website = '' THEN EXCLUDED.website ELSE companies.website END,
            description = CASE WHEN EXCLUDED.description <> '' THEN EXCLUDED.description ELSE companies.description END,
            email_count = companies.email_count + EXCLUDED.email_count,
            first_seen_at = LEAST(companies.first_seen_at, EXCLUDED.first_seen_at),
            last_seen_at = GREATEST(companies.last_seen_at, EXCLUDED.last_seen_at),
            updated_at = now()
        RETURNING id, (xmax = 0) AS inserted
        """,
        {"key": key, "name": name, "domain": domain, "country": country, "category": category, "products": products,
         "website": website, "description": description, "count": count, "seen": seen_at},
    ).fetchone()
    refresh_company_search(conn, row["id"])
    return row["id"], row["inserted"]


def refresh_contact_search(conn: Connection, contact_id: int) -> None:
    conn.execute(
        """UPDATE contacts c SET search_text = lower(concat_ws(' ', c.email, c.name, c.title, c.country,
               array_to_string(c.phones, ' '), c.notes,
               (SELECT concat_ws(' ', co.name, co.domain) FROM companies co WHERE co.id = c.company_id)))
           WHERE c.id = %s""",
        (contact_id,),
    )


def refresh_company_search(conn: Connection, company_id: int) -> None:
    conn.execute(
        "UPDATE companies SET search_text = lower(concat_ws(' ', name, domain, country, website, description, notes, "
        "array_to_string(main_products, ' '))) WHERE id = %s",
        (company_id,),
    )


def upsert_contact(conn: Connection, *, email: str, name: str, title: str, company_id: int | None, country: str,
                   phones: list[str], category: str | None, source: str, sent: int, cc: int,
                   seen_at: datetime) -> tuple[int, bool]:
    row = conn.execute(
        f"""
        INSERT INTO contacts(email, name, title, company_id, country, phones, category, source,
                             sent_count, cc_count, first_seen_at, last_seen_at)
        VALUES (%(email)s, %(name)s, %(title)s, %(company_id)s, %(country)s, %(phones)s, %(category)s, %(source)s,
                %(sent)s, %(cc)s, %(seen)s, %(seen)s)
        ON CONFLICT ((lower(email))) DO UPDATE SET
            name = CASE WHEN contacts.name = '' OR (EXCLUDED.source = 'sender' AND contacts.source <> 'sender'
                        AND EXCLUDED.name <> '') THEN EXCLUDED.name ELSE contacts.name END,
            title = CASE WHEN EXCLUDED.title <> '' THEN EXCLUDED.title ELSE contacts.title END,
            company_id = COALESCE(contacts.company_id, EXCLUDED.company_id),
            country = CASE WHEN contacts.country = '' THEN EXCLUDED.country ELSE contacts.country END,
            phones = (SELECT COALESCE(array_agg(DISTINCT p), '{{}}') FROM unnest(contacts.phones || EXCLUDED.phones) AS p),
            category = {_CATEGORY_MERGE.format(t='contacts')},
            source = CASE WHEN EXCLUDED.source = 'sender' THEN 'sender' ELSE contacts.source END,
            sent_count = contacts.sent_count + EXCLUDED.sent_count,
            cc_count = contacts.cc_count + EXCLUDED.cc_count,
            first_seen_at = LEAST(contacts.first_seen_at, EXCLUDED.first_seen_at),
            last_seen_at = GREATEST(contacts.last_seen_at, EXCLUDED.last_seen_at),
            updated_at = now()
        RETURNING id, (xmax = 0) AS inserted
        """,
        {"email": email, "name": name, "title": title, "company_id": company_id, "country": country,
         "phones": phones, "category": category, "source": source, "sent": sent, "cc": cc, "seen": seen_at},
    ).fetchone()
    refresh_contact_search(conn, row["id"])
    return row["id"], row["inserted"]


def record_contacts(conn: Connection, email_row: dict, analysis: dict, *, own_account: str,
                    internal_domains: set[str]) -> dict[str, int]:
    """Upsert sender, recipients and signature contacts of one analyzed email."""
    stats = {"contacts_new": 0, "companies_new": 0}
    if not analysis.get("is_valuable"):
        return stats
    seen = email_row["received_at"]
    own = (own_account or "").lower()
    email_id = email_row["id"]
    category = CONTACT_CATEGORY.get(analysis.get("category", ""), "other")
    sender_info = analysis.get("sender") or {}
    company_info = analysis.get("company") or {}
    company_cache: dict[str, int | None] = {}

    def link(contact_id: int, role: str) -> None:
        conn.execute(
            "INSERT INTO email_contacts(email_id, contact_id, role) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
            (email_id, contact_id, role),
        )

    def company_for_domain(domain: str) -> int | None:
        """Bare company row for a corporate domain (used for recipients)."""
        if not domain or is_free_mail(domain) or domain in internal_domains:
            return None
        if domain not in company_cache:
            cid, new = upsert_company(conn, key=f"domain:{domain}", name="", domain=domain, country="", category=None,
                                      products=[], website="", description="", seen_at=seen, count=0)
            stats["companies_new"] += int(new)
            company_cache[domain] = cid
        return company_cache[domain]

    # --- sender and their company
    sender_email = _s(email_row.get("from_email")).lower()
    sender_domain = email_domain(sender_email)
    sender_internal = sender_domain in internal_domains
    sender_company_id: int | None = None
    if sender_email and sender_email != own:
        if not sender_internal:
            cname = _s(company_info.get("name") or sender_info.get("company"))
            key = company_key(cname, sender_domain)
            if key:
                ctype = category if category != "other" else (company_info.get("type") if company_info.get("type") in _VALID_TYPES else "other")
                products = [_s(p, 120) for p in (company_info.get("main_products") or []) + (analysis.get("products") or [])]
                sender_company_id, new = upsert_company(
                    conn, key=key, name=cname, domain=sender_domain if not is_free_mail(sender_domain) else None,
                    country=_s(company_info.get("country") or sender_info.get("country"), 60), category=ctype,
                    products=[p for p in products if p], website=_s(company_info.get("website") or sender_info.get("website")),
                    description=_s(company_info.get("description"), 500), seen_at=seen, count=1,
                )
                stats["companies_new"] += int(new)
                if sender_domain:
                    company_cache[sender_domain] = sender_company_id
        phones = [_s(p.get("number"), 60) for p in sender_info.get("phones") or [] if isinstance(p, dict) and p.get("number")]
        cid, new = upsert_contact(
            conn, email=sender_email, name=_s(sender_info.get("name") or email_row.get("from_name"), 120),
            title=_s(sender_info.get("title"), 120), company_id=sender_company_id,
            country=_s(sender_info.get("country") or company_info.get("country"), 60), phones=phones,
            category="internal" if sender_internal else category, source="sender", sent=1, cc=0, seen_at=seen,
        )
        stats["contacts_new"] += int(new)
        link(cid, "from")

    # --- everyone else on the To/Cc lines
    for role, addrs in (("to", email_row.get("to_emails") or []), ("cc", email_row.get("cc_emails") or [])):
        for addr in addrs:
            addr_l = addr.lower().strip()
            if not addr_l or addr_l in (own, sender_email):
                continue
            domain = email_domain(addr_l)
            internal = domain in internal_domains
            company_id = company_cache.get(domain) if domain in company_cache else company_for_domain(domain)
            cid, new = upsert_contact(
                conn, email=addr_l, name="", title="", company_id=company_id, country="", phones=[],
                category="internal" if internal else None, source=role, sent=0, cc=1, seen_at=seen,
            )
            stats["contacts_new"] += int(new)
            link(cid, role)

    # --- other people named in the signature / body
    for person in analysis.get("other_contacts") or []:
        addr_l = _s(person.get("email")).lower()
        if "@" not in addr_l or addr_l in (own, sender_email):
            continue
        domain = email_domain(addr_l)
        internal = domain in internal_domains
        company_id = sender_company_id if domain == sender_domain else company_for_domain(domain)
        cid, new = upsert_contact(
            conn, email=addr_l, name=_s(person.get("name"), 120), title=_s(person.get("title"), 120),
            company_id=company_id, country="", phones=[_s(person.get("phone"), 60)] if person.get("phone") else [],
            category="internal" if internal else (category if domain == sender_domain else None),
            source="signature", sent=0, cc=0, seen_at=seen,
        )
        stats["contacts_new"] += int(new)
        link(cid, "signature")
    return stats
