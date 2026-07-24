#!/usr/bin/env python3
"""Test suite for gen1 agent self-evolution system.

Run: cd ~/work/gen1 && python3 test_gen1.py

Tests:
  1.  GEP store exists and is valid JSON
  2.  Gene format validation (required fields, DNA emoji)
  3.  Sacred genes are correctly marked
  4.  evolver_gene.py list works
  5.  evolver_gene.py create + activate
  6.  evolver_capsule.py promote + verify
  7.  evolver_scan.py signal matching
  8.  Checksum immutability
  9.  Events.jsonl audit trail
  10. Gene trigger patterns are non-empty
"""

import sys, os, json, tempfile, subprocess, hashlib, traceback, time
from datetime import datetime

GEP_DIR = os.path.expanduser("~/.hermes/profiles/agent-1/.evolver/gep")
GENES_PATH = os.path.join(GEP_DIR, "genes.json")
CAPSULES_PATH = os.path.join(GEP_DIR, "capsules.json")
EVENTS_PATH = os.path.join(GEP_DIR, "events.jsonl")
TEST_LOG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "TEST_LOG.md")


def _test_name():
    import inspect
    return inspect.currentframe().f_back.f_code.co_name


class TestLogger:
    """Records every test run to a persistent markdown log."""

    def __init__(self, path: str):
        self.path = path
        self.entries = []
        self.run_start = datetime.utcnow().isoformat() + "Z"

    def add(self, name: str, status: str, duration_ms: int, detail: str = ""):
        self.entries.append({
            "name": name,
            "status": status,
            "duration_ms": duration_ms,
            "detail": detail,
        })

    def flush(self, passed: int, failed: int, total: int):
        header = f"""## Test Run — {self.run_start}

| Metric | Value |
|--------|-------|
| Passed | {passed} |
| Failed | {failed} |
| Total  | {total} |
| Exit   | {0 if failed == 0 else 1} |

| # | Test | Status | Duration | Detail |
|---|------|--------|----------|--------|
"""
        rows = []
        for i, e in enumerate(self.entries, 1):
            detail = e["detail"].replace("\n", " ").replace("|", "\\|")[:200]
            rows.append(
                f"| {i} | `{e['name']}` | {e['status']} | {e['duration_ms']} ms | {detail} |"
            )
        footer = "\n---\n\n"
        block = header + "\n".join(rows) + footer

        # Append to log
        if os.path.exists(self.path):
            with open(self.path, "a") as f:
                f.write(block)
        else:
            with open(self.path, "w") as f:
                f.write("# Gen1 Test Log\n\n" + block)

        print(f"\n📝 Test log written to {self.path}")


# =============================================================================
# 1. GEP Store Exists
# =============================================================================
def test_gep_store_exists():
    for p in [GENES_PATH, CAPSULES_PATH, EVENTS_PATH]:
        assert os.path.exists(p), f"{_test_name()}: Missing {p}"
    print(f"  PASS: GEP store files exist")


def test_genes_json_valid():
    with open(GENES_PATH) as f:
        data = json.load(f)
    assert "version" in data, f"{_test_name()}: Missing version field"
    assert "genes" in data, f"{_test_name()}: Missing genes array"
    assert len(data["genes"]) > 0, f"{_test_name()}: No genes seeded"
    print(f"  PASS: genes.json valid, {len(data['genes'])} genes loaded")


def test_capsules_json_valid():
    with open(CAPSULES_PATH) as f:
        data = json.load(f)
    assert "version" in data, f"{_test_name()}: Missing version field"
    assert "capsules" in data, f"{_test_name()}: Missing capsules array"
    assert "frozen" in data, f"{_test_name()}: Missing frozen array"
    print(f"  PASS: capsules.json valid")


# =============================================================================
# 2. Gene Format Validation
# =============================================================================
def test_gene_required_fields():
    with open(GENES_PATH) as f:
        data = json.load(f)
    required = ["id", "name", "category", "strategy", "dna", "trigger", "action", "sacred", "source", "created", "activations"]
    for g in data["genes"]:
        for field in required:
            assert field in g, f"{_test_name()}: Gene {g.get('id','?')} missing field '{field}'"
    print(f"  PASS: all genes have required fields")


