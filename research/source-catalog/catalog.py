#!/usr/bin/env python3
"""Build and validate the portable catalog from reviewed, non-content JSON batches."""
import argparse
import csv
import json
import re
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from local_news_coverage import write_local_news_by_state
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

HERE = Path(__file__).resolve().parent
SOURCE_DB = HERE / "briefsona_sources.sqlite3"
NS = uuid.uuid5(uuid.NAMESPACE_URL, "https://github.com/MacGuyverism/chatgpt-radio/tree/research/source-catalog")
MAP = {"sources":"sources", "source_endpoints":"endpoints", "categories":"categories",
       "source_categories":"source_categories", "geographic_coverage":"geographic_coverage",
       "licensing_evidence":"licensing_evidence", "source_topics":"source_topics",
       "verification_history":"verification_history", "research_progress":"research_progress"}
ENUM = {"source_class","coverage_level","licensing_status","verification_status","endpoint_type",
        "authentication_type","publication_frequency","coverage_type","confidence_level",
        "commercial_use_allowed","automated_access_allowed","caching_allowed","ai_processing_allowed",
        "summary_distribution_allowed","attribution_required","review_conclusion","check_type","result","status"}
BOOL = {"production_eligible", "authentication_required", "supports_etag", "supports_last_modified",
        "full_content_available", "is_primary_category", "compliance_requirements_implemented"}
COVERAGE_KEYS = ("country_code", "region_code", "county_name", "municipality_name",
                 "center_postal_code", "coverage_type")

def utcnow():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z")

def uid(*parts):
    return str(uuid.uuid5(NS, "\x1f".join(str(x or "") for x in parts)))

def slugify(value):
    return re.sub(r"[^a-z0-9]+","-",value.lower()).strip("-")

def norm_url(url, full=True):
    p = urlsplit(url.strip())
    if p.scheme.lower() not in {"http","https"} or not p.hostname or p.username or p.password:
        raise ValueError(f"Malformed/unsafe URL {url!r}")
    if any(k.lower() in {"api_key","apikey","key","access_token","token","password","client_secret"}
           for k,v in parse_qsl(p.query) if v):
        raise ValueError(f"Credential-like query parameter: {p.hostname}")
    # Preserve exact functional endpoint paths and parameter encoding/order.
    pairs = [q for q in p.query.split("&") if q and not q.split("=")[0].lower().startswith("utm_")
             and q.split("=")[0].lower() not in {"fbclid","gclid","mc_cid","mc_eid"}]
    return urlunsplit((p.scheme.lower(),p.netloc.lower(),p.path or "/","&".join(pairs), "" if full else p.fragment))

def adapt(table, d):
    dest = {}
    for k,v in d.items():
        if v is None or v == "":
            continue
        if k.endswith("_url"):
            v = norm_url(v, full=k in {"homepage_url","endpoint_url"})
        if k in ENUM:
            v = re.sub("[^A-Z0-9]+","_",v.upper()).strip("_")
            if k in {"source_class"} and v in {"NEWS_MEDIA","NEWS_ORGANIZATION"}:
                v="NEWS"
            if k == "endpoint_type" and v == "API":
                v="REST_API"
            if k == "authentication_type" and v == "API_KEY":
                v="FREE_API_KEY"
        if k in BOOL and isinstance(v,str):
            v = {"TRUE":1,"YES":1,"FALSE":0,"NO":0,"UNKNOWN":None}.get(v.upper(), v)
        if isinstance(v, (list,dict)):
            v = json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":"))
        dest[k]=v
    return dest

def insert(db, table, row, key=(), update=True):
    if not row: return
    keys=list(row)
    sql=f"INSERT INTO {table} ({','.join(keys)}) VALUES ({','.join('?' for _ in keys)})"
    if key:
        cols=[x for x in keys if x not in key]
        sql+=f" ON CONFLICT ({','.join(key)}) "
        sql+=("DO UPDATE SET "+','.join(f"{x}=excluded.{x}" for x in cols)) if update and cols else "DO NOTHING"
    try:
        db.execute(sql,[row[k] for k in keys])
    except sqlite3.Error as e:
        raise ValueError(f"{table}: {e}; row: {row}") from e

