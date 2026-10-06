# A3 entity-relationship diagram

The diagram reflects the SQLAlchemy models created by `flask init-db`. A
`ChangeRiskReview` belongs to one registered `ControlledScenario`; review-scoped
intelligence and audit records are owned by that review and are deleted with it.

```mermaid
erDiagram
    CONTROLLED_SCENARIO ||--o{ CHANGE_RISK_REVIEW : registers
    CHANGE_RISK_REVIEW ||--o| INTELLIGENCE_DISCOVERY : previews
    CHANGE_RISK_REVIEW ||--o{ EVIDENCE_ARTIFACT : retains
    CHANGE_RISK_REVIEW ||--o{ AUDIT_EVENT : records

    CONTROLLED_SCENARIO {
        int id PK
        string key UK
        string title
        text description
        string affected_system_name
        string affected_system_role
        json affected_system_context
        datetime created_at
    }
    CHANGE_RISK_REVIEW {
        string id PK
        int scenario_id FK
        string title
        text description
        text operator_notes
        string workflow_stage
        string outcome
        json workflow_state
        json affected_system_context
        datetime created_at
        datetime updated_at
    }
    INTELLIGENCE_DISCOVERY {
        string review_id PK_FK
        string token
        json query_context
        json candidates
        text message
        datetime created_at
    }
    EVIDENCE_ARTIFACT {
        int id PK
        string review_id FK
        string title
        text description
        string source
        string source_url
        string external_identifier
        string retrieved_at
        datetime created_at
        json source_data
        json query_context
        string match_scope
    }
    AUDIT_EVENT {
        int id PK
        string review_id FK
        string event_type
        text message
        datetime created_at
    }
```

`EvidenceArtifact(review_id, source, external_identifier)` is unique. The
artifact stores normalized NVD data and optional CISA KEV enrichment in its
bounded JSON payload; the database never treats source evidence as an automatic
Risk Level or approval decision.
