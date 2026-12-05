from dataclasses import dataclass, field


@dataclass
class ValidationReport:
    """Accumulates validation outcomes for one ingestion run."""

    rows_in: int = 0
    rows_valid: int = 0
    rows_rejected: int = 0
    missing_values: int = 0
    duplicates: int = 0
    unmatched_regions: int = 0
    issues: dict[str, int] = field(default_factory=dict)
    examples: dict[str, list[str]] = field(default_factory=dict)
    checks: list[dict] = field(default_factory=list)

    def add_issue(self, code: str, count: int = 1, example: str | None = None) -> None:
        if count <= 0:
            return
        self.issues[code] = self.issues.get(code, 0) + count
        if example is not None:
            ex = self.examples.setdefault(code, [])
            if len(ex) < 5:
                ex.append(example)

    def check(self, name: str, passed: bool, detail: str) -> None:
        self.checks.append({"name": name, "passed": bool(passed), "detail": detail})

    def as_dict(self) -> dict:
        return {
            "rows_in": self.rows_in,
            "rows_valid": self.rows_valid,
            "rows_rejected": self.rows_rejected,
            "missing_values": self.missing_values,
            "missing_pct": round(100 * self.missing_values / self.rows_in, 3) if self.rows_in else 0.0,
            "duplicates": self.duplicates,
            "unmatched_regions": self.unmatched_regions,
            "issues": self.issues,
            "examples": self.examples,
            "checks": self.checks,
        }