def ingest(db, record, stamp):
    s=adapt("sources",record["source"])
    key=s.get("slug") or slugify(s["name"])
    source_id=uid("source",key)
    raw_checks=record.get("checks",[])
    checktimes=[x.get("checked_at",stamp) for x in raw_checks]
    stamp=max(checktimes,default=stamp)
    verified=s.get("verification_status")=="VERIFIED"
    s.setdefault("next_review_at",(datetime.fromisoformat(stamp)+timedelta(days=90 if verified else 30)).isoformat(timespec="seconds").replace("+00:00","Z"))
    if verified: s.setdefault("last_verified_at",stamp)
    s.setdefault("description","")
    s.setdefault("source_class","OTHER")
    s.setdefault("country_code","US")
    s.setdefault("language_code","en")
    s.setdefault("coverage_level","NATIONAL")
    s.setdefault("licensing_status","REVIEW_REQUIRED")
    s.setdefault("verification_status","PENDING")
    s.setdefault("canonical_domain",urlsplit(s["homepage_url"]).hostname.removeprefix("www."))
    s.update(source_id=source_id,slug=key,updated_at=stamp,production_eligible=0)
    s.setdefault("created_at",stamp)
    insert(db,"sources",s,("source_id",))
    endpoint_ids={}
    for e0 in record.get("endpoints",[]):
        e=adapt("source_endpoints",e0)
        url=e["endpoint_url"]
        eid=uid(source_id,url)
        endpoint_ids[url]=eid
        e.update(source_id=source_id,endpoint_id=eid)
        e.setdefault("authentication_type","NONE"); e.setdefault("authentication_required",e["authentication_type"]!="NONE")
        insert(db,"source_endpoints",e,("endpoint_id",))
    for table, collection, col in (("geographic_coverage","coverage","coverage_id"),
                                  ("licensing_evidence","evidence","evidence_id"),
                                  ("verification_history","checks","verification_id")):
        for r0 in record.get(collection,[]):
            r=adapt(table,r0)
            r["source_id"]=source_id
            if "endpoint_url" in r:
                endpoint_url=r.pop("endpoint_url")
                if endpoint_url not in endpoint_ids:
                    raise ValueError(f"{key}: evidence/check references unknown endpoint: {endpoint_url}")
                r["endpoint_id"]=endpoint_ids[endpoint_url]
            if cl:=r0.get("reviewed_at",r0.get("checked_at")):
                when=cl
            else: when=stamp
            if table=="geographic_coverage":
                r.setdefault("country_code",s["country_code"])
                vals=[r.get(x) for x in COVERAGE_KEYS]
            elif table=="licensing_evidence":
                r.setdefault("reviewed_at",when)
                vals=[r.get("endpoint_id"),r.get("evidence_url"),when,r.get("review_conclusion")]
            else:
                r.setdefault("checked_at",when)
                vals=[r.get("endpoint_id"),r.get("check_type"),when,r.get("result"),r.get("evidence_url"),r.get("http_status"),r.get("sample_item_count"),r.get("newest_item_date"),r.get("error_description"),r.get("notes")]
            r[col]=uid(source_id,table,*vals)
            if table=="verification_history" and db.execute("SELECT 1 FROM verification_history WHERE verification_id=?", (r[col],)).fetchone():
                continue
            insert(db,table,r,(col,),update=table!="verification_history")
    for table,collection,col in (("source_categories","categories","category_id"),("source_topics","topics","topic")):
        for a0 in record.get(collection,[]):
            a=adapt(table,a0)
            a["source_id"]=source_id
            if col=="topic": a[col]=a[col].strip().lower()
            insert(db,table,a,("source_id",col))

def apply_fact_gathering_reviews(db):
    for file in sorted((HERE/"fact-gathering-reviews").glob("*.json")):
        batch=json.loads(file.read_text(encoding="utf-8"))
        for record in batch["reviews"]:
            r=dict(record)
            slug=r.pop("slug")
            url=norm_url(r.pop("endpoint_url"))
            row=db.execute("""
              SELECT s.source_id,e.endpoint_id FROM sources s JOIN source_endpoints e USING(source_id)
              WHERE s.slug=? AND e.endpoint_url=?
            """,(slug,url)).fetchone()
            if not row:
                raise ValueError(f"Missing endpoint for fact gathering review: {slug}, {url}")
            sid,eid=row
            reviewed_at=r.setdefault("reviewed_at",batch["as_of"])
            r.update(source_id=sid,endpoint_id=eid,review_id=uid(eid,"fact-gathering",reviewed_at))
            insert(db,"fact_gathering_reviews",adapt("fact_gathering_reviews",r))

def apply_endpoint_reporting_scopes(db):
    for file in sorted((HERE/"endpoint-reporting-reviews").glob("*.json")):
        batch=json.loads(file.read_text(encoding="utf-8"))
        for profile in batch["scopes"]:
            row=dict(profile)
            slug=row.pop("slug")
            url=norm_url(row.pop("endpoint_url"))
            eid=db.execute("""
              SELECT endpoint_id FROM source_endpoints e JOIN sources s USING(source_id)
              WHERE s.slug=? AND e.endpoint_url=?
            """, (slug,url)).fetchone()
            if not eid:
                raise ValueError(f"Endpoint scope references an unknown exact route: {slug}, {url}")
            row.update(endpoint_id=eid[0])
            stamp=row.setdefault("reviewed_at",batch["as_of"])
            prior=db.execute("SELECT reviewed_at FROM endpoint_reporting_scopes WHERE endpoint_id=?",eid).fetchone()
            if not prior or stamp>prior[0]:
                insert(db,"endpoint_reporting_scopes",adapt("endpoint_reporting_scopes",row),("endpoint_id",))
            else:
                raise ValueError(f"Duplicate or out-of-order endpoint scope: {slug}, {url}")

def write_csv(path, cur):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("w",encoding="utf-8",newline="") as f:
        w=csv.writer(f,lineterminator="\n")
        w.writerow([c[0] for c in cur.description])
        w.writerows(tuple(v if v is not None else "" for v in row) for row in cur)

def validate(db):
    assert db.execute("PRAGMA foreign_keys").fetchone()[0]==1
    assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    assert not list(db.execute("PRAGMA foreign_key_check"))
    for sql in (
        "SELECT endpoint_id FROM endpoint_reporting_decisions WHERE review_date='' OR length(trim(decision_reason))=0",
        "SELECT endpoint_id FROM endpoint_reporting_decisions WHERE reporting_status='AVAILABLE' AND (permitted_facts IS NULL OR site_policy_url IS NULL OR route_evidence_url IS NULL OR credited_as IS NULL OR corroboration_rule IS NULL OR raw_persistence_seconds!=0)",
        "SELECT endpoint_url FROM endpoint_reporting_decisions GROUP BY endpoint_url HAVING count(*)<>1",
        "SELECT slug FROM sources WHERE production_eligible!=0",
        "SELECT slug FROM sources s WHERE verification_status='VERIFIED' AND NOT EXISTS (SELECT 1 FROM source_endpoints e WHERE e.source_id=s.source_id AND e.verification_status='VERIFIED')",
        "SELECT slug FROM sources s WHERE licensing_status IN ('APPROVED','APPROVED_WITH_CONDITIONS') AND NOT EXISTS (SELECT 1 FROM licensing_evidence l WHERE l.source_id=s.source_id AND l.review_conclusion=s.licensing_status)",
        "SELECT slug FROM fact_gathering_endpoints WHERE fact_gathering_status='AVAILABLE' AND (policy_url IS NULL OR verification_status!='VERIFIED')",
        "SELECT slug FROM sources s JOIN geographic_coverage g USING(source_id) WHERE g.center_latitude NOT BETWEEN -90 AND 90 OR g.center_longitude NOT BETWEEN -180 AND 180",
    ):
        bad=list(db.execute(sql))
        if bad: raise ValueError(f"Catalog QA failed: {sql}; {bad}")