def test_gene_dna_emoji():
    with open(GENES_PATH) as f:
        data = json.load(f)
    for g in data["genes"]:
        assert g["dna"] == "🧬", f"{_test_name()}: Gene {g['id']} has wrong DNA emoji: {g['dna']}"
    print(f"  PASS: all genes have correct DNA emoji")


def test_gene_strategy_valid():
    valid = {"balanced", "innovate", "harden", "repair-only"}
    with open(GENES_PATH) as f:
        data = json.load(f)
    for g in data["genes"]:
        assert g["strategy"] in valid, f"{_test_name()}: Gene {g['id']} has invalid strategy: {g['strategy']}"
    print(f"  PASS: all gene strategies valid")


def test_gene_category_valid():
    valid = {"safety", "workflow", "optimization"}
    with open(GENES_PATH) as f:
        data = json.load(f)
    for g in data["genes"]:
        assert g["category"] in valid, f"{_test_name()}: Gene {g['id']} has invalid category: {g['category']}"
    print(f"  PASS: all gene categories valid")


def test_gene_id_prefix():
    with open(GENES_PATH) as f:
        data = json.load(f)
    for g in data["genes"]:
        assert g["id"].startswith("sdcard-"), f"{_test_name()}: Gene ID {g['id']} missing sdcard- prefix"
    print(f"  PASS: all gene IDs have sdcard- prefix")


# =============================================================================
# 3. Sacred Genes
# =============================================================================
def test_sacred_genes_count():
    with open(GENES_PATH) as f:
        data = json.load(f)
    sacred = [g for g in data["genes"] if g.get("sacred")]
    assert len(sacred) >= 1, f"{_test_name()}: No sacred genes defined"
    print(f"  PASS: {len(sacred)} sacred gene(s) defined")


def test_sacred_genes_critical():
    with open(GENES_PATH) as f:
        data = json.load(f)
    sacred_ids = {g["id"] for g in data["genes"] if g.get("sacred")}
    critical = {"sdcard-test-gate", "sdcard-momentum-ema", "sdcard-dont-hardcode-secrets", "sdcard-research-first", "sdcard-research-reviewer", "sdcard-gradaccum-step-match"}
    missing = critical - sacred_ids
    assert not missing, f"{_test_name()}: Critical sacred genes missing: {missing}"
    print(f"  PASS: all critical sacred genes present")


# =============================================================================
# 4. evolver_gene.py list
# =============================================================================
def test_evolver_gene_list_runs():
    result = subprocess.run(
        [sys.executable, "evolver_gene.py", "list"],
        capture_output=True, text=True, cwd="/home/kenpeter/work/gen1"
    )
    assert result.returncode == 0, f"{_test_name()}: exit code {result.returncode}, stderr: {result.stderr}"
    assert "sdcard-test-gate" in result.stdout, f"{_test_name()}: sdcard-test-gate not in output"
    print(f"  PASS: evolver_gene.py list works")


# =============================================================================
# 5. evolver_gene.py create + activate
# =============================================================================
def test_evolver_gene_create():
    result = subprocess.run(
        [sys.executable, "evolver_gene.py", "create",
         "--id", "sdcard-temp-create",
         "--name", "Test Create Gene",
         "--trigger", "test trigger",
         "--action", "test action",
         "--category", "workflow",
         "--strategy", "balanced",
         "--source", "test"],
        capture_output=True, text=True, cwd="/home/kenpeter/work/gen1"
    )
    assert result.returncode == 0, f"{_test_name()}: exit code {result.returncode}, stderr: {result.stderr}"
    assert "Created gene: sdcard-temp-create" in result.stdout, f"{_test_name()}: creation failed"
    # Verify in genes.json
    with open(GENES_PATH) as f:
        data = json.load(f)
    gene = next((g for g in data["genes"] if g["id"] == "sdcard-temp-create"), None)
    assert gene is not None, f"{_test_name()}: gene not found in genes.json"
    assert gene["name"] == "Test Create Gene"
    print(f"  PASS: evolver_gene.py create works")


