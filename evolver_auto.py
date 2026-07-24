#!/usr/bin/env python3
"""Auto-evolution pipeline: scan failures -> extract lesson -> create gene -> activate -> promote.

Usage:
    python3 evolver_auto.py --log /tmp/pretrain.log --lesson "oscillation at muLR=0.02"
    python3 evolver_auto.py --scan-last-hours 2 --auto-promote
"""
import sys, os, json, argparse, re, datetime, hashlib, subprocess

GEP_DIR = os.path.expanduser("~/.hermes/profiles/agent-1/.evolver/gep")
GENES_PATH = os.path.join(GEP_DIR, "genes.json")
CAPSULES_PATH = os.path.join(GEP_DIR, "capsules.json")
EVENTS_PATH = os.path.join(GEP_DIR, "events.jsonl")

FAILURE_PATTERNS = {
    "oscillation": r"\boscillat|\bLoss .*\d+\.\d+ .*\d+\.\d+ .*\d+\.\d+",
    "nan": r"\bNaN\b|\bnon-finite\b|\binf\b",
    "guess_wrong": r"\bguess\b|\bguessed\b|\bheuristic\b",
    "oom": r"\bOOM\b|\bout of memory\b|\bCUDA out of memory\b",
    "plateau": r"\bplateau\b|\bstuck at\b|\bflat for\b",
    "restart": r"\brestart\b|\brestarted\b|\bkilled.*restart\b",
}


def load_json(path):
    with open(path) as f:
        return json.load(f)


def save_json(path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


def log_event(gene_id, evt_type, context, result):
    t = datetime.datetime.utcnow().isoformat() + "Z"
    line = json.dumps({"t": t, "type": evt_type, "gene_id": gene_id, "context": context, "result": result})
    with open(EVENTS_PATH, "a") as f:
        f.write(line + "\n")


def scan_log(log_file, hours=2):
    """Scan log for failure patterns in recent window."""
    signals = []
    if not os.path.exists(log_file):
        return signals
    cutoff = datetime.datetime.now() - datetime.timedelta(hours=hours)
    with open(log_file) as f:
        for line in f:
            # Check timestamp if present
            ts_match = re.search(r'(\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2})', line)
            if ts_match:
                try:
                    ts = datetime.datetime.strptime(ts_match.group(1), "%Y-%m-%d %H:%M:%S")
                    if ts < cutoff:
                        continue
                except ValueError:
                    pass
            matched_types = []
            for name, pat in FAILURE_PATTERNS.items():
                if re.search(pat, line, re.I):
                    matched_types.append(name)
            if matched_types:
                signals.append({"type": ",".join(matched_types), "line": line.strip()[:200]})
    return signals


def extract_lesson(signals):
    """Extract a concise lesson from failure signals."""
    all_types = set()
    for s in signals:
        all_types.update(s["type"].split(","))
    types = all_types
    if "oscillation" in types or "guess_wrong" in types or "restart" in types:
        return {
            "name": "Validate Before Train",
            "trigger": "start training|long training run|train model|begin pretrain|resume training",
            "action": "Before any run >1000 steps: 1) Research first (sdcard-research-first). 2) Predict final loss via scaling laws. 3) Run 200-step validation with fresh init. 4) Check: loss drops >2.0, no NaN/Inf, monotonic, >300 tok/s. 5) ONLY if all pass -> commit and start full run. Abort if ANY fail.",
            "category": "safety",
            "strategy": "harden",
            "sacred": True,
        }
    elif "nan" in types:
        return {
            "name": "NaN Guard",
            "trigger": "training|optimizer|backward|loss",
            "action": "If NaN/Inf detected in loss or gradients: immediately stop training. Check: 1) Learning rate too high. 2) Gradient clipping disabled. 3) bfloat16 + GradScaler conflict. 4) Optimizer state corruption. Fix root cause before restarting.",
            "category": "safety",
            "strategy": "harden",
            "sacred": True,
        }
    elif "oom" in types:
        return {
            "name": "OOM Prevention",
            "trigger": "training|batch size|model load|CUDA",
            "action": "Before starting training, verify GPU memory headroom. If OOM: 1) Reduce batch_size. 2) Enable gradient checkpointing. 3) Reduce seq_len. 4) Clear CUDA cache. Never guess memory requirements.",
            "category": "safety",
            "strategy": "harden",
            "sacred": False,
        }
    elif "plateau" in types:
        return {
            "name": "Plateau Detection",
            "trigger": "loss plateau|training stuck|no improvement",
            "action": "If loss flat for >1000 steps while LR is still high: 1) Increase effective batch size (batch * grad_accum). 2) Check data quality (random sample). 3) Verify LR schedule isn't broken. 4) Consider torch.compile for speed.",
            "category": "optimization",
            "strategy": "innovate",
            "sacred": False,
        }
    else:
        return None


def gene_exists(gene_id):
    data = load_json(GENES_PATH)
    return any(g["id"] == gene_id for g in data["genes"])


def create_gene(lesson, source="auto-evolution"):
    """Create gene via evolver_gene.py CLI."""
    gene_id = f"sdcard-auto-{lesson['name'].lower().replace(' ', '-')}"
    if gene_exists(gene_id):
        print(f"Gene {gene_id} already exists, skipping creation")
        return gene_id, False

    # Also check for semantically similar existing genes (same trigger prefix)
    data = load_json(GENES_PATH)
    for g in data["genes"]:
        if g.get("sacred") and lesson.get("sacred"):
            # Compare trigger overlap
            existing_triggers = set(g.get("trigger", "").lower().split("|"))
            new_triggers = set(lesson["trigger"].lower().split("|"))
            if len(existing_triggers & new_triggers) >= 2:
                print(f"Similar sacred gene already exists: {g['id']} ({g['name']})")
                print(f"  -> Re-activating existing gene instead of creating duplicate")
                return g["id"], False

    cmd = [
        sys.executable, "evolver_gene.py", "create",
        "--id", gene_id,
        "--name", lesson["name"],
        "--category", lesson["category"],
        "--strategy", lesson["strategy"],
        "--trigger", lesson["trigger"],
        "--action", lesson["action"],
        "--source", source,
    ]
    if lesson.get("sacred"):
        cmd.append("--sacred")

    result = subprocess.run(cmd, capture_output=True, text=True, cwd=os.path.dirname(os.path.abspath(__file__)))
    if result.returncode == 0:
        print(f"Created gene: {gene_id}")
        log_event(gene_id, "auto-create", f"Auto-evolved from failure log: {source}", "ok")
        return gene_id, True
    else:
        print(f"Failed to create gene: {result.stderr}")
        return gene_id, False


def activate_gene(gene_id, context):
    """Activate gene via evolver_gene.py CLI."""
    cmd = [sys.executable, "evolver_gene.py", "activate", gene_id, "--context", context, "--result", "ok"]
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=os.path.dirname(os.path.abspath(__file__)))
    if result.returncode == 0:
        print(f"Activated: {gene_id}")
        return True
    return False