def exports(db):
    write_local_news_by_state(db, HERE/"exports"/"local-news-by-state.csv")
    write_csv(HERE/"exports"/"endpoint-reporting-decisions.csv",db.execute("""
      SELECT * FROM endpoint_reporting_decisions ORDER BY slug,endpoint_url
    """))
    write_csv(HERE/"exports"/"fact-gathering.csv",db.execute("""
      SELECT d.slug,d.name,d.source_id,d.endpoint_id,d.endpoint_url,d.endpoint_type,
             d.full_workflow_status,d.verification_status,d.authentication_type,
             d.reporting_status AS fact_gathering_status,
             d.site_policy_url,d.route_evidence_url,d.review_date AS reviewed_at,d.permitted_facts,
             d.decision_reason AS fact_scope_and_conditions,d.minimum_refresh_seconds,
             d.raw_persistence_seconds AS raw_content_retention_limit_seconds,
             d.credited_as AS attribution_text,d.production_eligible
      FROM endpoint_reporting_decisions d
      ORDER BY CASE WHEN d.reporting_status='AVAILABLE' THEN 0 ELSE 1 END,d.slug,d.endpoint_url
    """))
    for table,base in MAP.items():
        write_csv(HERE/"exports"/(base+".csv"),db.execute(f"SELECT * FROM {table} ORDER BY 1,2"))
    write_csv(HERE/"exports"/"source-workflow-status.csv",db.execute("""
      SELECT s.slug,s.name,s.homepage_url,
        'Citation and independently verified facts assessed separately' AS editorial_status,
        s.verification_status AS endpoint_verification_status,s.licensing_status AS commercial_automation_status,
        CASE WHEN s.licensing_status IN ('APPROVED','APPROVED_WITH_CONDITIONS')
          THEN 'Full workflow: documented scoped rights; production stays off until implementation checks'
          WHEN s.licensing_status='REVIEW_REQUIRED' THEN 'Full workflow: not cleared; see separate automated fact-gathering status'
          ELSE 'Full workflow: do not ingest' END AS automation_disposition,
        CASE
          WHEN EXISTS (SELECT 1 FROM endpoint_reporting_decisions f WHERE f.source_id=s.source_id AND f.reporting_status='AVAILABLE') THEN 'AVAILABLE'
          WHEN EXISTS (SELECT 1 FROM fact_gathering_endpoints f WHERE f.source_id=s.source_id AND f.fact_gathering_status='REFERENCE_CORPUS_ONLY') THEN 'REFERENCE_CORPUS_ONLY'
          WHEN s.licensing_status IN ('PROHIBITED','PAID_ONLY','UNAVAILABLE') THEN 'NOT_AVAILABLE'
          WHEN NOT EXISTS (SELECT 1 FROM source_endpoints e WHERE e.source_id=s.source_id AND e.verification_status='VERIFIED') THEN 'NEEDS_VERIFICATION'
          ELSE 'REVIEW_REQUIRED'
        END AS automated_fact_gathering_status,
        (SELECT count(*) FROM endpoint_reporting_decisions f WHERE f.source_id=s.source_id AND f.reporting_status='AVAILABLE') AS available_fact_endpoints,
        s.production_eligible
      FROM sources s ORDER BY s.slug"""))
    write_csv(HERE/"licensing-review.csv",db.execute("""
        SELECT s.slug,s.name,s.licensing_status,le.evidence_url,le.review_notes
        FROM sources s LEFT JOIN licensing_evidence le USING(source_id)
        WHERE s.licensing_status='REVIEW_REQUIRED'
          AND (le.evidence_id IS NULL OR le.reviewed_at=(SELECT max(l2.reviewed_at) FROM licensing_evidence l2 WHERE l2.source_id=s.source_id))
          ORDER BY s.slug, le.evidence_url"""))
    write_csv(HERE/"coverage-gaps.csv",db.execute("""
        SELECT country_code,region_code,area,gap,verified_count AS verified_candidate_ownership_groups,next_action
        FROM (
          SELECT 'US' country_code,upper(code) region_code, name area,
            CASE WHEN size=0 THEN 'No endpoint-verified local candidate without a known prohibition'
              WHEN size=1 THEN 'Second ownership group not represented by current candidates'
              ELSE 'Municipality/county-level ownership and qualification still need audit' END gap,
            size verified_count,'Audit municipality/county sources and ownership; check postal and coverage evidence' next_action
          FROM (
            SELECT lower(json_extract(value,'$[0]')) code,json_extract(value,'$[1]') name,
               (SELECT count(DISTINCT lower(coalesce(s.parent_organization,s.publisher))) FROM geographic_coverage g JOIN sources s USING(source_id)
                JOIN source_categories sc USING(source_id) WHERE g.country_code='US'
                 AND g.region_code IN (upper(json_extract(value,'$[0]')), 'US-'||upper(json_extract(value,'$[0]')))
                 AND s.verification_status='VERIFIED' AND s.licensing_status NOT IN ('PROHIBITED','PAID_ONLY','UNAVAILABLE') AND sc.category_id='local-news') size FROM json_each(?)
          )
          UNION ALL
          SELECT '','','Category: '||category_name,'Below five endpoint-verified candidates without a known disqualifier',
                 num_verified,'Verify distinct candidate providers; separately review commercial workflow rights'
          FROM (
            SELECT c.category_name,COUNT(DISTINCT s.source_id) num_verified FROM categories c
            LEFT JOIN source_categories sc USING(category_id) LEFT JOIN sources s
              ON s.source_id=sc.source_id AND s.verification_status='VERIFIED'
              AND s.licensing_status NOT IN ('PROHIBITED','PAID_ONLY','UNAVAILABLE')
            WHERE c.category_id NOT IN ('local-news','regional-news') GROUP BY c.category_id
          ) WHERE num_verified<5
        ) ORDER BY country_code,region_code,area""",(json.dumps(STATES),)))
    n=lambda sql: db.execute(sql).fetchone()[0]
    counts=[("Unique sources cataloged",n("SELECT count(*) FROM sources")),
            ("Endpoint-verified sources",n("SELECT count(*) FROM sources WHERE verification_status='VERIFIED'"))]
    for status,name in [("APPROVED","Commercially approved"),("APPROVED_WITH_CONDITIONS","Conditionally approved"),
            ("REVIEW_REQUIRED","Licensing review required"),("PROHIBITED","Prohibited"),
            ("PAID_ONLY","Paid only"),("UNAVAILABLE","Unavailable")]:
        counts.append((name,n(f"SELECT count(*) FROM sources WHERE licensing_status='{status}'")))
    counts.append(("Endpoint verified, excluding known prohibited/paid/unavailable",n("SELECT count(*) FROM sources WHERE verification_status='VERIFIED' AND licensing_status NOT IN ('PROHIBITED','PAID_ONLY','UNAVAILABLE')")))
    counts.append(("Production eligible",n("SELECT count(*) FROM sources WHERE production_eligible=1")))
    counts.append(("Endpoint verified and documented scoped rights",n("SELECT count(*) FROM sources WHERE verification_status='VERIFIED' AND licensing_status IN ('APPROVED','APPROVED_WITH_CONDITIONS')")))
    lines=["# Research progress","","Counts are from the SQLite snapshot. Verified means usable data was checked, not clearance to use it commercially.","",
        "| Metric | Count |","|---|---:|",*(f"| {k} | {v} |" for k,v in counts),
        "","## Verified source coverage","",
        "Verified candidates exclude known prohibited, paid-only or unavailable workflows. Full-workflow rights and exact-route facts-only availability are separate, and neither enables production. The five-source floor excludes Local and Regional News, which have geographic goals instead.","",
        "| Segment | Verified candidates | With scoped full-workflow rights | With exact facts-only route | Below floor |","|---|---:|---:|---:|---:|"]
    for name,category,verified,cleared,facts in db.execute("""SELECT c.category_name,c.category_id,
        COUNT(DISTINCT CASE WHEN s.licensing_status NOT IN ('PROHIBITED','PAID_ONLY','UNAVAILABLE') THEN s.source_id END),
        COUNT(DISTINCT CASE WHEN s.licensing_status IN ('APPROVED','APPROVED_WITH_CONDITIONS') THEN s.source_id END),
        COUNT(DISTINCT CASE WHEN EXISTS (SELECT 1 FROM endpoint_reporting_decisions d
            WHERE d.source_id=s.source_id AND d.reporting_status='AVAILABLE') THEN s.source_id END)
        FROM categories c LEFT JOIN source_categories sc USING(category_id)
        LEFT JOIN sources s ON s.source_id=sc.source_id AND s.verification_status='VERIFIED'
        GROUP BY c.category_id ORDER BY c.category_name"""):
        gap = '—' if category in ('local-news','regional-news') else max(0,5-verified)
        lines.append(f"| {name} | {verified} | {cleared} | {facts} | {gap} |")
    lines += ["","See [faith source coverage](faith-coverage.md) for the daily scripture / news split. Geographic counts below reflect explicit evidence records and include all technically verified sources."]
    lines+=["","| Country / subdivision | Verified sources |","|---|---:|"]
    for row in db.execute("""SELECT g.country_code,coalesce(g.region_code,'(no subdivision)'),COUNT(DISTINCT g.source_id) FROM geographic_coverage g
                         JOIN sources s USING(source_id) WHERE s.verification_status='VERIFIED' GROUP BY g.country_code,g.region_code ORDER BY 1,2"""):
        lines.append(f"| {row[0]} / {row[1]} | {row[2]} |")
    lines+=["","## Structured endpoints","","| Provider | Endpoint | Status |","|---|---|---|"]
    for row in db.execute("""SELECT s.name, e.endpoint_url,e.verification_status FROM source_endpoints e JOIN sources s USING(source_id)
                          WHERE e.endpoint_type IN ('REST_API','JSON','DATASET') ORDER BY s.slug LIMIT 30"""):
        lines.append(f"| {row[0]} | <{row[1]}> | {row[2]} |")
    technical_nonblocked = n("SELECT count(*) FROM sources WHERE verification_status='VERIFIED' AND licensing_status NOT IN ('PROHIBITED','PAID_ONLY','UNAVAILABLE')")
    cleared_verified = n("SELECT count(*) FROM sources WHERE verification_status='VERIFIED' AND licensing_status IN ('APPROVED','APPROVED_WITH_CONDITIONS')")
    lines += ["","## Milestone 1 verification","","The initial verified discovery target is 100 distinct usable endpoint sources, excluding known prohibited, paid-only or unavailable workflows. This bar is separate from commercial-use clearance and production readiness.",
              f"- Endpoint verification: **{technical_nonblocked}/100** excluding known disqualifiers.",
              f"- Technically verified and supported by scoped commercial-use evidence: **{cleared_verified}**.",
              "- [Editorial citation vs. automated use](integration/editorial-use.md) · [Source-level status matrix](exports/source-workflow-status.csv).", ""]
    lines+=["","## Coverage gaps, blockers, next batch","", "See [coverage-gaps.csv](coverage-gaps.csv) and [licensing-review.csv](licensing-review.csv).",
             "Local ZIP and radius need evidence of an editorial footprint. Do not estimate these from the publisher’s office.",
             "Start with rural and smaller municipalities in Rhode Island and nearby states, classify actual editorial ownership, then continue across the United States.",
             "Before production use, implement evidenced conditions and validate them separately. No source in this research snapshot is production-enabled.",""]
    (HERE/"research-progress.md").write_text("\n".join(lines),encoding="utf-8")
    print(json.dumps(dict(counts),ensure_ascii=False))

