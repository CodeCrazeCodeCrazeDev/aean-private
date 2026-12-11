"""real-world-metadata-audit-v1 -- metadata-first dataset eligibility audit.

The audit retrieves public metadata, documentation indexes and access pages only.
It never accepts terms, creates accounts, downloads restricted microdata or treats
technical reachability as permission. Large metadata payloads are parsed in memory;
only compact extracted evidence is written.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

from ops.research_resources import atomic_write_json, resource_snapshot

UA = "AEAN research metadata audit (public metadata only)"
AUDIT_SCHEMA = "real-world-metadata-audit-v1"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def strip_html(text: str) -> str:
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text))).strip()


def json_loads_tolerant(body: bytes):
    text = body.decode("utf-8", "replace")
    candidates = [text, re.sub(r"[\x00-\x1f]", " ", text)]
    last_error = None
    for candidate in candidates:
        try:
            return json.loads(candidate)
        except json.JSONDecodeError as exc:
            last_error = exc
            try:
                obj, end = json.JSONDecoder().raw_decode(candidate)
                if isinstance(obj, (dict, list)):
                    return obj
            except json.JSONDecodeError:
                pass
    raise last_error


def fetch(url: str, *, timeout: int = 25, attempts: int = 3,
          max_bytes: int | None = None) -> dict:
    headers = {"User-Agent": UA,
               "Accept": "application/json,text/html,application/xml,text/xml,*/*"}
    last = {"ok": False, "url": url, "error": "not attempted"}
    for attempt in range(attempts):
        try:
            req = urllib.request.Request(url, headers=headers)
            started = time.perf_counter()
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read() if max_bytes is None else resp.read(max_bytes + 1)
                truncated = bool(max_bytes and len(body) > max_bytes)
                if truncated:
                    body = body[:max_bytes]
                return {
                    "ok": True, "status": int(resp.status), "url": url,
                    "final_url": resp.geturl(),
                    "content_type": resp.headers.get("content-type"),
                    "bytes": len(body), "truncated": truncated,
                    "sha256": sha256_bytes(body),
                    "elapsed_seconds": round(time.perf_counter() - started, 3),
                    "body": body,
                }
        except urllib.error.HTTPError as exc:
            last = {"ok": False, "status": int(exc.code), "url": url,
                    "final_url": exc.geturl(), "error": f"HTTP {exc.code}",
                    "body_preview": exc.read(300).decode("utf-8", "replace")[:240]}
        except Exception as exc:
            last = {"ok": False, "url": url,
                    "error": f"{type(exc).__name__}: {exc}"}
        if attempt + 1 < attempts:
            time.sleep(1.5 * (attempt + 1))
    return last


def public_response(meta: dict) -> dict:
    out = {k: v for k, v in meta.items() if k not in ("body", "json")}
    if "json" in meta:
        out["json_parse_ok"] = True
    return out


def fetch_json(url: str, *, timeout: int = 35, attempts: int = 4) -> dict:
    last = None
    for attempt in range(attempts):
        resp = fetch(url, timeout=timeout, attempts=1)
        if resp.get("ok"):
            try:
                resp["json"] = json_loads_tolerant(resp["body"])
                return resp
            except json.JSONDecodeError as exc:
                resp["json_error"] = str(exc)
        last = resp
        if attempt + 1 < attempts:
            time.sleep(1.5 * (attempt + 1))
    return last or {"ok": False, "url": url, "error": "not attempted"}


def xml_texts(body: bytes) -> dict:
    root = ET.fromstring(body)
    texts = {}
    for elem in root.iter():
        tag = elem.tag.rsplit("}", 1)[-1]
        if elem.text and elem.text.strip():
            texts.setdefault(tag, []).append(elem.text.strip())
    return texts


def valid_count(var: dict):
    for stat in var.get("var_sumstat", []) or []:
        if stat.get("type") == "vald":
            try:
                return int(float(stat.get("value")))
            except (TypeError, ValueError):
                return stat.get("value")
    return None


def var_text(var: dict) -> str:
    return " ".join(str(var.get(k) or "") for k in
                    ("name", "labl", "var_qstn_qstnlit")).lower()


def compact_var(var: dict) -> dict:
    return {"file_id": var.get("file_id"), "name": var.get("name"),
            "label": var.get("labl"),
            "valid_observations_metadata": valid_count(var)}


def select_vars(variables: list[dict], pattern: str, limit: int = 120) -> list[dict]:
    rx = re.compile(pattern, re.I)
    return [compact_var(v) for v in variables if rx.search(var_text(v))][:limit]


def wb_field_mapping(meta: dict, study_key: str) -> dict:
    variables = meta.get("variables", []) or []
    if study_key == "kenya_get_ahead_1985":
        entity = r"(^|\W)(r1_respondent_id|respid|respondent_id|round|market1|market_id|mkt|marketid|ss_date|start_date|end_date|submissiondate)(\W|$)"
        assignment = r"(^|_)(treatedmarket|treated|treattype|newinttreat|anymentoringattend|totalmentoring|total_groupmentoring|r1_mentored|r1_mentor_spill)(_|$)"
        decision = r"(sec4_10|sec4_11|sec5_26|sec5_29|sec7_1a|sec7_5a|sec7_6_|sec7_10_|sec7_11_|sec7_13_|sec7_22_|sec2_4|sec3_1|sec3_5|q20_pay_training_fee|q21_interest)"
        outcome = r"(stillinbiz|ownbiz|numemployees|sec5_4_|sec5_5_|sec5_7|sec5_8|sec5_9|q14_sales|q15_typicalsales|q16_profit|salesweek|profitsweek|business_operational)"
    else:
        entity = r"(^|\W)(id_entreprise|group|entrepreneur_id|firm_id)(\W|$)"
        assignment = r"(^|\W)(group|treatment|treat|assignment)(\W|$)"
        decision = r"(^q70$|^q70a|^q92$|^q93$|^q94a|^q167|p4q12|p4q16|p5q11|nouvelle|nouveaux|emprunt|decision)"
        outcome = r"(profit|ventes|sales|revenu|employee|employe|personnel|invent|stock|survie|ferme|fermeture|q85|p4q21|p4q32|p5q8c)"
    return {
        "entity_temporal_linkage_candidates": select_vars(variables, entity),
        "randomized_assignment_or_treatment_candidates": select_vars(variables, assignment),
        "decision_or_action_like_candidates": select_vars(variables, decision),
        "outcome_candidates": select_vars(variables, outcome),
        "variable_count_metadata": len(variables),
    }


def assess_worldbank(study_id: int, study_key: str) -> dict:
    meta_url = f"https://microdata.worldbank.org/metadata/export/{study_id}/json"
    access_url = f"https://microdata.worldbank.org/catalog/{study_id}/get-microdata"
    meta_resp = fetch_json(meta_url, timeout=35)
    access_resp = fetch(access_url, attempts=2, max_bytes=250000)
    out = {"metadata_endpoint": meta_url,
           "metadata_response": public_response(meta_resp),
           "access_endpoint": access_url,
           "access_response": public_response(access_resp)}
    if meta_resp.get("json") is not None:
        meta = meta_resp["json"]
        desc = meta.get("study_desc", {})
        title_stmt = desc.get("title_statement", {})
        use = (desc.get("data_access", {}) or {}).get("dataset_use", {}) or {}
        info = desc.get("study_info", {}) or {}
        out.update({
            "title": title_stmt.get("title"),
            "idno": title_stmt.get("idno"),
            "license_terms_extracted": {
                "conditions": use.get("conditions"),
                "confidentiality_declaration": [x.get("txt") for x in use.get("conf_dec", []) or [] if isinstance(x, dict)],
                "citation_requirement": use.get("cit_req"),
                "disclaimer": use.get("disclaimer"),
            },
            "neural_training_permission": "not_explicitly_named; at most conditional research use subject to operator/legal review",
            "commercial_downstream_use": "not_permitted_by_metadata_research_only_terms",
            "redistribution_permission": "not_granted_in_extracted_terms",
            "study_info": {
                "abstract": info.get("abstract"),
                "time_periods": info.get("time_periods") or info.get("coll_dates"),
                "analysis_unit": info.get("analysis_unit"),
                "universe": info.get("universe"),
                "data_kind": info.get("data_kind"),
                "notes": info.get("notes"),
            },
            "data_files": [{k: f.get(k) for k in ("file_id", "file_name", "description", "case_count", "var_count")}
                           for f in meta.get("data_files", []) or []],
            "field_mapping": wb_field_mapping(meta, study_key),
        })
    if access_resp.get("ok"):
        text = strip_html(access_resp["body"].decode("utf-8", "replace"))
        out["access_page_evidence"] = {
            "login_required_text_present": "Login to access data" in text,
            "register_required_text_present": "register for a free account" in text.lower(),
            "excerpt": text[:700],
        }
    out["eligibility_assessment"] = {
        "microdata_downloaded": False,
        "verified_eligible_decisions_toward_frozen_gate": 0,
        "verified_eligible_ventures_toward_frozen_gate": 0,
        "randomized_assignments_are_not_founder_decisions": True,
        "decision_schema_status": "metadata has reported practices/events but no verified explicit dated decision records with alternatives",
        "reason_not_counted": "survey responses and randomized treatment assignments are not venture-operator dated decisions with documented alternatives and linked outcomes; row-level schema/license review remains incomplete",
    }
    return out


def assess_psed() -> dict:
    base = "https://pcms.icpsr.umich.edu/pcms/api/1.0"
    dc_url = base + "/oai/studies?" + urllib.parse.urlencode({"verb": "GetRecord", "metadataPrefix": "oai_dc", "identifier": "38154"})
    ddi_url = base + "/oai/studies?" + urllib.parse.urlencode({"verb": "GetRecord", "metadataPrefix": "oai_ddi25", "identifier": "38154", "version": "V1"})
    study_url = base + "/studies/38154"
    files_url = base + "/studies/38154/files"
    terms_url = "https://www.icpsr.umich.edu/sites/icpsr/about/policies/terms-of-use"
    responses = {
        "oai_dc": fetch(dc_url), "oai_ddi25": fetch(ddi_url),
        "study_api": fetch_json(study_url), "files_api": fetch_json(files_url),
        "terms_page": fetch(terms_url, attempts=2, max_bytes=150000),
    }
    out = {"endpoints": {"oai_dc": dc_url, "oai_ddi25": ddi_url, "study_api": study_url, "files_api": files_url, "terms_page": terms_url},
           "responses": {k: public_response(v) for k, v in responses.items()}}
    if responses["oai_ddi25"].get("ok"):
        texts = xml_texts(responses["oai_ddi25"]["body"])
        out["ddi_extract"] = {"title": (texts.get("titl") or [None])[0],
                              "copyright_metadata_record": (texts.get("copyright") or [None])[0],
                              "access_notes": texts.get("notes", []),
                              "data_type": texts.get("dataKind", [])}
    if responses["oai_dc"].get("ok"):
        texts = xml_texts(responses["oai_dc"]["body"])
        out["oai_dc_extract"] = {"title": (texts.get("title") or [None])[0],
                                 "description": (texts.get("description") or [None])[0],
                                 "coverage": texts.get("coverage", []),
                                 "type": (texts.get("type") or [None])[0]}
    if responses["study_api"].get("json") is not None:
        study = responses["study_api"]["json"]
        metadata = study.get("metadata", {}) or {}
        out["study_api_extract"] = {
            "project_title": study.get("projectTitle"), "doi": study.get("doi"),
            "publish_status": metadata.get("publishStatus"), "notes_html": study.get("notes"),
            "restricted_data_types": study.get("restrictedDataTypes"),
            "analysis_unit": metadata.get("analysisUnit"), "kind_of_data": metadata.get("kindOfData"),
            "time_method": metadata.get("timeMeth"), "time_periods": metadata.get("timePeriods"),
            "collection_mode": metadata.get("collectionMode"), "weights": metadata.get("weights"),
            "purpose_text": strip_html(str(metadata.get("purpose") or "")),
            "study_design_text": strip_html(str(metadata.get("studyDesign") or "")),
            "sample_procedure": strip_html(str(metadata.get("sampProc") or "")),
            "variable_description_empty": not bool(metadata.get("variableDescription")),
        }
    if responses["files_api"].get("json") is not None:
        files = responses["files_api"]["json"]
        datasets = []
        for ds in files:
            entries = [{k: f.get(k) for k in ("fileName", "fileContent", "fileFormat", "fileSize", "fileSizeCompressed", "recCount", "varCount", "maxRecLen", "publicContent", "downloadable", "disclosureRisk")}
                       for f in ds.get("files", []) or []]
            datasets.append({"identifier": ds.get("identifier"), "title": ds.get("title"), "fileSize": ds.get("fileSize"), "bundles": ds.get("bundles"), "files": entries})
        out["dataset_file_index"] = datasets
        data_files = [f for ds in datasets for f in ds["files"] if f.get("fileContent") == "Data"]
        out["scale_metadata_verified_from_file_index"] = {
            "record_counts": sorted({f.get("recCount") for f in data_files if f.get("recCount")}),
            "variable_counts": sorted({f.get("varCount") for f in data_files if f.get("varCount")}),
            "data_public_content_values": sorted({str(f.get("publicContent")) for f in data_files}),
            "codebook_public_content_values": sorted({str(f.get("publicContent")) for ds in datasets for f in ds["files"] if f.get("fileContent") == "Codebook"}),
        }
    if responses["terms_page"].get("ok"):
        text = strip_html(responses["terms_page"]["body"].decode("utf-8", "replace")).lower()
        out["terms_extract"] = {
            "research_or_statistical_only": "solely for research or statistical purposes" in text,
            "redistribution_restricted": "redistribut" in text and "written agreement" in text,
            "citation_required": "recommended bibliographic citation" in text,
        }
    out["license_assessment"] = {
        "dataset_access": "member institution account or nonmember access process required; no account/terms acceptance attempted",
        "metadata_license": "ICPSR metadata record licensed CC BY-NC 3.0 US per DDI export",
        "neural_training_permission": "unresolved; dataset terms limit use to research/statistical purposes and require operator/legal review",
        "commercial_downstream_use": "not_permitted_or_unresolved_under_research_statistical_terms; operator/legal review required",
        "redistribution_permission": "prohibited_without_written_icpsr_agreement",
    }
    out["eligibility_assessment"] = {
        "microdata_downloaded": False,
        "verified_eligible_decisions_toward_frozen_gate": 0,
        "verified_eligible_ventures_toward_frozen_gate": 0,
        "reported_scale_upper_bound": {"nascent_ventures": 3910, "ventures_with_outcome_data": 2541, "harmonized_startup_activity_types": 18, "variables_in_public_use_file_index": 584},
        "decision_schema_status": "variable-level schema not yet extracted; activities are not automatically decisions under frozen exclusion",
        "reason_not_counted": "member access/terms acceptance, variable-level schema extraction, temporal linkage, privacy review and independent review are incomplete",
    }
    return out


def assess_causee() -> dict:
    urls = {"eprints": "https://eprints.qut.edu.au/49327/",
            "research_data_finder": "https://researchdatafinder.qut.edu.au/display/q62",
            "ardc": "https://researchdata.edu.au/causee-comprehensive-australian-interview-data/14148"}
    responses = {"eprints_landing": fetch(urls["eprints"], max_bytes=150000),
                 "research_data_finder": fetch(urls["research_data_finder"], attempts=2, max_bytes=150000),
                 "ardc_landing": fetch(urls["ardc"], attempts=2, max_bytes=150000)}
    out = {"endpoints": urls,
           "responses": {k: public_response(v) for k, v in responses.items()},
           "overlap_with_psed": {"exact_overlap": True,
                                  "evidence": "PSED harmonized corpus metadata names Australia (CAUSEE) as one of five cohorts",
                                  "duplicate_counting_rule": "never count CAUSEE rows independently when present in PSED harmonized data"}}
    if responses["eprints_landing"].get("ok"):
        raw = responses["eprints_landing"]["body"].decode("utf-8", "replace")
        text = strip_html(raw)
        attachments = []
        for m in re.finditer(r"<a\b[^>]*href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", raw, re.I | re.S):
            label = strip_html(m.group(2))
            href = html.unescape(m.group(1))
            if any(tok in (label + href).lower() for tok in ("causee", "wave", "dataset", "handbook", "citation")):
                attachments.append({"label": label, "href": href})
        idx = text.find("Description")
        out["eprints_extract"] = {"copyright_owner_present": "Copyright 2012 Australian Centre for Entrepreneurship Research" in text,
                                  "description_excerpt": text[idx:idx + 1600] if idx >= 0 else text[:1600],
                                  "attachment_links": attachments[:80]}
    if responses["research_data_finder"].get("ok"):
        text = strip_html(responses["research_data_finder"]["body"].decode("utf-8", "replace"))
        idx = text.lower().find("licence & rights")
        out["research_data_finder_extract"] = {"copyright_2012_present": "Copyright 2012" in text,
                                                "access_other_present": "Access: Other" in text,
                                                "collaborative_access_note_present": "collaborative agreements" in text.lower(),
                                                "licence_rights_excerpt": text[max(0, idx - 100):idx + 1000] if idx >= 0 else ""}
    out["license_assessment"] = {
        "dataset_access": "public files are advertised by QUT ePrints, but exact reuse license is not explicit in accessible metadata",
        "neural_training_permission": "unresolved; copyright ownership and open-access wording do not by themselves establish machine-learning training permission",
        "commercial_downstream_use": "unresolved_not_granted; operator/legal review required",
        "redistribution_permission": "not_granted_in_accessible_metadata",
    }
    out["eligibility_assessment"] = {
        "microdata_downloaded": False,
        "verified_eligible_decisions_toward_frozen_gate": 0,
        "verified_eligible_ventures_toward_frozen_gate": 0,
        "reported_scale_upper_bound": {"qualifying_cases": 1412, "random_nascent_firms": 625, "random_young_firms": 559, "waves": 5},
        "decision_schema_status": "questionnaire/handbook indicate startup activities and outcomes; exact machine-readable field mapping not yet extracted",
        "reason_not_counted": "license/right-to-use ambiguity, schema extraction, duplicate overlap with PSED, temporal linkage, privacy review and independent review remain incomplete",
    }
    return out


def audit() -> dict:
    started = time.perf_counter()
    return {
        "schema": AUDIT_SCHEMA,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "public metadata/documentation/access-page audit only; no restricted microdata acquisition",
        "resource_snapshot_before": resource_snapshot(),
        "sources": {
            "psed_five_cohort_icpsr38154": assess_psed(),
            "worldbank_kenya_get_ahead_1985": assess_worldbank(1985, "kenya_get_ahead_1985"),
            "worldbank_togo_personal_initiative_2860": assess_worldbank(2860, "togo_personal_initiative_2860"),
            "causee_qut_2012": assess_causee(),
        },
        "cross_source_duplicate_rules": [
            "CAUSEE Australia is one PSED harmonized cohort; do not count it twice",
            "World Bank Kenya GET Ahead may overlap conceptually with the AEA/ICPSR replication corpus; hash-match files before any merge",
            "same venture outcomes may not be duplicated across multiple activity rows to inflate decision counts",
        ],
        "overall_eligibility_summary": {
            "verified_eligible_decisions_toward_frozen_gate": 0,
            "verified_eligible_ventures_toward_frozen_gate": 0,
            "any_source_currently_counts": False,
            "precise_gap": "no audited source yet has license-cleared, privacy-reviewed, independently reviewed, nonduplicated rows that pair an explicit venture-operator decision and its later observed outcome with sufficient temporal precision and provenance",
        },
        "resource_snapshot_after": resource_snapshot(),
        "runtime_wall_seconds": round(time.perf_counter() - started, 3),
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/real_world_metadata_audit.json")
    args = ap.parse_args(argv)
    report = audit()
    digest = atomic_write_json(args.out, report)
    print(json.dumps({"schema": report["schema"], "out": args.out, "sha256": digest,
                      "sources": sorted(report["sources"]),
                      "verified_eligible_decisions": report["overall_eligibility_summary"]["verified_eligible_decisions_toward_frozen_gate"]},
                     indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