def promote_gene(gene_id, force=False):
    """Promote gene to capsule via evolver_capsule.py CLI."""
    cmd = [sys.executable, "evolver_capsule.py", "promote", gene_id]
    if force:
        cmd.append("--force")
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=os.path.dirname(os.path.abspath(__file__)))
    if result.returncode == 0:
        print(f"Promoted to capsule: {gene_id}")
        return True
    else:
        print(f"Promote failed (needs more activations?): {result.stderr.strip()}")
        return False


def cmd_auto(args):
    signals = scan_log(args.log, args.scan_last_hours)
    if not signals:
        print("No failure signals detected. Nothing to evolve.")
        return

    print(f"Detected {len(signals)} failure signal(s):")
    for s in signals[:5]:
        print(f"  [{s['type']}] {s['line'][:100]}")
    print()

    lesson = extract_lesson(signals)
    if not lesson:
        print("No extractable lesson from these signals. Manual review needed.")
        return

    gene_id, created = create_gene(lesson, source=f"auto-scan:{args.log}")
    if created:
        for i, sig in enumerate(signals[:3]):
            activate_gene(gene_id, f"Auto-activation from {sig['type']}: {sig['line'][:60]}")

        if args.auto_promote:
            promote_gene(gene_id, force=True)
    else:
        # Gene already exists, just activate it more
        print(f"Gene exists. Activating additional times from new signals...")
        for i, sig in enumerate(signals[:2]):
            activate_gene(gene_id, f"Re-activation from {sig['type']}: {sig['line'][:60]}")

    print("\nAuto-evolution complete.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--log", default="/tmp/pretrain.log", help="Log file to scan")
    parser.add_argument("--scan-last-hours", type=int, default=2, help="How far back to scan")
    parser.add_argument("--auto-promote", action="store_true", help="Auto-promote to capsule after creation")
    args = parser.parse_args()
    cmd_auto(args)
