# Gen1 — Agent Self-Evolution System

> **Sacred rule:** `~/work/gen1/` holds **only** agent/research/evolver code. Training code lives in `~/work/small/`. Never mix.

## Overview

Gen1 is a Genetic Evolutionary Protocol (GEP) runtime that lets the agent observe its own behavior, codify rules as *genes*, promote proven genes to immutable *capsules*, and surface recommendations without explicit user mention.

It is completely separate from the LLM training pipeline (`pretrain_megatrain.py`, `test_pretrain.py`, etc.).

## Architecture

```
┌────────────────────────────────────────────────────────┐
│  User Message                                              │
└────────────────────────────────────────────────────────┘
                          │
                          ▼
              ├───────────────────────────────────├
              │  Silent Trigger Matching (genes.json)       │
              │  • Regex against every user message           │
              │  • No explicit mention required                │
              └───────────────────────────────────┘
                          │
            ┌───────────┐           ┌────────────────┐
            │ Sacred Gene    │           │ Non-Sacred Gene      │
            │ (hard rule)    │           │ (recommendation)     │
            │ → auto-apply   │           │ → warn user          │
            └────────────┘           └────────────────┘
                          │
                          ▼
              ├───────────────────────────────────├
              │  Gene Activation → increment counter          │
              │  → append to events.jsonl                      │
              └───────────────────────────────────┘
                          │
            ┌───────────────────────────────────┐
            │  Promote to Capsule (>=5 activations or --force) │
            │  • SHA-256 checksum locks gene content            │
            │  • Capsule is immutable — only gene can be edited  │
            └───────────────────────────────────┘
```

## Upstream Reference

Gen1 is a lightweight Python reimplementation inspired by the **EvoMap/evolver** upstream:

| | EvoMap/evolver | Gen1 (this repo) |
|---|---|---|
| Language | Node.js / JavaScript | Python 3 |
| Location | `~/work/evolver/` | `~/work/gen1/` |
| Gene store | `memory/` + `logs/` | `~/.hermes/profiles/agent-1/.evolver/gep/` |
| Tests | `npm test` | `python3 test_gen1.py` |
| Capsules | `SKILL.md` freeze | `capsules.json` + SHA-256 checksum |
| Audit | File-based | `events.jsonl` append-only |

Gen1 strips the Node.js runtime and keeps only the **gene/capsule/event** core, adapted for the Hermes agent environment. EvoMap/evolver remains the canonical upstream for new features (multi-agent swarms, adversarial evaluation, etc.).

## File Layout

| Path | Purpose |
|------|---------|
| `~/work/gen1/evolver_gene.py` | List, create, activate genes |
| `~/work/gen1/evolver_capsule.py` | Promote, verify, list capsules |
| `~/work/gen1/evolver_scan.py` | Scan logs for error signals |
| `~/work/gen1/search_arxiv.py` | ArXiv paper search |
| `~/work/gen1/search_github.py` | GitHub repo/code search |
| `~/work/gen1/search_web.py` | General web research |
| `~/work/gen1/research_and_apply.py` | Unified cross-source research |
| `~/work/gen1/test_gen1.py` | **25 tests** — must pass before any store/script change ships |
| `~/work/gen1/TEST_LOG.md` | Persistent markdown log of every test run (auto-generated) |
| `~/work/gen1/PROJECT.md` | This document |
| `~/.hermes/profiles/agent-1/.evolver/gep/genes.json` | Living gene registry |
| `~/.hermes/profiles/agent-1/.evolver/gep/capsules.json` | Immutable promoted genes |
| `~/.hermes/profiles/agent-1/.evolver/gep/events.jsonl` | Audit trail (append-only) |

## Gene Format

Every gene is a JSON object with exactly these fields:

```json
{
  "id": "sdcard-test-gate",
  "name": "Test Gate",
  "category": "safety",
  "strategy": "harden",
  "dna": "🧬",
  "trigger": "modify code|edit script|change pretrain",
  "action": "Run test_pretrain.py before any training script edit",
  "sacred": true,
  "source": "sdcard",
  "created": "2026-07-24T10:00:00Z",
  "activations": 0
}
```

**Rules:**
- `id` must start with `sdcard-`
- `dna` must be `🧬`
- `strategy` ∈ {`balanced`, `innovate`, `harden`, `repair-only`}
- `category` ∈ {`safety`, `workflow`, `optimization`}
- `sacred` genes are **hard rules** — agent applies them silently without asking
- Non-sacred genes are **recommendations** — agent surfaces them to user
- `trigger` and `action` must both be >5 characters

## Sacred Genes (Auto-Trigger)

These three are **never** overridden and fire silently on every turn:

| ID | Trigger | Action |
|----|---------|--------|
| `sdcard-test-gate` | `modify code|edit script|change pretrain` | Run `test_pretrain.py` (30 tests) before any training script edit |
| `sdcard-momentum-ema` | `momentum buffer|reset momentum` | Scale momentum buffer by `(1-beta)` before parameter updates |
| `sdcard-dont-hardcode-secrets` | `hardcode token|embed secret|paste API key` | Use `HF_TOKEN` env var only; never commit secrets |

## Test SDLC

```
┌────────────────────────────────────────────────┐
│  Want to change a gene / evolver script / store schema?  │
│  → python3 test_gen1.py                                  │
│  → All 25 must pass                                       │
│  → git commit                                            │
└────────────────────────────────────────────────┘
```

**Test log:** Every run appends a markdown table to `TEST_LOG.md` with:
- Timestamp
- Pass / fail counts
- Per-test duration
- **Exact failure reason** (assertion message or full traceback for errors)

## How to Run

```bash
cd ~/work/gen1
python3 test_gen1.py        # run all 25 tests, auto-log to TEST_LOG.md
python3 evolver_gene.py list
python3 evolver_gene.py create --id sdcard-foo --name "Foo" --trigger "bar" --action "baz" --category workflow --strategy balanced --source manual
python3 evolver_gene.py activate sdcard-foo --context "user asked" --result "applied"
python3 evolver_capsule.py promote sdcard-foo       # requires >=5 activations
python3 evolver_capsule.py promote sdcard-foo --force
python3 evolver_capsule.py verify sdcard-foo
python3 evolver_scan.py --file /tmp/pretrain.log --pattern "ERROR,CRITICAL,NaN"
```

## Design Principles

1. **Silent by default** — Genes match against every user message without explicit mention.
2. **Separation of concerns** — `~/work/gen1/` is agent brain; `~/work/small/` is training muscle.
3. **Immutable capsules** — Once promoted, a gene's logic is checksummed and frozen. Edits require demotion first.
4. **Audit everything** — Every activation, promotion, and test failure is timestamped in `events.jsonl` or `TEST_LOG.md`.
5. **Sacred > all** — Safety-critical genes (`test-gate`, `dont-hardcode-secrets`) override any conflicting behavior.
