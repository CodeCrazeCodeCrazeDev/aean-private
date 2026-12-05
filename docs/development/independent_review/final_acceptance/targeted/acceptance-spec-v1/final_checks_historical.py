"""Synthetic conformance checks with no production release evidence."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import patch
from scripts.generate_release_attestation import generate
from scripts import verify_release_attestation as v

get = lambda *args: subprocess.check_output(["git",*args],text=True).strip()
candidate,tree=get("rev-parse","HEAD","HEAD^{tree}").splitlines()
out={}
with tempfile.TemporaryDirectory() as d:
    temp=Path(d)
    p=temp/"synthetic.log"
    p.write_text("Synthetic verifier fixture only\n")
    lanes={x:str(p) for x in (*v.REQUIRED_FINAL_LANES,"lifecycle_linux","startup_linux",
                              "security_recovery_linux","effect_binding_linux")}
    a=generate(lanes,str(temp/"fixture.json"),{"windows":20,"linux":20},"synthetic",
               {x:"synthetic" for x in lanes},{x:0 for x in lanes})
    a["attestation_version"]=2
    t={"decision":"INVENTORY_RATIFIED","source_commit":"1"*40,"candidate":candidate,
       "tree_sha1":tree,"inventory_sha256":a["mandatory_inventory_sha256"],
       "node_list_sha256":a["mandatory_node_ids_sha256"],"artifact_inventory_sha256":"2"*64,
       "acceptance_contract_commit":"4002c9a0df3c9078ede80cb7403767b6ea1b4b2e"}
    a["ratification"]=dict(t)
    for lane in a["verification_log_hashes"].values():
        lane["inventory_sha256"]=a["mandatory_inventory_sha256"]

    def check(name,mutation=lambda b:None, trusted=t, expected="reject", **kwargs):
        b=copy.deepcopy(a)
        mutation(b)
        opts={"trusted_candidate":candidate,"trusted_ratification":trusted,
              "mode":"FINAL_RELEASE_ATTESTATION","base":"."}
        opts.update(kwargs)
        errors=v.verify_attestation(b,**opts)
        out[name]={"expected":expected,"observed":"reject" if errors else "accept","problems":errors}
    check("synthetic_valid_control",expected="accept")
    def lane(b):return b["verification_log_hashes"]["windows_mandatory"]
    check("wrong_lane_tree",lambda b:lane(b).update(candidate_tree_sha1="unrelated"))
    check("wrong_lane_candidate",lambda b:lane(b).update(candidate_commit="unrelated"))
    check("wrong_lane_inventory",lambda b:lane(b).update(inventory_sha256="unrelated"))
    for name in ("lifecycle_linux","startup_linux","security_recovery_linux","effect_binding_linux"):
        check("missing_"+name,lambda b:b["verification_log_hashes"].pop(name))
    for name in ("frozen_document_hashes","attestation_bound_evidence_hashes"):
        check("single_"+name,lambda b:b.update({name:dict([next(iter(b[name].items()))])}))
        def unfamiliar(b):
            b[name]={str(p):{"method":"sha256-binary","sha256":hashlib.sha256(p.read_bytes()).hexdigest()}}
        check("unrecognized_"+name,unfamiliar)
    for name in ("native_lifecycle_results","test_environment","restricted_operating_profile"):
        check("empty_"+name,lambda b:b.update({name:{}}))
    check("caller_overrides_lane_coverage",lambda b:b.update(
        verification_log_hashes={"windows_mandatory":lane(b)}),required_lanes=["windows_mandatory"])
    check("candidate_from_attestation_only",trusted_candidate=None)
    check("no_trusted_review",trusted=None)
    for name in ("tree_sha1","artifact_inventory_sha256","acceptance_contract_commit","source_commit"):
        check("ratification_missing_"+name,lambda b:b["ratification"].pop(name))
        check("ratification_wrong_"+name,lambda b:b["ratification"].update({name:"unrelated"}))
    check("self_generated_trusted_record",trusted=t)
    actual=v.committed_bytes
    def unavailable(base,commit,path):
        if path==v.INV: raise FileNotFoundError(path)
        return actual(base,commit,path)
    with patch.object(v,"committed_bytes",unavailable):
        check("committed_inventory_unavailable",mode="INVENTORY_PREFLIGHT")
    clone=temp/"test-copy"
    subprocess.run(["git","clone","-q","--shared","--no-checkout",".",str(clone)],check=True)
    subprocess.run(["git","-C",str(clone),"checkout","-q","--detach",candidate],check=True)
    test=clone/"tests/test_objective_pipeline.py"
    test.write_bytes(test.read_bytes()+b"\n# synthetic changed fixture\n")
    check("changed_mandatory_test_preflight",base=str(clone),mode="INVENTORY_PREFLIGHT")
    full=temp/"full.json"
    full.write_text(json.dumps(a))
    q=subprocess.run(["python","scripts/verify_release_attestation.py",str(full),
                      "FINAL_RELEASE_ATTESTATION"],text=True,capture_output=True)
    out["cli_structurally_complete_fixture"]={"exit_code":q.returncode,"stdout":q.stdout,"stderr":q.stderr}
    pre=copy.deepcopy(a)
    pre["verification_log_hashes"]={}
    pre.pop("ratification")
    fixture=temp/"preflight.json"
    fixture.write_text(json.dumps(pre))
    for mode in ("INVENTORY_PREFLIGHT","FINAL_RELEASE_ATTESTATION"):
        q=subprocess.run(["python","scripts/verify_release_attestation.py",str(fixture),mode],
                         text=True,capture_output=True)
        out["cli_"+mode]={"exit_code":q.returncode,"stdout":q.stdout,"stderr":q.stderr}
print(json.dumps(out,indent=2))