def test_evolver_gene_activate():
    result = subprocess.run(
        [sys.executable, "evolver_gene.py", "activate", "sdcard-temp-create",
         "--context", "test activation", "--result", "ok"],
        capture_output=True, text=True, cwd="/home/kenpeter/work/gen1"
    )
    assert result.returncode == 0, f"{_test_name()}: exit code {result.returncode}, stderr: {result.stderr}"
    assert "Activated gene: sdcard-temp-create" in result.stdout, f"{_test_name()}: activation failed"
    # Verify activations incremented
    with open(GENES_PATH) as f:
        data = json.load(f)
    gene = next((g for g in data["genes"] if g["id"] == "sdcard-temp-create"), None)
    assert gene is not None
    assert gene.get("activations", 0) >= 1, f"{_test_name()}: activations not incremented"
    print(f"  PASS: evolver_gene.py activate works")


def test_evolver_gene_duplicate_rejected():
    result = subprocess.run(
        [sys.executable, "evolver_gene.py", "create",
         "--id", "sdcard-temp-create",
         "--name", "Duplicate",
         "--trigger", "x", "--action", "y"],
        capture_output=True, text=True, cwd="/home/kenpeter/work/gen1"
    )
    assert result.returncode == 1, f"{_test_name()}: should reject duplicate ID"
    assert "already exists" in result.stdout or "already exists" in result.stderr
    print(f"  PASS: duplicate gene creation rejected")


# =============================================================================
# 6. evolver_capsule.py promote + verify
# =============================================================================
def test_evolver_capsule_promote_force():
    result = subprocess.run(
        [sys.executable, "evolver_capsule.py", "promote", "sdcard-temp-create", "--force"],
        capture_output=True, text=True, cwd="/home/kenpeter/work/gen1"
    )
    assert result.returncode == 0, f"{_test_name()}: exit code {result.returncode}, stderr: {result.stderr}"
    assert "Promoted" in result.stdout, f"{_test_name()}: promotion failed"
    # Verify in capsules.json
    with open(CAPSULES_PATH) as f:
        data = json.load(f)
    cap = next((c for c in data["capsules"] if c["id"] == "sdcard-temp-create"), None)
    assert cap is not None, f"{_test_name()}: capsule not found"
    assert "checksum" in cap, f"{_test_name()}: capsule missing checksum"
    print(f"  PASS: evolver_capsule.py promote works")


def test_evolver_capsule_list():
    result = subprocess.run(
        [sys.executable, "evolver_capsule.py", "list"],
        capture_output=True, text=True, cwd="/home/kenpeter/work/gen1"
    )
    assert result.returncode == 0
    assert "sdcard-temp-create" in result.stdout, f"{_test_name()}: capsule not listed"
    print(f"  PASS: evolver_capsule.py list works")


def test_evolver_capsule_verify():
    result = subprocess.run(
        [sys.executable, "evolver_capsule.py", "verify", "sdcard-temp-create"],
        capture_output=True, text=True, cwd="/home/kenpeter/work/gen1"
    )
    assert result.returncode == 0, f"{_test_name()}: exit code {result.returncode}, stderr: {result.stderr}"
    assert "VERIFIED" in result.stdout, f"{_test_name()}: verification failed"
    print(f"  PASS: evolver_capsule.py verify works")


def test_evolver_capsule_promote_without_force_fails():
    # Create a gene with 0 activations
    subprocess.run(
        [sys.executable, "evolver_gene.py", "create",
         "--id", "sdcard-temp-lowact",
         "--name", "Low Activation",
         "--trigger", "test", "--action", "test",
         "--category", "workflow", "--strategy", "balanced"],
        capture_output=True, text=True, cwd="/home/kenpeter/work/gen1"
    )
    result = subprocess.run(
        [sys.executable, "evolver_capsule.py", "promote", "sdcard-temp-lowact"],
        capture_output=True, text=True, cwd="/home/kenpeter/work/gen1"
    )
    assert result.returncode == 1, f"{_test_name()}: should reject promotion with <5 activations"
    assert "Need >= 5" in result.stdout or "Need >= 5" in result.stderr
    print(f"  PASS: capsule promotion correctly requires >=5 activations")


# =============================================================================
# 7. evolver_scan.py signal matching
# =============================================================================
def test_evolver_scan_no_signals():
    # Create empty temp log
    with tempfile.NamedTemporaryFile(mode="w", suffix=".log", delete=False) as f:
        f.write("INFO: everything is fine\n")
        tmp = f.name
    result = subprocess.run(
        [sys.executable, "evolver_scan.py", "--file", tmp, "--pattern", "ERROR,CRITICAL"],
        capture_output=True, text=True, cwd="/home/kenpeter/work/gen1"
    )
    os.unlink(tmp)
    assert result.returncode == 0
    assert "No signals detected" in result.stdout or "No signals detected" in result.stderr or len(result.stdout.strip()) == 0
    print(f"  PASS: scan detects no signals in clean log")