STATES=[tuple(x.split(":",1)) for x in """AK:Alaska|AL:Alabama|AR:Arkansas|AZ:Arizona|CA:California|CO:Colorado|CT:Connecticut|DC:District of Columbia|DE:Delaware|FL:Florida|GA:Georgia|HI:Hawaii|IA:Iowa|ID:Idaho|IL:Illinois|IN:Indiana|KS:Kansas|KY:Kentucky|LA:Louisiana|MA:Massachusetts|MD:Maryland|ME:Maine|MI:Michigan|MN:Minnesota|MO:Missouri|MS:Mississippi|MT:Montana|NC:North Carolina|ND:North Dakota|NE:Nebraska|NH:New Hampshire|NJ:New Jersey|NM:New Mexico|NV:Nevada|NY:New York|OH:Ohio|OK:Oklahoma|OR:Oregon|PA:Pennsylvania|RI:Rhode Island|SC:South Carolina|SD:South Dakota|TN:Tennessee|TX:Texas|UT:Utah|VA:Virginia|VT:Vermont|WA:Washington|WI:Wisconsin|WV:West Virginia|WY:Wyoming""".split("|")]

def apply_licensing_audits(db):
    directory=HERE/"licensing-audits"
    if not directory.exists():
        return
    for file in sorted(directory.glob("*.json")):
        batch=json.loads(file.read_text(encoding="utf-8"))
        seen=set()
        rows=[]
        for a in batch["reviews"]:
            at=a.get("reviewed_at",batch["reviewed_at"])
            name=a["name"]
            if name in seen:
                raise ValueError(f"Duplicate licence review in {file}: {name}")
            seen.add(name)
            match=db.execute("SELECT source_id,slug,licensing_status,verification_status,updated_at FROM sources WHERE name=?",(name,)).fetchall()
            if len(match)!=1:
                raise ValueError(f"Expected exactly one source for {name}, found {len(match)}")
            sid,slug,before,verified,updated=match[0]
            status=adapt("licensing_evidence",{"review_conclusion":a["status"]})["review_conclusion"]
            policy=norm_url(a["evidence_url"],full=False)
            notes=a["notes"].strip()
            if not notes or not a["document_title"].strip():
                raise ValueError(f"Evidence and reasoning are required: {name}")
            fields=("license_name","commercial_use_allowed","automated_access_allowed","caching_allowed",
                "ai_processing_allowed","summary_distribution_allowed","attribution_required","attribution_text","maximum_retention_seconds")
            rights=adapt("licensing_evidence",{k:a[k] for k in fields if k in a})
            scoped=a.get("endpoint_urls",[])
            if not scoped and status in {"APPROVED","APPROVED_WITH_CONDITIONS"}:
                candidates=db.execute("SELECT endpoint_url FROM source_endpoints WHERE source_id=? AND verification_status='VERIFIED'",(sid,)).fetchall()
                if len(candidates)==1:
                    scoped=[candidates[0][0]]
                else:
                    raise ValueError(f"Approved scope must name the applicable verified endpoint(s): {name}")
            endpoint_ids=[]
            for url0 in scoped:
                url=norm_url(url0)
                row=db.execute("SELECT endpoint_id FROM source_endpoints WHERE source_id=? AND endpoint_url=? AND verification_status='VERIFIED'",(sid,url)).fetchone()
                if not row:
                    raise ValueError(f"Licensing scope names an unverified or absent endpoint: {name} {url}")
                endpoint_ids.append(row[0])
            if status in {"APPROVED","APPROVED_WITH_CONDITIONS"} and any(rights.get(k,"UNKNOWN") not in {"YES","CONDITIONAL"} for k in ("commercial_use_allowed","automated_access_allowed","ai_processing_allowed","summary_distribution_allowed")):
                raise ValueError(f"Permissions incomplete for conditional approval: {name}")
            for eid in endpoint_ids or [None]:
                secondary=[norm_url(u,full=False) for u in a.get("supporting_urls",[])]
                appendix=(" Supporting evidence: "+ " ; ".join(secondary)) if secondary else ""
                insert(db,"licensing_evidence",{"evidence_id":uid(sid,"licensing-audit",file.stem,policy,eid),
                     "source_id":sid,"endpoint_id":eid,"evidence_url":policy,"document_title":a["document_title"],
                     "reviewed_at":at,"review_conclusion":status,"review_notes":notes + appendix,"restrictions":notes,**rights},("evidence_id",),update=False)
                check_result={"APPROVED":"PASSED","APPROVED_WITH_CONDITIONS":"CONDITIONAL","PROHIBITED":"FAILED","PAID_ONLY":"FAILED","UNAVAILABLE":"INCONCLUSIVE"}.get(status,"INCONCLUSIVE")
                insert(db,"verification_history",{"verification_id":uid(sid,"licensing-audit-check",file.stem,policy,eid),
                   "source_id":sid,"endpoint_id":eid,"checked_at":at,"check_type":"LICENSING",
                   "result":check_result,"evidence_url":policy,"notes":notes},update=False)
            revisit=(datetime.fromisoformat(at)+timedelta(days=30 if status=="REVIEW_REQUIRED" else 90)).isoformat(timespec="seconds").replace("+00:00","Z")
            db.execute("""UPDATE sources SET licensing_status=?,updated_at=?,
                          next_review_at=max(?,coalesce(last_verified_at,?)),production_eligible=0
                          WHERE source_id=?""",(status,max(updated,at),revisit,at,sid))
            rows.append((slug,name,before,status,verified,at,policy,a["document_title"], "; ".join(a.get("supporting_urls",[])),
                 rights.get("license_name",""),rights.get("commercial_use_allowed","UNKNOWN"),rights.get("automated_access_allowed","UNKNOWN"),
                 rights.get("caching_allowed","UNKNOWN"),rights.get("ai_processing_allowed","UNKNOWN"),
                 rights.get("summary_distribution_allowed","UNKNOWN"),rights.get("attribution_required","UNKNOWN"),
                 rights.get("attribution_text",""),notes))
        if "expected_sources" in batch and len(rows)!=batch["expected_sources"]:
            raise ValueError(f"Incomplete audit {file}: {len(rows)} / {batch['expected_sources']}")
        out=HERE/"exports"/(file.stem+"-licensing-audit.csv")
        with out.open("w",encoding="utf-8",newline="") as f:
            w=csv.writer(f,lineterminator="\n")
            w.writerow(("slug","name","prior_licensing_status","licensing_status","verification_status","reviewed_at",
                        "evidence_url","document_title","supporting_urls","license_name","commercial_use_allowed","automated_access_allowed",
                        "caching_allowed","ai_processing_allowed","summary_distribution_allowed","attribution_required","attribution_text","finding"))
            w.writerows(sorted(rows))
        if batch.get("write_readme"):
            import collections
            totals=collections.Counter(r[3] for r in rows)
            changes=[r for r in rows if r[2]!=r[3]]
            lines=["# Source licensing audit","",
                f"Reviewed **{len(rows)}** source records in the catalog snapshot published at `{batch['baseline_commit']}`. All production flags are off.","",
                "The audit addresses the combined workflow of free access, permitted retrieval, temporary storage, AI analysis, original summaries and commercial audio, with attribution and rate controls. Licensed or technically accessible does not mean all content from that publisher is cleared. No new feed probes or production enables were performed in this pass. Policy links and the scoped rationale are preserved per source.","",
                "| Status | Sources |","|---|---:|"]
            for item in ("APPROVED","APPROVED_WITH_CONDITIONS","REVIEW_REQUIRED","PROHIBITED","PAID_ONLY","UNAVAILABLE"):
                lines.append(f"| {item} | {totals[item]} |")
            lines += ["",f"[Full source-by-source review and rights matrix](exports/{out.name})","","## Changed classifications","","| Source | Prior | Audit | Policy |","|---|---|---|---|"]
            for r in sorted(changes):
                lines.append(f"| {r[1]} | {r[2]} | {r[3]} | [Official evidence]({r[6]}) |")
            if not changes:
                lines.append("| No classification changes | | | |")
            lines += ["","## Reading the results","",
                "- REVIEW_REQUIRED includes apparently useful sources for which no official terms were found, terms could not be inspected, or the exact endpoint/content conditions remain unclear. It is not an accusation of infringement or a ban.",
                "- PROHIBITED means the intended workflow is excluded by terms as offered, absent separate permission. It is not a claim that independently gathered facts cannot be reported.",
                "- CONDITIONAL scope is not blanket publisher permission, and a broad open license may support adaptation without mentioning AI explicitly. Use only the documented content and access route; verify technical protections and restrictions before any production enable.",
                "- Municipal public-records access and a published RSS URL are not commercial licences. Copyright, automated-access rules and reuse permissions were treated separately.",
                "- For the next batch, close the most useful rights gaps and continue looking for substitutes with explicit open-data access and terms. Do not fetch restricted content, contact publishers, or enable any source as part of this audit.",""]
            (out.with_suffix(".md")).write_text("\n".join(lines),encoding="utf-8")

