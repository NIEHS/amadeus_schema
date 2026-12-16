"""Cross-record API metadata checks; never contact providers or execute routes."""

from collections import defaultdict
from urllib.parse import urlsplit


def check_api_access(document):
    """Validate optional endpoint/binding collections after structural validation."""

    def require(condition, message):
        if not condition:
            raise ValueError("API access: " + message)

    def indexed(collection):
        rows = document.get(collection) or []
        result = {row["id"]: row for row in rows}
        require(len(result) == len(rows), "duplicate identifiers in " + collection)
        return result

    sources = indexed("data_sources")
    products = indexed("products")
    endpoints = indexed("api_endpoints")
    bindings = indexed("product_api_bindings")
    scopes = defaultdict(list)
    for endpoint in endpoints.values():
        source = endpoint.get("data_source")
        require(source is None or source in sources, "unresolved endpoint source")
        if endpoint.get("requires_authentication") is True:
            require(
                bool((endpoint.get("auth_mechanism") or "").strip()),
                "authenticated endpoint needs auth_mechanism",
            )
        for field in ("base_url", "documentation_url"):
            parsed = urlsplit(endpoint[field])
            require(
                parsed.username is None and parsed.password is None,
                "endpoint URLs must not contain credentials",
            )

    for binding in bindings.values():
        require(binding["product"] in products, "unresolved binding product")
        require(binding["endpoint"] in endpoints, "unresolved binding endpoint")
        product = products[binding["product"]]
        endpoint = endpoints[binding["endpoint"]]
        base = urlsplit(endpoint["base_url"])
        access = urlsplit(binding["access_url"])
        require(
            access.username is None and access.password is None,
            "binding URLs must not contain credentials",
        )
        require(
            (base.scheme, base.netloc) == (access.scheme, access.netloc)
            and (
                access.path == base.path
                or access.path.startswith(base.path.rstrip("/") + "/")
            ),
            "binding access_url is outside its endpoint base_url",
        )
        require(
            endpoint.get("data_source") in (None, product["data_source"]),
            "dedicated endpoint source differs from product publisher",
        )
        scope = (binding["product"], binding["operation"])
        scopes[scope].append(binding)
        if binding["integration_status"] == "implemented":
            require(
                bool((binding.get("adapter_function") or "").strip()),
                "implemented binding needs adapter_function",
            )
        if binding["role"] == "secondary":
            require(
                binding.get("secondary_kind") in ("complementary", "equivalent_backup"),
                "secondary binding needs secondary_kind",
            )
            require(
                binding.get("equivalence_status")
                in ("not_assessed", "verified", "rejected"),
                "secondary binding needs equivalence_status",
            )
        else:
            require(
                binding.get("secondary_kind") is None,
                "primary binding cannot declare secondary_kind",
            )
        if binding.get("equivalence_status") == "verified":
            require(
                bool((binding.get("evidence_reference") or "").strip()),
                "verified equivalence needs evidence_reference",
            )
        if binding["automatic_fallback"]:
            require(
                binding["role"] == "secondary"
                and binding["integration_status"] == "implemented"
                and binding.get("secondary_kind") == "equivalent_backup"
                and binding.get("equivalence_status") == "verified",
                "automatic fallback requires an implemented, verified equivalent secondary",
            )

    for scope, rows in scopes.items():
        primary = [row for row in rows if row["role"] == "primary"]
        require(len(primary) == 1, f"{scope}: exactly one primary is required")
        require(primary[0]["priority"] == 1, f"{scope}: primary priority must be 1")
        require(
            len({row["priority"] for row in rows}) == len(rows),
            f"{scope}: priorities must be unique",
        )
