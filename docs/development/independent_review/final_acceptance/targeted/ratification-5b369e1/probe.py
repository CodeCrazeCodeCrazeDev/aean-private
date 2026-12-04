"""Offline integrity probes against temporary checkouts and synthetic records."""
from copy import deepcopy
from hashlib import sha256
import json
from contextlib import redirect_stdout
import sys
import os
from pathlib import Path
import subprocess
import tempfile

from scripts.generate_release_attestation import generate
from scripts.release_manifest_lib import canonical_hash
from scripts.verify_release_attestation import verify_attestation

root = Path.cwd()
candidate = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
inventory = "release/mandatory_release_inventory_v1.json"
deferred = ("release/release_manifest_v1.json", "release/remediation_register_v1.json")
results = {}
with tempfile.TemporaryDirectory() as folder:
    temp = Path(folder)
    base = temp / "lf"
    crlf = temp / "crlf"
    for checkout, end in ((base, "false"), (crlf, "true")):
        subprocess.run(["git","clone","-q","--shared","--no-checkout",str(root),str(checkout)], check=True)
        subprocess.run(["git","-C",str(checkout),"-c",f"core.autocrlf={end}",
                        "checkout","-q","--detach",candidate],check=True)
    lanes = {}
    for name in ("linux_mandatory","windows_mandatory"):
        path = temp / f"{name}.log"
        path.write_text("SYNTHETIC; THIS IS NOT RELEASE EVIDENCE\n")
        lanes[name] = str(path)
    with redirect_stdout(sys.stderr):
        a = generate(lanes, str(temp/"synthetic.json"), {}, "synthetic",
                     {x:"synthetic fixture" for x in lanes}, {x:0 for x in lanes})
    a["independent_inventory_ratification"] = {"synthetic":True, "candidate":candidate}

    def check(name, change=None, base_dir=base, expected="reject"):
        try:
            problems = verify_attestation(a if change is None else change, base=str(base_dir))
            got = "reject" if problems else "accept"
        except Exception as exc:
            problems = [f"{type(exc).__name__}: {exc}"]
            got = "exception"
        results[name] = dict(expected=expected, observed=got, problems=problems)

    def alter(name, change):
        b = deepcopy(a)
        change(b)
        check(name,b)

    check("pristine",expected="accept")
    check("crlf_checkout",base_dir=crlf,expected="accept")
    results["checkout_inventory_crlf_present"] = b"\r\n" in (crlf/inventory).read_bytes()
    for field in ("verification_log_hashes","frozen_document_hashes",
                  "attestation_bound_evidence_hashes","independent_inventory_ratification"):
        alter("omit_"+field,lambda b:b.pop(field))
    alter("empty_logs",lambda b:b.update(verification_log_hashes={}))
    alter("omit_windows_lane",lambda b:b["verification_log_hashes"].pop("windows_mandatory"))
    alter("substitute_ratification",lambda b:b.update(independent_inventory_ratification={"candidate":"wrong"}))
    alter("wrong_candidate",lambda b:b.update(candidate_commit="0"*40))
    alter("wrong_node_hash",lambda b:b.update(mandatory_node_ids_sha256="0"*64))
    alter("wrong_dependency_hash",lambda b:b.update(dependency_inventory_sha256="0"*64))
    alter("omit_lane_provenance",lambda b:[b["verification_log_hashes"]["linux_mandatory"].pop(k,None)
                                           for k in ("candidate_commit","candidate_tree_sha1")])
    alter("missing_declared_log",lambda b:b["verification_log_hashes"]["linux_mandatory"].update(path=str(temp/"absent")))
    for path in deferred:
        alter("wrong_blob:"+path,lambda b:b["deferred_artifact_bindings"][path].update(blob="0"*40))
        alter("omitted_binding:"+path,lambda b:b["deferred_artifact_bindings"].pop(path))
        alter("malformed_binding:"+path,lambda b:b["deferred_artifact_bindings"][path].update(blob="bad"))
    alter("unauthorized_binary_policy",lambda b:b["deferred_artifact_bindings"][deferred[0]].update(
          method="sha256-binary",sha256=sha256((base/deferred[0]).read_bytes()).hexdigest()))

    def mutate_file(path, name, replace, update=None):
        target = base/path
        data = target.read_bytes()
        try:
            target.write_bytes(replace(data))
            b = deepcopy(a)
            if update:
                update(b, canonical_hash(target)["sha256"])
            check(name,b)
        finally:
            target.write_bytes(data)

    for path in deferred:
        def rehash(b,digest):
            for section in ("deferred_artifact_bindings","frozen_document_hashes",
                            "attestation_bound_evidence_hashes"):
                entry = b.get(section,{}).get(path)
                if entry is not None: entry["sha256"] = digest
        mutate_file(path,"changed_deferred_rehashed:"+path,lambda raw:raw+b"\n ",rehash)
    mutate_file(inventory,"changed_inventory_rehashed",lambda raw:raw+b"\n ",
                lambda b,h:(b.update(mandatory_inventory_sha256=h),
                            b["frozen_document_hashes"][inventory].update(sha256=h)))
    mutate_file("templates/gate_a_participant_pack_v1.json","changed_nondeferred_fixture",lambda raw:raw+b"\n ")
    mutate_file("release/requirements-v1.txt","changed_requirements",lambda raw:raw+b"\n# changed\n",
                lambda b,h:b["frozen_document_hashes"]["release/requirements-v1.txt"].update(sha256=h))
    alter("synthetic_preliminary_as_final",lambda b:b.update(
        independent_review_status="PENDING synthetic preliminary", native_lifecycle_results={}))
    os.chdir(root.parent / "aean-replacement")
    check("base_checkout_differs_from_cwd",expected="accept")
    os.chdir(root)
    results["candidate"] = candidate
    print(json.dumps(results,indent=2,sort_keys=True))
