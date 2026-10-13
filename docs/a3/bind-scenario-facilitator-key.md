# Guided BIND workflow facilitator reference

This short reference supports demonstration and grading of the controlled local
BIND scenario. It provides one known-valid path through the workflow. It is not
the only accepted student response: the app checks the required concepts and
does not require these exact sentences.

## Risk Finding and consequence

Select **Unrestricted DNS recursion**.

Accept any explanation that says unintended clients can use recursive lookups
and that this can consume DNS capacity or create an abuse/security risk. A
copy/paste-ready example is:

> Unrestricted recursion lets unintended clients use the DNS server for recursive lookups, which can consume service capacity and increase abuse risk.

## Known-valid remediation inputs

### Inventory

```ini
[dns]
bind-lab ansible_connection=local
```

### Remediation Plan

```yaml
- hosts: dns
  tasks:
    - lineinfile:
        path: /etc/bind/named.conf.options
        line: 'recursion no;'
    - service:
        name: bind9
        state: reloaded
```

### Rollback Plan

> Run the registered rollback playbook to restore the saved BIND configuration, then verify recursive lookup behavior.

For the impact review, select **Authoritative DNS remains available; recursive
service is refused**, check the rollback-review acknowledgement, and confirm
that approval applies only to the controlled local lab.

## DNS verification reference

### Normal resolution

Command:

```text
dig @bind-lab training.example A
```

Expected evidence: `NOERROR` and an answer for `training.example`, normally
`192.0.2.53` in the deterministic lab.

Accept answers that connect a successful authoritative answer to DNS service
availability. Example:

> The expected DNS answer remains available, so the authoritative training zone and DNS service are healthy after the remediation.

### Recursion check

Run the registered recursion-specific check shown in the workflow. Expected
evidence is a refused recursive request with no answer.

Accept answers that connect refusal to the Risk Finding. Example:

> The recursive request is refused, so unrestricted recursion is unavailable and the Risk Finding is addressed.

### Final interpretation of both checks

The final response should mention both normal resolution (or answer) and
recursion. It need not match exact wording. Example:

> Normal resolution returned the expected answer, while the recursion request was refused, so DNS health remains available and the Risk Finding is addressed.

## Completion check

Record a **pass** conclusion only when both checks pass, then complete the
Change-Risk Review. If either check fails, record **fail** and use the registered
rollback path followed by restored-state verification.
