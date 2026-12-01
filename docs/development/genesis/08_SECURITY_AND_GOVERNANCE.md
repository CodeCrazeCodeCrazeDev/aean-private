# Security and governance

The regression covers provider exceptions after a partial yield and preserves deterministic advice. The failure report carries a registered provider name instead of its raw exception message. Trusted in-process callables still receive the existing context and are responsible for their own side effects. This is output isolation, not a sandbox, timeout or release gate. The independent kernel, approval paths and Constitution pins remain under their existing policies.
