# demo script (rehearse)

The demo runs on `demo-synth` — a fully synthetic venture with scripted mail and dry-run deploy. It can never touch real credentials. Say that out loud first.

```
python scripts/demo_rehearse.py --dir data/demo
python scripts/serve_cockpit.py   # then 127.0.0.1:8787
```

Walkthrough: ledger chain verification → decision card premises → approval queue decide → approval_exec receipt → metric close → weekly report.

TODO [operator]: rehearse once and write your actual narration here.
