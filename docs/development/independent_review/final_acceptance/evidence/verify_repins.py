"""Check preserved receipt and protocol content across the two repins."""
import hashlib
import json
import subprocess

def blob(rev,path):
    return subprocess.check_output(["git","show",f"{rev}:{path}"])

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

drill="audit/marketplace_brain_failure_drill_v1.json"
archive="audit/marketplace_brain_failure_drill_v1_prerepin_archive.json"
old=json.loads(blob("3378d54",drill))
new=json.loads(blob("HEAD",drill))
assert old==json.loads(blob("HEAD",archive))
old_pin=old["source_hashes"].pop("ops/brain.py")
new_pin=new["source_hashes"].pop("ops/brain.py")
assert old==new
assert sha(blob("HEAD","ops/brain.py"))==new_pin
root="evaluation/selection_pilot_001/frozen"
f=f"{root}/protocol.json"
raw=blob("HEAD",f)
assert raw==blob("3378d54",f)
def pin(rev):
    return json.loads(blob(rev,f"{root}/manifest.json"))["files"][f]
lf=raw.replace(b"\r\n",b"\n")
assert sha(lf)==pin("HEAD")
assert sha(lf.replace(b"\n",b"\r\n"))==pin("3378d54")
print(json.dumps({"drill":{"archive_matches_original":True,"only_brain_pin_changed":True,
                           "old_pin":old_pin,"new_pin":new_pin},
                  "selection_pilot":{"protocol_identical":True,"old_pin_crlf":pin("3378d54"),
                                     "new_pin_lf":pin("HEAD")}},indent=2))