def test_evolver_scan_finds_signals():
    with tempfile.NamedTemporaryFile(mode="w", suffix=".log", delete=False) as f:
        f.write("CRITICAL: NaN detected in optimizer\n")
        f.write("INFO: step 100 loss 3.5\n")
        tmp = f.name
    result = subprocess.run(
        [sys.executable, "evolver_scan.py", "--file", tmp, "--pattern", "CRITICAL,NaN"],
        capture_output=True, text=True, cwd="/home/kenpeter/work/gen1"
    )
    os.unlink(tmp)
    assert result.returncode == 0
    assert "CRITICAL" in result.stdout or "NaN" in result.stdout
    print(f"  PASS: scan finds signals in bad log")


# =============================================================================
# 8. Auto-Evolution Pipeline
# =============================================================================
def test_evolver_auto_detects_and_creates():
    """Auto-evolution must detect failures, extract lessons, and create genes."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".log", delete=False) as f:
        f.write("2026-07-24 15:40:00 Loss oscillating around 6.1. guessed muLR based on heuristic\n")
        f.write("2026-07-24 17:30:00 Still oscillating. Need research instead of guess\n")
        tmp = f.name
    result = subprocess.run(
        [sys.executable, "evolver_auto.py", "--log", tmp, "--scan-last-hours", "24"],
        capture_output=True, text=True, cwd="/home/kenpeter/work/gen1"
    )
    os.unlink(tmp)
    assert result.returncode == 0, f"{_test_name()}: auto-evolution failed: {result.stderr}"
    # Should detect oscillation + guess_wrong signals
    assert "oscillation" in result.stdout.lower() or "guess" in result.stdout.lower(), f"{_test_name()}: no failure signals detected"
    # Should extract a lesson (either new gene or existing gene re-activation)
    assert "gene" in result.stdout.lower(), f"{_test_name()}: no gene action taken"
    print(f"  PASS: auto-evolution detects failures and creates/activates genes")


# =============================================================================
# 9. Checksum Immutability
# =============================================================================
def test_checksum_algorithm():
    """Checksum must change when gene content changes."""
    gene = {"id": "test", "name": "Test", "action": "do X"}
    s1 = json.dumps(gene, sort_keys=True)
    cs1 = hashlib.sha256(s1.encode()).hexdigest()[:16]
    gene["action"] = "do Y"
    s2 = json.dumps(gene, sort_keys=True)
    cs2 = hashlib.sha256(s2.encode()).hexdigest()[:16]
    assert cs1 != cs2, f"{_test_name()}: checksum didn't change when content changed"
    print(f"  PASS: checksum detects content changes")


# =============================================================================
# 9. Events Audit Trail
# =============================================================================
def test_events_jsonl_exists():
    assert os.path.exists(EVENTS_PATH), f"{_test_name()}: events.jsonl missing"
    with open(EVENTS_PATH) as f:
        lines = f.readlines()
    assert len(lines) > 0, f"{_test_name()}: events.jsonl empty"
    # Verify each line is valid JSON
    for i, line in enumerate(lines):
        try:
            evt = json.loads(line)
            assert "t" in evt, f"Line {i}: missing timestamp"
            assert "type" in evt, f"Line {i}: missing type"
            assert "gene_id" in evt, f"Line {i}: missing gene_id"
        except json.JSONDecodeError as e:
            raise AssertionError(f"{_test_name()}: Line {i} invalid JSON: {e}")
    print(f"  PASS: events.jsonl has {len(lines)} valid event(s)")


def test_events_has_seed_events():
    with open(EVENTS_PATH) as f:
        lines = f.readlines()
    types = set()
    for line in lines:
        evt = json.loads(line)
        types.add(evt.get("type"))
    assert "init" in types, f"{_test_name()}: No init events found"
    print(f"  PASS: events.jsonl contains init events")


# =============================================================================
# 10. Trigger Patterns
# =============================================================================
def test_gene_triggers_non_empty():
    with open(GENES_PATH) as f:
        data = json.load(f)
    for g in data["genes"]:
        if g["id"] in {"sdcard-temp-lowact", "sdcard-temp-create"}:
            continue  # skip test artifacts
        assert g["trigger"].strip(), f"{_test_name()}: Gene {g['id']} has empty trigger"
        assert len(g["trigger"]) > 5, f"{_test_name()}: Gene {g['id']} trigger too short"
    print(f"  PASS: all gene triggers are non-empty and meaningful")


def test_gene_actions_non_empty():
    with open(GENES_PATH) as f:
        data = json.load(f)
    for g in data["genes"]:
        if g["id"] in {"sdcard-temp-lowact", "sdcard-temp-create"}:
            continue  # skip test artifacts
        assert g["action"].strip(), f"{_test_name()}: Gene {g['id']} has empty action"
        assert len(g["action"]) > 5, f"{_test_name()}: Gene {g['id']} action too short"
    print(f"  PASS: all gene actions are non-empty and meaningful")


# =============================================================================
# Cleanup helper
# =============================================================================
def cleanup_test_genes():
    """Remove test genes and capsules created during testing."""
    with open(GENES_PATH) as f:
        data = json.load(f)
    data["genes"] = [g for g in data["genes"] if not g["id"].startswith("sdcard-temp-")]
    with open(GENES_PATH, "w") as f:
        json.dump(data, f, indent=2)

    with open(CAPSULES_PATH) as f:
        data = json.load(f)
    data["capsules"] = [c for c in data["capsules"] if not c["id"].startswith("sdcard-temp-")]
    data["frozen"] = [fid for fid in data["frozen"] if not fid.startswith("sdcard-temp-")]
    with open(CAPSULES_PATH, "w") as f:
        json.dump(data, f, indent=2)


# =============================================================================
# Main
# =============================================================================
TESTS = [
    test_gep_store_exists,
    test_genes_json_valid,
    test_capsules_json_valid,
    test_gene_required_fields,
    test_gene_dna_emoji,
    test_gene_strategy_valid,
    test_gene_category_valid,
    test_gene_id_prefix,
    test_sacred_genes_count,
    test_sacred_genes_critical,
    test_evolver_gene_list_runs,
    test_evolver_gene_create,
    test_evolver_gene_activate,
    test_evolver_gene_duplicate_rejected,
    test_evolver_capsule_promote_force,
    test_evolver_capsule_list,
    test_evolver_capsule_verify,
    test_evolver_capsule_promote_without_force_fails,
    test_evolver_scan_no_signals,
    test_evolver_scan_finds_signals,
    test_evolver_auto_detects_and_creates,
    test_checksum_algorithm,
    test_events_jsonl_exists,
    test_events_has_seed_events,
    test_gene_triggers_non_empty,
    test_gene_actions_non_empty,
]

if __name__ == "__main__":
    logger = TestLogger(TEST_LOG_PATH)
    passed, failed = 0, 0

    print(f"Running {len(TESTS)} gen1 tests...\n")
    for test_fn in TESTS:
        t0 = time.time()
        try:
            test_fn()
            passed += 1
            duration = int((time.time() - t0) * 1000)
            logger.add(test_fn.__name__, "PASS", duration, "")
            print(f"  ✅ {test_fn.__name__}")
        except AssertionError as e:
            failed += 1
            duration = int((time.time() - t0) * 1000)
            detail = str(e)
            logger.add(test_fn.__name__, "FAIL", duration, detail)
            print(f"  ❌ {test_fn.__name__}: {e}")
        except Exception as e:
            failed += 1
            duration = int((time.time() - t0) * 1000)
            detail = f"{type(e).__name__}: {e}\n{traceback.format_exc()}"
            logger.add(test_fn.__name__, "ERROR", duration, detail)
            print(f"  💥 {test_fn.__name__}: {type(e).__name__}: {e}")

    # Cleanup test artifacts
    try:
        cleanup_test_genes()
        print(f"\n  🧹 Cleaned up test genes/capsules")
    except Exception as e:
        print(f"\n  ⚠️ Cleanup warning: {e}")

    logger.flush(passed, failed, len(TESTS))

    print(f"\n{'='*60}")
    print(f"Results: {passed} passed, {failed} failed out of {len(TESTS)}")
    if failed:
        print("EXIT CODE 1")
        sys.exit(1)
    else:
        print("All tests passed. EXIT CODE 0")
        sys.exit(0)