def export_licensing_summary(db):
    """Summarize current classifications, not a historical audit batch."""
    status_rows = db.execute("""
      SELECT licensing_status, count(*),
             sum(CASE WHEN verification_status='VERIFIED' THEN 1 ELSE 0 END)
      FROM sources GROUP BY licensing_status
    """)
    columns = {status: (total, verified) for status, total, verified in status_rows}
    order = ("APPROVED", "APPROVED_WITH_CONDITIONS", "REVIEW_REQUIRED", "PROHIBITED", "PAID_ONLY", "UNAVAILABLE")
    total = sum(row[0] for row in columns.values())
    verified = sum(row[1] for row in columns.values())
    cleared = sum(columns.get(status, (0, 0))[1] for status in order[:2])
    enabled = db.execute("SELECT count(*) FROM sources WHERE production_eligible=1").fetchone()[0]
    fact_sources,fact_endpoints = db.execute("""
      SELECT count(DISTINCT source_id),count(*) FROM endpoint_reporting_decisions WHERE reporting_status='AVAILABLE'
    """).fetchone()
    lines = [
        "# Source licensing audit", "",
        "This summary is generated from the current SQLite catalog. Historical batch decisions are linked separately below.", "",
        f"**{total}** sources cataloged; **{verified}** endpoint-verified; **{cleared}** endpoint-verified with documented scoped commercial rights; **{enabled}** production-enabled.", "",
        f"**{fact_sources}** source providers have **{fact_endpoints}** verified endpoints available for [automated fact gathering](exports/endpoint-reporting-decisions.csv) under documented conditions. This separate count does not authorize verbatim reproduction or enable production.", "",
        "| Licensing status | All sources | Endpoint-verified sources |",
        "|---|---:|---:|",
    ]
    for status in order:
        n, v = columns.get(status, (0, 0))
        lines.append(f"| {status} | {n} | {v} |")
    lines += [
        "", "## How to read the results", "",
        "- Endpoint verification confirms usable data was checked. It does not authorize automated retrieval, caching, AI analysis or commercial audio distribution.",
        "- APPROVED_WITH_CONDITIONS applies only to the documented endpoint, fields, content and conditions. Verify controls and visible credits before production use.",
        "- REVIEW_REQUIRED means evidence is insufficient for Briefsona's automated workflow, not that original reporting or citation is automatically prohibited.",
        "- PROHIBITED excludes the reviewed workflow as offered. It does not prevent independent reporting of uncopyrightable facts.",
        "", "## Current source-by-source records", "",
        "- [Source workflow status](exports/source-workflow-status.csv)",
        "- [Fact-gathering workflow and safeguards](integration/automated-fact-gathering.md)",
        "- [Endpoint-specific licensing evidence](exports/licensing_evidence.csv)",
        "- [Open licensing reviews](licensing-review.csv)",
        "- [Credits for approved scopes](exports/source-credits.csv)",
        "- [Faith sources and edition-level restrictions](faith-coverage.md)",
        "", "## Historical audit batches", "",
    ]
    for audit in sorted((HERE/"exports").glob("*-licensing-audit.csv")):
        label = audit.name.removesuffix("-licensing-audit.csv")
        detail = audit.with_suffix(".md")
        suffix = f" · [Audit narrative](exports/{detail.name})" if detail.exists() else ""
        lines.append(f"- [{label}](exports/{audit.name}){suffix}")
    (HERE/"licensing-audit.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def export_source_credits(db):
    template=HERE/"integration"/"credit-templates.json"
    if not template.exists():
        return
    data=json.loads(template.read_text(encoding="utf-8"))
    if data["schema_version"]!=1:
        raise ValueError("Unsupported source credit template version")
    records=[]
    for slug,t in sorted(data["credits"].items()):
        row=db.execute("SELECT source_id,name,licensing_status,verification_status,production_eligible,notes FROM sources WHERE slug=?",(slug,)).fetchone()
        if not row:
            raise ValueError(f"Unknown credit source: {slug}")
        sid,name,status,verification,eligible,notes=row
        if status not in {"APPROVED","APPROVED_WITH_CONDITIONS"} or verification!="VERIFIED" or eligible:
            continue
        evidence=db.execute('''SELECT e.endpoint_url,l.evidence_url,l.license_name,l.reviewed_at,l.review_notes
            FROM licensing_evidence l JOIN source_endpoints e ON e.endpoint_id=l.endpoint_id
            WHERE l.source_id=? AND e.verification_status='VERIFIED' AND l.review_conclusion=?
              AND l.reviewed_at=(SELECT max(reviewed_at) FROM licensing_evidence WHERE source_id=?)
            ORDER BY e.endpoint_url''',(sid,status,sid)).fetchall()
        if not evidence:
            continue
        if not all(t.get(k) for k in ("spoken_attribution","display_credit","source_url","publisher_attribution","usage_notes")):
            raise ValueError(f"Incomplete credit template: {slug}")
        item={
            "source_id":sid,"slug":slug,"name":name,"licensing_status":status,
            "catalog_label":"USABLE_WITH_MENTION" if status=="APPROVED_WITH_CONDITIONS" else "APPROVED_WITH_EDITORIAL_MENTION",
            "production_eligible":False,"briefsona_spoken_mention_required":True,"briefsona_visible_credit_required":True,
            "require_story_or_dataset_url":True,**t,
            "licensed_endpoints":[dict(endpoint_url=url,policy_url=policy,license_name=lic,reviewed_at=at,scope=scope)
                for url,policy,lic,at,scope in evidence]
        }
        records.append(item)
        if not notes or "Usable with mention" not in notes:
            extra=("Briefsona catalog label: Usable with mention (spoken source and visible full credit; research only)."
                   if status=="APPROVED_WITH_CONDITIONS" else
                   "Briefsona catalog label: Approved; spoken mention and visible credit are editorial requirements, not licence conditions.")
            db.execute("UPDATE sources SET notes=? WHERE source_id=?",((notes+" " if notes else "")+extra,sid))
    out=HERE/"exports"
    metadata={"schema_version":1,"purpose":"Research catalog handoff only, not a production allowlist.",
              "publication_rules":{"mention":"On first substantive use in the episode, attribute the claim to the recorded source without implying endorsement.",
                "credit":"Render visible per-episode source credits. Keep registry in code but do not substitute source-code-only credits for user-facing attribution.",
                "item_url":"Fill with the canonical underlying item URL or the documented dataset and record identifier.",
                "when_required_data_missing":"Do not use the item in an edition if required attribution or factual context cannot be supplied.",
                "training":"No model training, raw content archiving, or vendor reuse permissions inferred.",
                "enablement":"Implement and verify scope, credits, cache/AI safeguards and endpoint readiness separately; production remains off."},
              "sources":records}
    (out/"source-credits.json").write_text(json.dumps(metadata,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    fields=("source_id","slug","name","licensing_status","catalog_label","spoken_attribution","display_credit","source_url",
            "publisher_attribution","license_url","item_fields","usage_notes","require_story_or_dataset_url","production_eligible","licensed_endpoints")
    with (out/"source-credits.csv").open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore",lineterminator="\n"); w.writeheader()
        for item in records:
            w.writerow({**item,"item_fields":"; ".join(item["item_fields"]),
               "licensed_endpoints":"; ".join(e["endpoint_url"] for e in item["licensed_endpoints"])})

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--validate-only",action="store_true")
    parser.add_argument("--lookup-endpoint", metavar="URL", help="Look up an exact cataloged URL without fetching it")
    args=parser.parse_args()
    if args.lookup_endpoint:
        if args.validate_only:
            parser.error("--lookup-endpoint and --validate-only cannot be combined")
        try:
            url=norm_url(args.lookup_endpoint)
        except ValueError:
            print(json.dumps({"reporting_status":"INVALID_OR_CREDENTIAL_URL","automatic_retrieval":False}))
            return
        with sqlite3.connect(f"file:{SOURCE_DB}?mode=ro",uri=True) as db:
            db.row_factory=sqlite3.Row
            row=db.execute("SELECT * FROM endpoint_reporting_decisions WHERE endpoint_url=?",(url,)).fetchone()
            result=dict(row) if row is not None else {"reporting_status":"UNREVIEWED_URL","automatic_retrieval":False}
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return
    if args.validate_only:
        db=sqlite3.connect(SOURCE_DB)
        db.execute("PRAGMA foreign_keys=ON")
        validate(db)
        return
    dest=SOURCE_DB.with_suffix(".tmp")
    dest.unlink(missing_ok=True)
    db=sqlite3.connect(dest)
    db.executescript((HERE/"schema.sql").read_text(encoding="utf-8"))
    db.execute("PRAGMA foreign_keys=ON")
    seen=set()
    area_members={}
    for f in sorted((HERE/"inputs").glob("*.json")):
        document=json.loads(f.read_text(encoding="utf-8"))
        records = document if isinstance(document,list) else document["records"]
        for record in records:
            slug=record["source"].get("slug") or slugify(record["source"]["name"])
            if slug in seen: raise ValueError(f"Duplicate source: {slug} (in {f})")
            seen.add(slug)
            stamp=record.get("as_of") or (document.get("as_of") if isinstance(document,dict) else None)
            if not stamp: raise ValueError(f"{slug}: missing batch or record as_of timestamp")
            ingest(db,record,stamp)
        if records and isinstance(document,dict):
            research_area=document.get("research_area",f.stem)
            area_members[research_area]=[uid("source",r["source"].get("slug") or slugify(r["source"]["name"])) for r in records]
            decisions=[r["source"].get("licensing_status","REVIEW_REQUIRED").upper() for r in records]
            insert(db,"research_progress",{"task_id":uid("research",research_area),
                    "research_area":research_area,"priority":document.get("priority",1),
                    "status":document.get("status","IN_PROGRESS"),
                    "sources_discovered":len(records),
                    "sources_verified":sum(r["source"].get("verification_status","").upper()=="VERIFIED" for r in records),
                    "sources_approved":sum(v in {"APPROVED","APPROVED_WITH_CONDITIONS"} for v in decisions),
                    "sources_requiring_review":decisions.count("REVIEW_REQUIRED"),
                    "last_updated_at":document["as_of"],
                    "next_action":document.get("next_action","Verify the next identified coverage gaps."),
                    "blocker":document.get("blocker")}, ("task_id",))
    apply_licensing_audits(db)
    apply_fact_gathering_reviews(db)
    apply_endpoint_reporting_scopes(db)
    for batch in sorted((HERE / "preview-reviews").glob("*.json")):
        for row in json.loads(batch.read_text(encoding="utf-8")):
            endpoint = db.execute(
                "select endpoint_id from source_endpoints where endpoint_url = ?",
                (row["endpoint_url"],),
            ).fetchall()
            if len(endpoint) != 1:
                raise ValueError(f"Preview review must match one exact route: {row['endpoint_url']}")
            db.execute(
                "insert into preview_endpoint_reviews values (?, ?, ?, ?, ?, ?, ?)",
                (endpoint[0][0], row["reviewed_at"], row["policy_finding"],
                 row["evidence_url"], row["notes"], row.get("fact_evidence_url"),
                 json.dumps(row["scope"]) if row.get("scope") is not None else None),
            )
    export_source_credits(db)
    for area, ids in area_members.items():
        if not ids: continue
        statuses=[db.execute("SELECT licensing_status,updated_at FROM sources WHERE source_id=?",(sid,)).fetchone() for sid in ids]
        db.execute("""UPDATE research_progress SET sources_approved=?,sources_requiring_review=?,last_updated_at=max(last_updated_at,?) WHERE research_area=?""",
                   (sum(s[0] in {"APPROVED","APPROVED_WITH_CONDITIONS"} for s in statuses),
                    sum(s[0]=="REVIEW_REQUIRED" for s in statuses),max(s[1] for s in statuses),area))
    validate(db)
    db.commit()
    exports(db)
    export_licensing_summary(db)
    db.close()
    dest.replace(SOURCE_DB)

if __name__=="__main__":
    main()
