# Customer discovery workflow

Start a local interview with a persistent, named session:

```powershell
python scripts/customer_interview.py --db data/customer-discovery.db --session first-customer --venture reply-time --currency KES
```

The database parent directory must exist. Customer statements remain **reported** claims. Answering does not grant permission to contact customers, charge money or deploy anything. Currency supplied by the customer overrides the explicit default; amounts in different currencies are preserved without inventing exchange rates. Non-USD amounts are omitted from the existing USD scoring scale and identified as unconverted.

At every question, confirmation, correction and final review:

- `stop` pauses the interview; EOF and Ctrl+C also pause cleanly.
- `don't keep my answers` deletes that session's managed answers, memories, registered derived memory summaries, pain record and scored opportunity.
- `correct: 2 calls per week` replaces a numeric answer at confirmation.
- `skip` leaves a field missing; zero is a valid answer.

Numeric confirmations show value, currency and time period. Ambiguous inputs require clarification. The final review accepts `yes` or `correct: wtp=KES 0 per month`. Without final confirmation the CLI does not finalize the interview. Programmatic callers using `run_interview` should pass `review=True` for this final review, an explicit Operator for persistence, and a stable session ID.

Resume a stopped session with the same command. Inspect or delete an existing session:

```powershell
python scripts/customer_interview.py --db data/customer-discovery.db --session first-customer --show-session
python scripts/customer_interview.py --db data/customer-discovery.db --session first-customer --delete-session
```

Use the same `--venture` when inspecting or deleting a session in another venture. On tenant-bound databases, `--actor` must name an active principal in the session's owning organization: `--show-session` requires `data:contact:read`, while `--delete-session` additionally requires the admin-level `customer:session:delete` action. Deletion is scoped to managed database records and registered memory derivations. It does not erase terminal history, exports, backups or copies made by external systems. A content-free session tombstone remains. Deleted sessions cannot be resumed.

## Experiment and outcome

After confirming complete customer facts, use the same Operator/database and its venture ID:

```python
from ops.kernel import Operator
from ops.venture import Venture

op = Operator("data/customer-discovery.db")
vid = op.db.execute("SELECT venture_id FROM interview_sessions WHERE id=?",
                    ("first-customer",)).fetchone()[0]
venture = Venture(op, vid)
experiment = venture.open_experiment(
    "A faster callback improves booking rate", "draft-callback-test",
    cost_cap=0, baseline=0.10, stop_rule="Stop after the agreed sample or any consent withdrawal",
    interview_session_id="first-customer")
# The operator reviews the experiment before outcomes may be recorded.
venture.lock_experiment(experiment, by="operator")
```

Opening/locking a record does not grant tool permission or send anything. Keep this draft-only until an operator authorizes a specific external action. After the actual experiment, `record_outcome` requires a valid experiment owned by this venture, a finite metric/time and a nonempty source. It writes the outcome and linked evidence report atomically. The report still needs an independent registered verifier before it can commit as observed evidence. Reopen the same database to inspect `Venture.board()`, the session summary, reports, costs and receipts.

The tool gateway rejects invalid estimates/costs, checks task ownership, and reserves estimated budget across connections. Budget cap zero retains the kernel's existing **uncapped** meaning. An actual overrun records the incurred cost and durable breach receipt and fails the task. If a tool throws without returning an actual-cost receipt, its cost stays unknown (`NULL`); reconcile it before treating accounting as complete. A receipt is an accounting record, not proof that an external provider performed an action.

Run the local regression checks (all customer fixtures are fictional):

```powershell
python -B -m pytest tests/test_customer_workflow.py tests/test_operator.py tests/test_aean.py -q -p no:cacheprovider
```
