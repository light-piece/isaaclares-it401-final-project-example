# A3 application-flow diagram

```mermaid
flowchart LR
    Operator[Operator] --> Flask[Flask routes]
    Flask --> Review[Change-Risk Review CRUD]
    Review --> MySQL[(CI-Keys MySQL)]
    Flask --> Workflow[Deterministic BIND workflow]
    Workflow --> State[workflow_state JSON]
    State --> MySQL
    Flask --> Intelligence[Bounded NVD/CISA acquisition]
    Intelligence --> Artifact[Evidence Artifacts]
    Artifact --> MySQL
    Flask --> Retrieval[Saved review retrieval filters]
    Retrieval --> MySQL
    Workflow --> Adapters[Inspection / Ansible / DNS adapters]
    Adapters --> Workflow
    MySQL --> Detail[Review detail and audit trail]
```

Information flow is deliberately bounded: the Operator submits review metadata
and guided workflow decisions; deterministic adapters produce local-lab state;
NVD and CISA provide source-attributed External Intelligence; and MySQL retains
the review, timestamped evidence, and Audit Trail. The application presents
evidence for human interpretation and does not approve production changes.
