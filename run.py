#!/usr/bin/env python3
"""Medtech Venture Scout -- Phase 1 CLI.

Fetches grant signals from UKRI Gateway to Research (UK) and CORDIS (EU
Horizon Europe -- covers France, Switzerland, and every other EU/associated
country), filters to the diagnostics/IVD/microfluidics domain, scores them,
clusters them into candidate Ventures (Phase 4), diffs against previous
runs, optionally synthesises analyst commentary via the Claude API, and
writes a markdown report.

Usage:
    python run.py                        # full run, writes report + updates state
    python run.py --dry-run              # don't update state (re-run without marking things "seen")
    python run.py --no-claude            # skip Claude synthesis even if a key is set
    python run.py --no-cordis            # GtR (UK) only, skip the EU Horizon fetch
    python run.py --limit 40             # cap how many signals go into the report
    python run.py --out reports/foo.md   # custom output path

Requires: `pip install -r requirements.txt`
Optional: set ANTHROPIC_API_KEY in the environment (or a .env file) for
analyst commentary. Without it, the report still generates in full.
"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import date
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

from core import domain
import json

from core.cluster import build_ventures, company_key
from core.domain import COMPANY_LED_LIST, DOMAIN_LABEL, DOMAIN_NAME, DOMAIN_TITLE, WATCHLIST_PATH, lead_org_is_company
from core.ip_priority import patent_priorities
from core.score import score_signals
from core.subsector import apply_report_quota, assign_subsectors, prune_old_ventures
from core.domain import SUBSECTOR_MIN_IN_REPORT
from report import company_led
from report.markdown import _watchlist_section, ai_native_section, build_filtered_report, build_report
from sources import companies_house
from sources import cordis, gtr
from state.store import DEFAULT_STATE_PATH, load_seen_keys, save_seen_keys
from synth.claude import synthesize_commentary

# medtech keeps its original paths; every other profile gets its own report and
# "seen" state folders so reports and new-since-last-run diffs never mix. The GtR
# name cache and Companies House cache stay shared (they are domain-independent).
_ROOT = Path(__file__).resolve().parent
if DOMAIN_NAME == "medtech":
    DEFAULT_OUT_DIR = _ROOT / "reports"
    REPORT_PREFIX = "medtech-scout"
    DOMAIN_STATE_PATH = DEFAULT_STATE_PATH
else:
    DEFAULT_OUT_DIR = _ROOT / "reports" / DOMAIN_NAME
    REPORT_PREFIX = f"{DOMAIN_NAME}-scout"
    DOMAIN_STATE_PATH = DEFAULT_STATE_PATH.parent / DOMAIN_NAME / "history.json"

# SCOUT_DOMAIN=ai adds three AI-native sources and covers UK, EU and India:
# OpenAlex company-affiliated papers (arXiv included), GitHub orgs publishing
# deep-tech AI code, and Hugging Face orgs as corroboration. India has no public
# grant API, so it relies on those plus the manual watchlist (watchlists/ai.json).
AI_NATIVE = DOMAIN_NAME == "ai"


def load_watchlist(path: Path = WATCHLIST_PATH) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, json.JSONDecodeError) as exc:
        logging.getLogger("run").warning("Could not read watchlist %s: %s", path, exc)
        return None


def configure_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=None, help="Output markdown file path")
    parser.add_argument("--limit", type=int, default=100, help="Max signals to include in the report")
    parser.add_argument("--no-claude", action="store_true", help="Skip Claude synthesis")
    parser.add_argument("--no-cordis", action="store_true", help="Skip CORDIS (EU Horizon) fetch, GtR only")
    parser.add_argument("--dry-run", action="store_true", help="Don't update the seen-signals state file")
    parser.add_argument("--state-path", type=Path, default=DOMAIN_STATE_PATH, help="Path to state JSON file")
    parser.add_argument("--no-gtr", action="store_true", help="Skip GtR (UK grants)")
    parser.add_argument("--no-openalex", action="store_true", help="(ai) skip OpenAlex papers")
    parser.add_argument("--no-github", action="store_true", help="(ai) skip GitHub orgs")
    parser.add_argument("--no-hf", action="store_true", help="(ai) skip Hugging Face corroboration")
    parser.add_argument("-v", "--verbose", action="store_true", help="Debug logging")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    configure_logging(args.verbose)
    logger = logging.getLogger("run")

    logger.info("Profile: %s (%s)", DOMAIN_NAME, DOMAIN_LABEL)
    signals = []
    if not args.no_gtr:
        logger.info("Fetching signals from Gateway to Research...")
        try:
            signals = gtr.fetch_signals()
        except Exception:
            if not AI_NATIVE:
                logger.exception("Fatal error fetching GtR signals -- aborting run")
                return 1
            logger.exception("GtR fetch failed; continuing with the other sources")

    if not args.no_cordis:
        logger.info("Fetching signals from CORDIS (EU Horizon Europe)...")
        try:
            cordis_signals = cordis.fetch_signals()
            signals.extend(cordis_signals)
        except Exception:
            logger.exception("CORDIS fetch failed; continuing with GtR signals only")
    else:
        logger.info("Skipping CORDIS (--no-cordis)")

    if AI_NATIVE:
        from sources import github_orgs, openalex
        if not args.no_openalex:
            logger.info("Fetching company-affiliated AI papers from OpenAlex...")
            try:
                signals.extend(openalex.fetch_signals())
            except Exception:
                logger.exception("OpenAlex fetch failed; continuing without it")
        if not args.no_github:
            logger.info("Fetching deep-tech AI GitHub organisations...")
            try:
                signals.extend(github_orgs.fetch_signals())
            except Exception:
                logger.exception("GitHub fetch failed; continuing without it")

    if not signals:
        logger.warning("No domain-matching signals found this run. Writing an empty report.")

    logger.info("Scoring %d signals (preliminary pass)...", len(signals))
    # Two-pass scoring is necessary, not cosmetic: GtR signals don't have
    # real organisation names until resolve_names() runs (only UUIDs before
    # that), so the company-vs-university bonus in core.score can't fire on
    # a first pass. Score once to pick a generous candidate pool for name
    # resolution (wider than the final report limit, so a real company
    # signal that scored modestly before resolution doesn't get excluded
    # before it even gets a chance to earn its company bonus), resolve names
    # for that pool, then re-score for real and take the final top --limit.
    preliminary = score_signals(signals)
    candidate_pool_size = max(args.limit * 3, 150)
    candidates = preliminary[:candidate_pool_size]

    if COMPANY_LED_LIST:
        # Small-pool domains: resolve the lead organisation of EVERY signal so
        # the full company-led list doesn't depend on the preliminary cut, and
        # make sure all company-led projects get full resolution and scoring.
        logger.info("Resolving lead organisations for all %d signals (company-led list)...", len(preliminary))
        try:
            gtr.resolve_lead_orgs(preliminary)
        except Exception:
            logger.exception("Lead-organisation resolution failed; company-led list may be incomplete")
        in_pool = {id(s) for s in candidates}
        extra = [s for s in preliminary if id(s) not in in_pool and lead_org_is_company(s)]
        candidates = candidates + extra
        logger.info("Added %d company-led signals outside the preliminary pool", len(extra))

    logger.info("Resolving organisation/person names for %d candidates...", len(candidates))
    try:
        gtr.resolve_names(candidates)
    except Exception:
        logger.exception("Name resolution failed; continuing with unresolved organisations/people")

    logger.info("Scoring %d candidates (final pass, with resolved names)...", len(candidates))
    candidates = score_signals(candidates)

    if AI_NATIVE and not args.no_hf:
        from sources import huggingface
        logger.info("Checking Hugging Face for candidate companies...")
        try:
            hf_signals = huggingface.corroborate(candidates)
            if hf_signals:
                candidates = score_signals(candidates + hf_signals)
        except Exception:
            logger.exception("Hugging Face corroboration failed; continuing without it")
    scored = candidates[: args.limit]
    assign_subsectors(candidates)   # no-op for profiles without sub-sectors
    scored = apply_report_quota(candidates, args.limit, SUBSECTOR_MIN_IN_REPORT)

    logger.info("Clustering candidates into ventures (Phase 4)...")
    # Cluster over the full candidate pool, not just the final top --limit --
    # a company with 3 grants where only 1 makes the report's score cutoff
    # should still show its full cluster, not an artificially truncated one.
    ventures = build_ventures(candidates)
    multi_signal_ventures = [v for v in ventures if len(v.signals) >= 2]
    logger.info(
        "%d ventures found, %d are multi-signal clusters",
        len(ventures), len(multi_signal_ventures),
    )

    # Companies House enrichment (no-op without COMPANIES_HOUSE_API_KEY). Order matters
    # when the per-run call cap bites: repeat-funded clusters first, then the report's
    # signals, then the rest of the candidate pool (cached, so later runs finish the job).
    try:
        to_enrich: dict[int, object] = {}
        for v in multi_signal_ventures:
            for s in v.signals:
                to_enrich[id(s)] = s
        for s in scored:
            to_enrich.setdefault(id(s), s)
        for s in candidates:
            to_enrich.setdefault(id(s), s)
        companies_house.enrich(list(to_enrich.values()))
        changed = companies_house.apply_register_adjustments(candidates)
        if changed:
            logger.info("Register adjustments changed %d scores; re-ranking and re-clustering", changed)
            candidates = sorted(candidates, key=lambda s: s.score, reverse=True)
            scored = apply_report_quota(candidates, args.limit, SUBSECTOR_MIN_IN_REPORT)
            ventures = build_ventures(candidates)
        ventures = prune_old_ventures(ventures, candidates)
    except Exception as exc:  # noqa: BLE001 - enrichment must never break a run
        logger.warning("Companies House enrichment failed, continuing without it: %s", exc)

    logger.info("Diffing against previous state (%s)...", args.state_path)
    seen_before = load_seen_keys(args.state_path)
    current_keys = {s.dedup_key() for s in scored}
    if AI_NATIVE:   # papers/GitHub/HF rank in their own section, so track them too
        current_keys |= {s.dedup_key() for s in candidates if s.source in ("openalex", "github", "huggingface")}
    new_keys = current_keys - seen_before
    logger.info("%d signals new since last run", len(new_keys))

    commentary = None
    if not args.no_claude:
        logger.info("Requesting analyst commentary from Claude...")
        commentary = synthesize_commentary(scored, domain_label=DOMAIN_LABEL)
        if commentary is None:
            logger.warning("Claude commentary unavailable this run -- falling back to templated notes")
    else:
        logger.info("Skipping Claude synthesis (--no-claude)")

    logger.info("Building report...")
    ip_findings = patent_priorities(candidates)
    out_path = args.out or (DEFAULT_OUT_DIR / f"{REPORT_PREFIX}-{date.today().isoformat()}.md")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    extra_sections = None
    if COMPANY_LED_LIST:
        csv_name = (out_path.stem.replace("-scout-", "-company-led-") if "-scout-" in out_path.stem
                    else out_path.stem + "-company-led")
        csv_path = out_path.with_name(csv_name + ".csv")
        n_led = company_led.write_csv(candidates, csv_path)
        logger.info("Company-led list: %d projects written to %s", n_led, csv_path)
        extra_sections = company_led.markdown_section(candidates, csv_name=csv_path.name)

    report_kwargs = {}
    if AI_NATIVE:
        pipeline_keys = {company_key(o) for s in candidates for o in s.organisations}
        extra_sections = ((extra_sections or []) + ai_native_section(candidates, new_keys)
                          + _watchlist_section(load_watchlist(), pipeline_keys))
        report_kwargs = {
            "data_sources": "UKRI Gateway to Research + CORDIS (EU Horizon Europe) + OpenAlex "
                            "(papers incl. arXiv) + GitHub + Hugging Face",
            "funnel_note": (
                "> Coverage: UK (GtR grants, papers, GitHub), EU (CORDIS grants, papers, GitHub), India "
                "(papers, GitHub, manual watchlist; no public grant API). Signals are ranked by topic "
                "proximity (an AI method plus a deep-tech application), company vs. university, and grant "
                "track where there is one. Hugging Face only corroborates companies found elsewhere."
            ),
        }
    report_text = build_report(
        scored, new_keys=new_keys, commentary=commentary, ventures=ventures,
        domain_label=DOMAIN_LABEL, title=DOMAIN_TITLE, ip_findings=ip_findings,
        extra_sections=extra_sections, **report_kwargs,
    )
    out_path.write_text(report_text, encoding="utf-8")
    logger.info("Report written to %s", out_path)

    if domain.REJECTED:
        filtered_path = out_path.with_name(f"{REPORT_PREFIX}-filtered-{date.today().isoformat()}.md")
        filtered_path.write_text(build_filtered_report(domain.REJECTED), encoding="utf-8")
        logger.info("%d filtered-out texts logged to %s", len(domain.REJECTED), filtered_path)

    if not args.dry_run:
        save_seen_keys(current_keys, args.state_path)
        logger.info("State updated: %d signal keys now marked seen", len(current_keys))
    else:
        logger.info("--dry-run set: state file not updated")

    print(f"\nDone. {len(scored)} signals scored, {len(new_keys)} new. Report: {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
