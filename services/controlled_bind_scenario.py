BIND_SCENARIO = {
    "key": "bind-unrestricted-recursion",
    "title": "Controlled BIND unrestricted-recursion lab",
    "description": (
        "A deterministic local learning scenario for reviewing unrestricted DNS "
        "recursion without contacting or changing a production system."
    ),
    "affected_system_name": "bind-lab",
    "affected_system_role": "Affected System · BIND DNS server",
    "affected_system_context": {
        "implementation": "ISC BIND 9",
        "environment": "controlled local lab",
        "verification_client": "dns-client",
    },
}


def is_registered_bind_scenario(scenario):
    return scenario is not None and all(
        getattr(scenario, field) == expected
        for field, expected in BIND_SCENARIO.items()
    )
