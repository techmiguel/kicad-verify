import argparse
import copy
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

from . import (__version__, attest, config, interface, manifest, netlist, outputs, provenance, report, requirements,
               review, signoff, waivers)
from .checks import assertions, board as board_mod
from .checks import circuit, dfm, ercset, fab, happy, interconnect, isolation, kicad_cli, parity, parts, verify
from .report import FAIL, PASS, SKIP, WARN, Result, count

EXIT_OK, EXIT_BLOCKED, EXIT_CONFIG, EXIT_NO_PROJECT = 0, 1, 2, 3
PROJECT_COMMANDS = (
    ("init", "create verification/pcb/ with templates (and, with --ci github or github-pr, a CI workflow)"),
    ("verify", "run the deterministic verifiers and evaluate every requirement against a gate"),
    ("review", "verify, then run the independent reviewer (Claude Code CLI)"),
    ("release", "fab gate + review + sign-offs, then write the release manifest"),
    ("audit", "check that the files still match the release manifest"),
    ("attest", "verify and write an in-toto attestation"),
    ("status", "project status and the last verification, as JSON"),
    ("requirements", "list the requirement set (traceability table) or lint it"),
    ("interface", "export the board STEP and interface JSON for mechanical checks"),
    ("datasheets", "download the datasheets linked from the schematic"),
    ("tokens", "token usage of the AI sessions driving this project: initial estimate vs running consumption"),
    ("agent-review", "verify, then an agent pass that classifies every finding with citations "
                     "from the design and the datasheets"),
    ("vision-review", "verify, then a vision pass over the board renders: what the eye catches "
                      "that geometry misses (claude, any shell backend, or manual)"),
    ("ship", "is the board ready to order? Builds the fab's package from the board, verifies the board and "
             "the package, and answers READY or NOT READY with what to fix"),
)


def _filter_disabled(results, disabled):
    return [r for r in results if r.check_id not in disabled
            and not any(d.endswith("*") and r.check_id.startswith(d[:-1]) for d in disabled)]


def _lint(proj):
    dfm.apply_profile_source(proj["requirements"], proj["params"])
    isolation.apply_sources(proj["requirements"], proj["params"])
    return requirements.lint(proj["requirements"], proj["excluded"], assertions.TYPES)


def _ambiguous(root):
    found = config.discover(root)
    names = "\n".join(f"  {os.path.relpath(k['pro'], root)}" for k in found)
    return (f"{len(found)} KiCad projects under {root}; kicad-verify reviews one board at a time. Choose one:\n"
            f"{names}\n  kicadverify init {root} --board <one of them>"
            "   (or `board:` in verification/pcb/project.yaml)")


def checks(root, proj, mode):
    """Every deterministic verifier. Returns (results before waivers, designs, kicad-happy summaries)."""
    params = proj["params"]
    cache = proj["dir"] / "reports"
    ev_dir = cache / "evidence"
    kicads = config.discover(root)
    results, designs, kh_summaries, jobs, labelled = [], {}, {}, [], []
    if not kicads:
        results.append(Result("DISCOVER", SKIP, "no KiCad project found"))
    elif len(kicads) > 1:  # never mixed: the checks and the design hash are about one board
        results.append(Result("DISCOVER", FAIL, _ambiguous(root).replace("\n", " ")))
        kicads = []
    gerber_dir = None
    gerbers, _, _, _ = fab.find_outputs(root, params)
    if gerbers:
        gerber_dir = gerbers[0].parent
    for k in kicads:
        label = k["label"]
        labelled.append((label, k))
        nl, b = None, None
        if k["sch"].exists():
            try:
                nl = netlist.load(k["sch"], cache)
            except FileNotFoundError as e:
                # no kicad-cli on this machine says nothing about the design: the checks that need a
                # netlist are not run, which the report shows, but nothing FAILs for it
                results.append(Result("PCB-NETLIST", WARN, f"{label}: no netlist, kicad-cli is not installed "
                                      f"here ({e.filename or e}); the checks that need one are not run",
                                      outcome=report.NOT_VERIFIABLE))
            except Exception as e:
                results.append(Result("PCB-NETLIST", FAIL, f"{label}: netlist export failed: {e}"))
        designs[label] = nl
        try:
            cres, _ = circuit.run(nl, label, params)
            for r in cres:
                r.evidence = r.evidence or [k["sch"]]
            results += cres
        except Exception as e:
            results.append(Result("CIR-ENGINE", FAIL, f"{label}: circuit checks crashed: {e}"))
        try:
            results += interconnect.run(nl, root, label, params, cache)
        except Exception as e:
            results.append(Result("BRD-LINK-001", FAIL, f"{label}: board-to-board check crashed: {e}"))
        if k["pcb"].exists():
            try:
                b = board_mod.load(k["pcb"])
            except Exception as e:
                results.append(Result("PCB-PARSE", FAIL, f"{label}: could not parse the PCB: {e}"))
            # one checker that crashes must not take the others with it: each group reports its
            # own crash and the rest still run (open-ambient-sensor lost parity, DFM and fab
            # checks to a crash in the decoupling check)
            steps = (("board checks", board_mod.run, (b, label, proj, k["pcb"], nl), {"refill": mode == "full"}),
                     ("parity", parity.run, (b, nl, label), {"params": params}),
                     ("DFM", dfm.run, (b, k["pro"], label, params, k["pcb"]), {}),
                     ("isolation", isolation.run, (b, k["pro"], label, params, k["pcb"]), {}),
                     ("fab outputs", fab.run, (root, k["pcb"], b, label, params, mode), {}),
                     ("ERC settings", lambda *a: [ercset.run(*a)], (k["pro"], label), {}))
            for what, step, args, kw in steps if b else ():
                try:
                    results += step(*args, **kw)
                except Exception as e:
                    results.append(Result("PCB-PARSE", FAIL, f"{label}: {what} crashed: {e}"))
        try:
            results += parts.run(nl, b, label, params, root)
        except Exception as e:
            results.append(Result("PART-ENGINE", FAIL, f"{label}: part data checks crashed: {e}"))
        dnp = {fp["ref"] for fp in b["footprints"] if fp["dnp"]} if b else set()
        try:
            results += assertions.run(proj["requirements"], nl, b, label)
        except Exception as e:
            results.append(Result("ASSERT-ENGINE", FAIL, f"{label}: assertions crashed: {e}"))
        if (params.get("kicad_happy") or {}).get("enabled", True):
            try:
                kh = happy.analyze(k, gerber_dir if mode == "full" else None, cache / "kicad_happy" / label, params)
                results += happy.to_results(kh, label, params, dnp,
                                            circuit.Circuit(nl, params) if nl else None,
                                            happy.project_severities(k.get("pro")))
                kh_summaries[label] = happy.summary_for_review(kh)
            except Exception as e:
                results.append(Result("KH-ENGINE", WARN, f"{label}: kicad-happy failed: {e}",
                                      outcome=report.NOT_VERIFIABLE))
        if mode == "full":
            if k["pcb"].exists():
                jobs.append(lambda p=k["pcb"], lab=label, d=dnp: kicad_cli.drc(p, lab, ev_dir, d))
                jobs.append(lambda kk=k: _interface(kk, params, proj))
            jobs.append(lambda s=k["sch"], lab=label, n=nl: kicad_cli.erc(s, lab, ev_dir, params, n))
    if jobs:  # ERC, DRC and the STEP export take tens of seconds each: run them in parallel
        with ThreadPoolExecutor(max_workers=4) as ex:
            for r in ex.map(lambda j: j(), jobs):
                results += r
    for lab, kk in labelled:  # second-source pass: tag what the engine also reports
        try:
            results = verify.gate(results, lab, params, ev_dir if mode == "full" else None, pro=kk.get("pro"))
        except Exception as e:
            results.append(Result("VERIFY-GATE", WARN, f"{lab}: second-source gate failed: {e}",
                                  outcome=report.NOT_VERIFIABLE))
    return results, designs, kh_summaries


def intent_check(prov, root):
    """GEN-INTENT-001: the design intent the board is judged against is declared."""
    i = prov["intent"]
    f = (i.get("file") or {}).get("path") or f"{config.DIRNAME}/{provenance.INTENT_FILE}".replace("\\", "/")
    if not i["present"]:
        return report.not_verifiable("GEN-INTENT-001", "no design intent file", f"write {f}")
    total = len(i["declared"]) + len(i["missing"])
    if not total:
        return report.not_verifiable("GEN-INTENT-001", f"{f} declares no fields ('- Field: value' lines)")
    gaps = [{"key": waivers.vkey("intent", m), "text": f"{m}: not declared"} for m in i["missing"]]
    return Result("GEN-INTENT-001", PASS, f"{len(i['declared'])}/{total} intent fields declared "
                  f"(intent {i['digest'][7:19]})", evidence=[Path(root) / f],
                  coverage=report.coverage("design intent fields", total, gaps))


def review_key(prov, reqs_hash):
    """What a review depends on besides the design: the requirements it judged, the intent and context
    it was given, the datasheets it could quote and the prompt it ran with."""
    return provenance.digest({"requirements": reqs_hash, "intent": prov["intent"]["digest"],
                              "datasheets": provenance.digest(prov["artifacts"]["groups"]["datasheets"]),
                              "prompt": prov["policy"]["components"]["reviewer_prompt"]})


def finish(root, proj, mode, raw_results, dh=None, review_note=None, prov=None, review_prov=None):
    """Waivers, requirement verdicts, gates and report files from the raw verifier results."""
    root = Path(root)
    dh = dh or config.design_hash(root)
    prov = prov or provenance.collect(root, proj)
    results = waivers.apply(_filter_disabled(copy.deepcopy(raw_results), proj["disabled"]), proj["waivers"])
    reqs = proj["requirements"]
    dfm.apply_profile_source(reqs, proj["params"])
    isolation.apply_sources(reqs, proj["params"])
    ver = requirements.verification(reqs, proj["excluded"], results, root, mode, proj["params"], _lint(proj))
    if review_note:
        for v in ver["requirements"]:
            if v["method"] == "model" and v["status"] == report.NOT_RUN:
                v["reason"] += f" ({review_note})"
    rep = report.build(proj["project"]["name"], mode, results, report.tool_versions(config.KICAD_CLI), {
        "status": proj["project"]["status"], "design_hash": dh,
        "requirements_hash": requirements.requirements_hash(reqs),
        "human_pending": signoff.pending(root, reqs, prov["policy"]), "verification": ver, "provenance": prov,
        "review_provenance": review_prov})
    cache = proj["dir"] / "reports"
    report.write(cache / "verify_report.json", rep)
    (cache / "verification_report.md").write_text(outputs.markdown(rep), encoding="utf-8")
    return rep, results


def analyse(root, mode="full", proj=None, extra=()):
    """Runs every deterministic check, adds the current sign-offs and the last review when it is still
    valid for this design, and evaluates every requirement. Returns (report dict, context).
    `proj` replaces the project as loaded from disk (ship's run points params.fab at its package);
    `extra` results join the deterministic ones."""
    root = Path(root)
    proj = proj or config.load_project(root)
    dh = config.design_hash(root)
    det, designs, kh = checks(root, proj, mode)
    prov = provenance.collect(root, proj, sorted(kh))
    raw = det + list(extra) + [intent_check(prov, root)] + signoff.results(root, proj["requirements"], dh,
                                                                           prov["policy"])
    rkey = review_key(prov, requirements.requirements_hash(proj["requirements"]))
    rev, why, rprov = review.load_current(proj, dh, rkey)
    rep, results = finish(root, proj, mode, raw + (rev or []), dh, None if rev else why, prov, rprov)
    return rep, {"proj": proj, "designs": designs, "kh": kh, "raw": raw, "results": results, "dh": dh,
                 "review_current": rev is not None, "prov": prov, "review_key": rkey}


def _interface(k, params, proj):
    try:
        f = interface.export(k, params, proj["dir"] / "interface")
        return [Result("PCB-IFACE-001", PASS, f"{k['label']}: board interface at {f.name}", evidence=[f])]
    except Exception as e:
        return [Result("PCB-IFACE-001", WARN, f"{k['label']}: board interface export failed: {e}")]


def do_review(root, model=None, rep=None, ctx=None):
    """Runs the independent reviewer and re-evaluates the requirements with its results.
    Returns (review results after waivers, review report dict, updated verification report)."""
    if rep is None:
        rep, ctx = analyse(root, "full")
    proj = ctx["proj"]
    model = model or proj["project"].get("reviewer_model") or (proj["params"].get("review") or {}).get("model", "opus")
    reqs_model = [r for r in proj["requirements"] if r["method"] == "model"]
    bdir, reqs = review.build_bundle(proj["root"], proj, ctx["designs"], rep, ctx["kh"])
    timeout = int((proj["params"].get("review") or {}).get("timeout_s", 1800))
    rkey = ctx["review_key"]
    rprov = review.provenance_of(proj["root"], bdir, ctx["prov"], rkey)
    try:
        raw, meta = review.run_reviewer(proj["root"], bdir, model, timeout)
    except Exception as e:
        res = [Result("REV-RUN", FAIL, f"reviewer did not run: {e}")]
        review.write_report(proj, {"model": model, "error": str(e)}, [], [], [], rkey, rprov)
        rep2, _ = finish(root, proj, rep["mode"], ctx["raw"] + res, ctx["dh"], prov=ctx["prov"])
        return res, None, rep2
    (bdir / "reviewer_raw.json").write_text(json.dumps(raw, indent=1, ensure_ascii=False), encoding="utf-8")
    results, detail, extras = review.judge(raw, reqs, proj["root"], bdir)
    rprov["reviewer"] = meta
    rr, path = review.write_report(proj, meta, detail, extras, results, rkey, rprov)
    rep2, waived = finish(root, proj, rep["mode"], ctx["raw"] + results, ctx["dh"], prov=ctx["prov"],
                          review_prov=rprov)
    ids = {r["id"] for r in reqs_model} | {"REV-EXTRA"}
    return [r for r in waived if r.check_id in ids], rr, rep2


def _print_review(results, rr):
    lines = []
    for r in results:
        lines.append(f"  {r.status:<4} {r.check_id}: {r.detail}")
        for e in r.evidence[:3]:
            if isinstance(e, dict):
                lines.append(f"       evidence: {e.get('path')} [{e.get('locator', '')}] \"{e.get('quote', '')[:80]}\"")
        for v in r.violations[:6]:
            if v["text"] != r.detail:
                lines.append(f"       - {v['text']}")
    meta = (rr or {}).get("reviewer") or {}
    head = f"review ({meta.get('model')}, {meta.get('duration_s')} s, ${meta.get('cost_usd')})"
    return head + "\n" + "\n".join(lines)


def _emit(rep, a, gate):
    if getattr(a, "junit", None):
        Path(a.junit).write_text(outputs.junit(rep), encoding="utf-8")
    if getattr(a, "markdown", None):
        with open(a.markdown, "a" if a.markdown.endswith("STEP_SUMMARY") else "w", encoding="utf-8") as f:
            f.write(outputs.markdown(rep, gate))


def _exit(rep, gate):
    if any(x["level"] == "error" for x in rep["verification"]["lint"]):
        print("Requirement set has errors (`kicadverify requirements --lint`).", file=sys.stderr)
        return EXIT_CONFIG
    return EXIT_OK if rep["verification"]["gates"][gate]["pass"] else EXIT_BLOCKED


def _side_results(path, fast):
    """(results after waivers, design hash) of one project tree, deterministic checks only."""
    root, _ = config.find_root(Path(path))
    if root is None:
        raise SystemExit(f"No KiCad project found from {path}")
    proj = config.load_project(root)
    raw = _filter_disabled(checks(root, proj, "fast" if fast else "full")[0], proj["disabled"])
    return waivers.apply(copy.deepcopy(raw), proj["waivers"]), config.design_hash(root)


def _diff_cmd(a):
    """kicadverify diff REV_A REV_B: the findings of two revisions, side by side. A check reports
    itself; the diff is what moved: statuses that changed, findings B added, findings B cleared."""
    sides = {}
    for tag, path in (("a", a.path_a), ("b", a.path_b)):
        try:
            sides[tag] = _side_results(path, a.fast)
        except SystemExit as e:
            print(e, file=sys.stderr)
            return EXIT_NO_PROJECT
    by_id = {}
    for tag in ("a", "b"):
        for r in sides[tag][0]:
            by_id.setdefault(r.check_id, {})[tag] = r
    status_changes, introduced, resolved = [], [], []
    for cid, sides_of in sorted(by_id.items()):
        ra, rb = sides_of.get("a"), sides_of.get("b")
        if ra and rb and ra.status != rb.status:
            status_changes.append({"check": cid, "a": ra.status, "b": rb.status})
        ka = {v["key"] for v in (ra.violations if ra else [])}
        kb = {v["key"] for v in (rb.violations if rb else [])}
        introduced += [{"check": cid, "finding": v["text"]} for v in (rb.violations if rb else [])
                       if v["key"] not in ka]
        resolved += [{"check": cid, "finding": v["text"]} for v in (ra.violations if ra else [])
                     if v["key"] not in kb]
    quiet = len(by_id) - len(status_changes) - len({d["check"] for d in introduced + resolved})
    if a.json:
        print(json.dumps({"design_hash_a": sides["a"][1], "design_hash_b": sides["b"][1],
                          "status_changes": status_changes, "introduced": introduced,
                          "resolved": resolved}, indent=2, ensure_ascii=False))
        return 0
    print(f"diff {sides['a'][1][:12]} -> {sides['b'][1][:12]} "
          f"({'fast' if a.fast else 'full'} mode)")
    for c in status_changes:
        print(f"  {c['check']:<16} {c['a']:<4} -> {c['b']}")
    for tag, rows, head in (("b", introduced, "new findings (in the second tree)"),
                            ("a", resolved, "resolved (only in the first tree)")):
        if rows:
            print(f"\n{head}:")
            for d in rows:
                side = "B" if tag == "b" else "A"
                print(f"  [{side}] {d['check']}: {d['finding'][:110]}")
    print(f"\n{quiet} of {len(by_id)} checks unchanged")
    return 0


def build_parser():
    ap = argparse.ArgumentParser(prog="kicadverify",
                                 description="Requirements-based verification for KiCad 10 projects: every "
                                             "requirement has a source, a verification method, evidence and a status "
                                             "(VERIFIED / FAILED / NOT_VERIFIABLE / NOT_RUN); gates decide from them.",
                                 epilog="Start with `kicadverify init PATH`, "
                                        "then `kicadverify verify PATH --gate fab`.")
    ap.add_argument("--version", action="version", version=f"kicad-verify {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True, metavar="COMMAND")
    for name, help_ in PROJECT_COMMANDS:
        p = sub.add_parser(name, help=help_, description=help_)
        p.add_argument("path", nargs="?", default=".", help="KiCad project directory (default: current directory)")
        if name in ("verify", "review", "release"):
            p.add_argument("--junit", help="write a JUnit XML report (one test case per requirement)")
            p.add_argument("--markdown", help="write the Markdown report (appends when the path ends in STEP_SUMMARY)")
            p.add_argument("--json", action="store_true", help="print the full JSON report")
        if name == "verify":
            p.add_argument("--fast", action="store_true", help="skip ERC/DRC, Gerber re-plot and STEP export")
            p.add_argument("--all", action="store_true", help="also list VERIFIED requirements and PASS/SKIP checks")
            p.add_argument("--gate", choices=requirements.GATES, default="dev",
                           help="gate that decides the exit code (default dev: only FAILED blocks; fab: ready to "
                                "fabricate; release: everything VERIFIED)")
        if name in ("review", "release"):
            p.add_argument("--model", help="reviewer model (default: project reviewer_model)")
        if name == "agent-review":
            p.add_argument("--model", help="reviewer model (default: project reviewer_model)")
            p.add_argument("--runner",
                           help="agent backend: a shell command that reads the review prompt on stdin "
                                "and answers claude-style JSON on stdout, or `manual` to prepare the "
                                "review workspace for an agent you run yourself")
            p.add_argument("--fix", action="store_true",
                           help="apply validated real_defect fixes to a copy of the project and "
                                "re-run the full verifier on it as the gate")
        if name == "vision-review":
            p.add_argument("--model", help="reviewer model (default: project reviewer_model)")
            p.add_argument("--runner",
                           help="reviewer backend: a shell command that reads the review prompt on stdin "
                                "and answers claude-style JSON on stdout, or `manual` to prepare the "
                                "vision workspace for a reviewer you run yourself")
        if name in ("verify", "review", "release", "attest"):
            p.add_argument("--attest", action="store_true", default=name in ("release", "attest"),
                           help="write an in-toto attestation of this verification to verification/pcb/attestations/")
            p.add_argument("--sign-key", default=os.environ.get("KICAD_VERIFY_SIGN_KEY"),
                           help="SSH private key to sign the attestation (ssh-keygen -Y sign); "
                                "default $KICAD_VERIFY_SIGN_KEY")
        if name == "ship":
            from .ship import FABS
            p.add_argument("--fab", choices=sorted(FABS), default="jlcpcb",
                           help="the fab to order from (default jlcpcb)")
            p.add_argument("--no-assembly", action="store_true", help="bare boards: no BOM, no CPL")
            p.add_argument("--out", help="package folder (default verification/pcb/ship/FAB)")
            p.add_argument("--json", action="store_true", help="print the ship manifest as JSON")
        if name == "release":
            p.add_argument("--rerun-review", action="store_true",
                           help="run the reviewer even when a review for this exact design is on record")
        if name == "init":
            p.add_argument("--ci", choices=["github", "github-pr"],
               help="also write a CI workflow: github runs the verify on every push and PR; "
                    "github-pr is the PR bot that comments the findings on the PR")
            p.add_argument("--board", help="the .kicad_pro to verify when the folder holds several boards "
                                           "(recorded as `board:` in verification/pcb/project.yaml)")
        if name == "requirements":
            p.add_argument("--lint", action="store_true", help="validate the requirement set; exit 2 on errors")
            p.add_argument("--markdown", action="store_true", help="print the requirement table as Markdown")
        if name == "audit":
            p.add_argument("--manifest", help="manifest to check (default verification/pcb/release/manifest.json)")
    p = sub.add_parser("diff", help="run the verifiers on two revisions of the project and compare "
                                    "their findings: what a change introduced, resolved or moved")
    p.add_argument("path_a", help="first revision's project directory (or .kicad_pro)")
    p.add_argument("path_b", help="second revision's project directory (or .kicad_pro)")
    p.add_argument("--fast", action="store_true", help="skip ERC/DRC, Gerber re-plot and STEP export")
    p.add_argument("--json", action="store_true", help="print the diff as JSON")
    p = sub.add_parser("signoff", help="record a human sign-off for the current design")
    p.add_argument("id", help="human requirement, e.g. HUM-FIT-001")
    p.add_argument("--by", required=True, help="who checked it")
    p.add_argument("--note", default="", help="what was checked and how")
    p.add_argument("--fail", action="store_true", help="record that the check found the requirement NOT met")
    p.add_argument("--path", default=".", help="project path (default: current directory)")
    p = sub.add_parser("exclude", help="record that a requirement does not apply to this board, with the reason "
                                       "(written to verification/pcb/requirements.yaml, shown in every report)")
    p.add_argument("id", help="requirement, e.g. ISO-SEP-001")
    p.add_argument("--reason", required=True, help="why it does not apply, e.g. 'No hazardous voltage: 5 V USB only'")
    p.add_argument("--by", required=True, help="who decided it")
    p.add_argument("--path", default=".", help="project path (default: current directory)")
    p = sub.add_parser("accept", help="accept findings you reviewed, by the key printed next to each, with the "
                                      "reason (written to verification/pcb/waivers.yaml, shown in every report)")
    p.add_argument("keys", nargs="*", help="finding keys from ship or verify, e.g. 5a5454ee6a")
    p.add_argument("--check", action="append", default=[], metavar="ID",
                   help="every current finding and unchecked item of this requirement (repeatable)")
    p.add_argument("--warnings", action="store_true",
                   help="every warning that blocks the fab gate in the last run (never a FAIL)")
    p.add_argument("--reason", required=True, help="why it is fine, e.g. 'I2C pull-ups are on the mainboard'")
    p.add_argument("--by", required=True, help="who reviewed it")
    p.add_argument("--expires", help="date after which the acceptance lapses (YYYY-MM-DD)")
    p.add_argument("--path", default=".", help="project path (default: current directory)")
    p = sub.add_parser("check-attestation", help="re-check an attestation against the files on disk")
    p.add_argument("attestation", help="the .intoto.json file")
    p.add_argument("--path", default=".")
    p.add_argument("--allowed-signers", help="ssh allowed_signers file to verify the signature")
    p.add_argument("--identity", help="expected signer identity (default: looked up in allowed signers)")
    p = sub.add_parser("explain", help="the chain of proof behind one requirement's verdict")
    p.add_argument("id", help="requirement, e.g. CIR-POL-001")
    p.add_argument("--path", default=".")
    p = sub.add_parser("checks", help="list the verifiers with what they cover and do not cover")
    p.add_argument("--markdown", action="store_true", help="print the table as Markdown (docs/COVERAGE.md)")
    p = sub.add_parser("bench", help="run the labelled bench: boards with hand-verified verdicts, "
                                     "scored for recall and noise leakage")
    p.add_argument("manifest", help="bench manifest YAML")
    p.add_argument("--mode", choices=["fast", "full"], default="full",
                   help="verification mode per board (default full)")
    p.add_argument("--init", action="store_true", help="run init on boards that are not initialised yet")
    p.add_argument("--only", help="comma-separated board names to run (default: all)")
    p.add_argument("--fresh", action="store_true", help="re-run every board even when its findings are cached")
    p.add_argument("--out", default="bench-out",
                   help="directory for reports and the findings cache (default bench-out)")
    p.add_argument("--json", action="store_true", help="print the JSON summary")
    p.add_argument("--fetch", action="store_true",
                   help="first clone each board's source at its pinned commit under the manifest's root")
    p.add_argument("--results", metavar="FILE",
                   help="write the rates (Wilson 95%% intervals, per family) into FILE between its "
                        "<!-- bench:start --> and <!-- bench:end --> markers (docs/RESULTS.md)")
    p = sub.add_parser("profiles", help="list the built-in fab capability profiles, or make one from a fab's "
                                        "KiCad rules (--from)")
    p.add_argument("--from", dest="from_file", metavar="FILE",
                   help="a fab's published KiCad rules (.kicad_pro, KiCad 5 .kicad_pcb template or .kicad_dru): "
                        "print a profile for params.fab.profile in requirements.yaml")
    p.add_argument("--name", help="profile name (default: the file name)")
    p = sub.add_parser("pr-comment", help="post the findings of the PR's changed boards as a PR comment "
                                          "(GitHub Actions; `init --ci github-pr` wires it up)")
    p.add_argument("--gate", choices=requirements.GATES, default="dev",
                   help="gate the comment reports (default dev)")
    p.add_argument("--fail-on-blocked", action="store_true",
                   help="exit 1 when the gate does not pass (by default the bot only reports)")
    p.add_argument("--fast", action="store_true", help="skip ERC/DRC, Gerber re-plot and STEP export")
    sub.add_parser("mcp", help="serve verify, ship, explain and checks to an AI agent over MCP (stdio); "
                              "register with `claude mcp add kicad-verify -- kicadverify mcp`")
    sub.add_parser("setup", help="download the pinned kicad-happy engine")
    p = sub.add_parser("install-claude", help="install hooks and skills into ~/.claude")
    p.add_argument("--no-hooks", action="store_true", help="install the skills only")
    sub.add_parser("uninstall-claude", help="remove the hooks and skills added by install-claude")
    return ap


def main(argv=None):
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding="utf-8")
        except Exception:
            pass
    a = build_parser().parse_args(argv)

    if a.cmd == "mcp":
        from . import mcp_server
        return mcp_server.serve()
    if a.cmd == "setup":
        print("kicad-happy installed at", happy.install())
        return 0
    if a.cmd == "pr-comment":
        from . import prbot
        return prbot.run(gate=a.gate, fail_on_blocked=a.fail_on_blocked, fast=a.fast)
    if a.cmd == "diff":
        return _diff_cmd(a)
    if a.cmd in ("install-claude", "uninstall-claude"):
        from . import claude_setup
        return claude_setup.install(hooks=not a.no_hooks) if a.cmd == "install-claude" else claude_setup.uninstall()
    if a.cmd == "checks":
        print(checks_markdown() if a.markdown else "\n".join(
            f"{cid:<16} {c.get('layer', ''):<9} {'/'.join(c.get('modes', [])):<10} {c['title']}"
            for cid, c in requirements.registry().items()))
        return 0
    if a.cmd == "profiles" and a.from_file:
        from . import fabimport
        f = Path(a.from_file)
        if f.suffix.lower() not in (".kicad_pro", ".kicad_pcb", ".kicad_dru") or not f.is_file():
            print(f"{f}: expected an existing .kicad_pro, .kicad_pcb or .kicad_dru", file=sys.stderr)
            return EXIT_CONFIG
        try:
            prof, notes = fabimport.profile_from(f, a.name)
        except ValueError as e:
            print(e, file=sys.stderr)
            return EXIT_CONFIG
        limits = [k for k in prof if k not in ("name", "source")]
        missing = [k for k in dfm.MEASURED if k not in limits]
        print("# paste under params.fab in verification/pcb/requirements.yaml; check the values against the fab\n"
              "# and set confirmed: true once they are its current ones")
        print(yaml.safe_dump({"profile": prof}, sort_keys=False, allow_unicode=True).rstrip())
        for k in limits:
            print(f"#   {k}: {notes.get(k, '')}")
        if missing:
            print(f"# not in the file, reported as unchecked by FAB-DFM-001 until added: {', '.join(missing)}")
        return 0
    if a.cmd == "profiles":
        for name, pr in dfm.builtin_profiles().items():
            src = pr.get("source") or {}
            print(f"{name}: {pr.get('title')}\n  source: {src.get('ref')} {src.get('url', '')}"
                  f"{'  (UNCONFIRMED: ' + src.get('note', '').strip() + ')' if src.get('confirmed') is False else ''}")
            print("  " + ", ".join(f"{k}={v}" for k, v in pr.items() if k not in ("title", "source")))
        return 0

    if a.cmd == "check-attestation":
        return _check_attestation(a)

    if a.cmd == "tokens":
        from . import usage
        troot, _ = config.find_root(Path(a.path))
        if troot is None:
            print("No KiCad project (.kicad_pro) found from", a.path, file=sys.stderr)
            return EXIT_NO_PROJECT
        print(usage.summary(troot))
        return 0

    if a.cmd == "bench":
        from . import bench
        try:
            if a.fetch:
                _got, skipped = bench.fetch(a.manifest, only=set(a.only.split(",")) if a.only else None)
                if skipped:
                    print(f"not fetched (no source or commit pinned): {', '.join(skipped)}", file=sys.stderr)
            s = bench.run(a.manifest, mode=a.mode, init_missing=a.init,
                          only=set(a.only.split(",")) if a.only else None,
                          cache_dir=Path(a.out) / "findings", fresh=a.fresh)
        except bench.BoardError as e:
            print(str(e), file=sys.stderr)
            return EXIT_CONFIG
        md = bench.write_report(a.out, s)
        if a.results:
            import datetime
            import subprocess
            head = subprocess.run(["git", "-C", str(Path(__file__).resolve().parent), "rev-parse", "--short",
                                   "HEAD"], capture_output=True, text=True).stdout.strip() or None
            kv = provenance._kicad_cli_version(config.KICAD_CLI) if a.mode == "full" else None
            bench.write_results(a.results, bench.results_markdown(
                s, a.mode, commit=head, date=datetime.date.today().isoformat(), kicad_version=kv))
            print(f"rates written to {a.results}")
        if a.json:
            print(json.dumps({"recall": s["recall"], "leak": s["leak"], "extras": s["extras"],
                              "failed": s["failed"]}, ensure_ascii=False))
        else:
            print(f"recall {s['recall'][0]}/{s['recall'][1]}, noise leaking {s['leak'][0]}/{s['leak'][1]}, "
                  f"unlabelled {s['extras']}, failed boards: {', '.join(s['failed']) or 'none'}")
        print(f"reports: {md}")
        return 0 if not s["failed"] else 1

    chosen = None
    start = Path(a.path)
    if str(a.path).lower().endswith(".kicad_pro"):  # `verify path/to/board.kicad_pro` names the board
        chosen, start = start.resolve(), start.parent
    root, initialised = config.find_root(start)
    if root is None:
        print("No KiCad project (.kicad_pro) found from", a.path, file=sys.stderr)
        for p in sorted(q for q in start.glob("*.pro") if q.is_file() and not q.name.startswith("_autosave")):
            print(f"  {p.name} is a KiCad 5 project: open it once in KiCad 6 or newer "
                  "(File > Import > KiCad 5 Project) and save, then run kicad-verify again", file=sys.stderr)
        return EXIT_NO_PROJECT
    if getattr(a, "board", None):  # as typed, or relative to the project root (as the hint lists them)
        given = Path(a.board)
        chosen = next((c.resolve() for c in (given, root / given) if c.is_file()), None)
        if chosen is None or chosen.suffix.lower() != ".kicad_pro":
            print(f"--board {a.board}: no such .kicad_pro (from {Path.cwd()} or {root})", file=sys.stderr)
            return EXIT_CONFIG
    if chosen is None and initialised and start.resolve() != root.resolve():
        # run from inside another board's folder: say so instead of verifying the recorded board
        here = sorted(start.resolve().glob("*.kicad_pro"))
        current = [k["pro"].resolve() for k in config.discover(root)]
        if here and not set(here) & set(current):
            print(f"{start} holds {here[0].name}, but the verification in {root} is about "
                  f"{', '.join(c.name for c in current) or 'another board'}. Verify that board on its own: "
                  f"kicadverify init {start}", file=sys.stderr)
            return EXIT_CONFIG
    if a.cmd == "init" or not initialised:
        if not chosen and len(config.discover(root)) > 1 and not (root / config.DIRNAME / "project.yaml").exists():
            print(_ambiguous(root), file=sys.stderr)
            return EXIT_CONFIG
        existed = (root / config.DIRNAME / "project.yaml").exists()
        created = config.init_project(root, ci=getattr(a, "ci", None), board=chosen)
        if a.cmd == "init":
            if existed and chosen:
                config.set_board(root, chosen)
                print(f"Board: {os.path.relpath(chosen, root)} (verification/pcb/project.yaml)")
            print("\n".join(["Created:"] + [f"  {c}" for c in created]) if created else "Already initialised.")
            return 0
    elif chosen:
        current = [k["pro"].resolve() for k in config.discover(root)]
        if current != [chosen]:
            print(f"The verification in {root} is about {', '.join(c.name for c in current) or 'no board'}, not "
                  f"{chosen.name}: `kicadverify init {root} --board {os.path.relpath(chosen, root)}` changes it",
                  file=sys.stderr)
            return EXIT_CONFIG
    proj = config.load_project(root)
    if a.cmd in ("verify", "attest", "review", "release", "interface", "datasheets") and not config.kicad_cli_found():
        print(f"kicad-cli not found ({config.KICAD_CLI}): ERC, DRC, the netlist and the Gerber re-plot cannot run, "
              "so the requirements that need them stay NOT_VERIFIABLE. Install KiCad 10 or point KICAD_CLI at it.",
              file=sys.stderr)

    if a.cmd == "requirements":
        items = _lint(proj)
        if a.lint:
            for x in items:
                print(f"{x['level']:<8} {x['id']:<16} {x['text']}")
            print(f"{sum(x['level'] == 'error' for x in items)} errors, "
                  f"{sum(x['level'] == 'warning' for x in items)} warnings")
            return EXIT_CONFIG if any(x["level"] == "error" for x in items) else 0
        dfm.apply_profile_source(proj["requirements"], proj["params"])
        print(requirements_table(proj, a.markdown))
        return 0
    if a.cmd == "status":
        st = {"root": str(root), **proj["project"], "design_hash": config.design_hash(root),
              "human_pending": signoff.pending(root, proj["requirements"])}
        last = proj["dir"] / "reports" / "verify_report.json"
        if last.exists():
            rep = json.loads(last.read_text(encoding="utf-8"))
            if rep.get("verification"):
                st["last_verification"] = {"time": rep["time"], "mode": rep["mode"],
                                           "current": rep.get("design_hash") == st["design_hash"],
                                           "summary": rep["verification"]["summary"]["by_status"],
                                           "gates": {k: v["pass"] for k, v in rep["verification"]["gates"].items()}}
        print(json.dumps(st, indent=2, default=str))
        return 0
    if a.cmd == "exclude":
        return _exclude(proj, a)
    if a.cmd == "accept":
        return _accept(proj, a)
    if a.cmd == "signoff":
        ids = {r["id"] for r in proj["requirements"] if r.get("method") == "human"}
        if a.id not in ids:
            print(f"{a.id} is not a human requirement ({', '.join(sorted(ids))})", file=sys.stderr)
            return EXIT_CONFIG
        signoff.add(root, a.id, a.by, a.note, "fail" if a.fail else "pass", provenance.policy(proj))
        print(f"Signed {a.id} ({'FAIL' if a.fail else 'pass'}) for design {config.design_hash(root)[:12]} "
              f"under policy {provenance.policy(proj)['digest'][7:19]}")
        return 0
    if a.cmd == "agent-review":
        return _agent_review(root, a)
    if a.cmd == "vision-review":
        return _vision_review(root, a)

    if a.cmd in ("datasheets", "interface") and len(config.discover(root)) > 1:
        print(_ambiguous(root), file=sys.stderr)
        return EXIT_CONFIG
    if a.cmd == "datasheets":
        from . import datasheets
        for k in config.discover(root):
            nl = netlist.load(k["sch"], proj["dir"] / "reports")
            done, skipped, failed = datasheets.fetch(nl, root / "datasheets")
            print(f"{k['label']}: {len(done)} downloaded, {len(skipped)} already present, {len(failed)} failed")
            for f in failed:
                print("  -", f)
        print("Datasheets without a URL must be added by hand to datasheets/ (any file name).")
        return 0
    if a.cmd == "interface":
        for k in config.discover(root):
            print(interface.export(k, proj["params"], proj["dir"] / "interface", force=True))
        return 0
    if a.cmd == "audit":
        diffs, man = manifest.audit(root, proj, a.manifest)
        if diffs is None:
            print(man, file=sys.stderr)
            return EXIT_BLOCKED
        if not diffs:
            print(f"Audit OK: files match the release manifest of {man['time']} (design {man['design_hash'][:12]})")
            return 0
        print(f"Audit FAILED: {len(diffs)} differences with the release manifest of {man['time']}:")
        for g, p_, d in diffs:
            print(f"  {g:<12} {p_}: {d}")
        return EXIT_BLOCKED
    if a.cmd == "explain":
        return _explain(root, a.id)
    if a.cmd == "ship":
        return _ship(root, proj, a)
    if a.cmd in ("verify", "attest"):
        fast = getattr(a, "fast", False)
        gate = getattr(a, "gate", "fab")
        rep, _ = analyse(root, "fast" if fast else "full")
        _emit(rep, a, gate)
        print(json.dumps(rep, indent=2, ensure_ascii=False) if getattr(a, "json", False) else
              report.text(rep, not getattr(a, "all", False), gate=gate))
        if a.attest and not _attest(root, proj, rep, a.sign_key):
            return EXIT_CONFIG
        return _exit(rep, gate)
    if a.cmd in ("review", "release"):
        rep, ctx = analyse(root, "full")
        if a.cmd == "release" and not rep["verification"]["gates"]["fab"]["pass"]:
            print(report.text(rep, gate="fab"))
            print("Release blocked: the fab gate does not pass.", file=sys.stderr)
            _emit(rep, a, "fab")
            return EXIT_BLOCKED
        rr = None
        if a.cmd == "review" or a.rerun_review or not ctx["review_current"]:
            results, rr, rep = do_review(root, a.model, rep=rep, ctx=ctx)
            print(_print_review(results, rr))
        else:
            print("Reusing the independent review on record for this design and requirement set.")
        gate = "release" if a.cmd == "release" else "dev"
        _emit(rep, a, gate)
        print(json.dumps(rep, indent=2, ensure_ascii=False) if a.json else report.text(rep, gate=gate))
        code = _exit(rep, gate)
        if a.cmd == "review" or code != EXIT_OK:
            if a.cmd == "release" and code != EXIT_OK:
                print("Release blocked: see the blockers above.", file=sys.stderr)
            if a.attest and a.cmd == "review":
                _attest(root, proj, rep, a.sign_key)
            return code
        _set_release(root, proj)
        review_path = proj["dir"] / "reports" / "review_report.json"
        att = _attest(root, proj, rep, a.sign_key) if a.attest else None
        man = manifest.build(root, proj, rep, review_path, att)
        path = manifest.write(root, proj, man)
        print(f"Released: design {config.design_hash(root)[:12]} (status: release). Manifest: {path}\n"
              "Run `kicadverify audit` before uploading the files to the fab.")
        return 0
    return 0


def _ship(root, proj, a):
    from . import ship
    kicads = config.discover(root)
    if len(kicads) != 1:
        print(_ambiguous(root) if kicads else "No KiCad board found", file=sys.stderr)
        return EXIT_CONFIG
    k, assembly = kicads[0], not a.no_assembly
    if not config.kicad_cli_found():
        print(f"NOT READY: kicad-cli not found ({config.KICAD_CLI}); it builds the package and runs ERC, DRC and "
              "the re-plot. Install KiCad 10 or set KICAD_CLI.", file=sys.stderr)
        return EXIT_BLOCKED
    if not k["pcb"].exists():
        print(f"NOT READY: {k['pro'].name} has no board file ({k['pcb'].name}); open the board in KiCad and save it "
              "next to the project, or point init --board at the project that has one", file=sys.stderr)
        return EXIT_CONFIG
    b = board_mod.load(k["pcb"])
    prof = ship.resolve(proj["params"], a.fab, b)
    out = Path(a.out).resolve() if a.out else proj["dir"] / "ship" / a.fab
    fields = {}
    if k["sch"].exists():
        try:
            fields = {ref: c.get("fields") or {} for ref, c in
                      (netlist.load(k["sch"], proj["dir"] / "reports") or {}).get("components", {}).items()}
        except Exception:
            fields = {}
    found = fab.find_outputs(root, proj["params"])
    boms = [f for f in found[2] if out not in f.parents]
    bom_pns, bom_src = ship.designer_part_numbers(b, boms) if assembly else ({}, None)
    rots, rot_src = ship.designer_rotations([f for f in found[3] if out not in f.parents]) if assembly else ({}, None)
    try:
        pkg = ship.build(root, k, a.fab, out, assembly, fields, bom_pns, bom_src, rots, rot_src)
    except RuntimeError as e:
        print(f"NOT READY: the package could not be built: {e}", file=sys.stderr)
        return EXIT_BLOCKED
    run = copy.deepcopy(proj)
    run["shipping"] = True  # the package is plotted after KiCad's refill: saved-unfilled zones are filled in it
    fabp = {**(run["params"].get("fab") or {}), "dir": str(out), "assembly": assembly}
    if prof:
        fabp["profile"] = proj["params"].get("fab", {}).get("profile") or prof["name"]
    if assembly:
        fabp.update(bom=str(pkg["bom"]), cpl=str(pkg["cpl"]))
    run["params"] = {**run["params"], "fab": fabp}
    run["requirements"] = [r for r in run["requirements"] if r["id"] != ship.PKG_CHECK] + [
        requirements.normalize(ship.PKG_REQUIREMENT, "ship")]
    rep, _ = analyse(root, "full", proj=run, extra=[ship.check_package(pkg, a.fab, assembly)])
    report.write(out / "verify_report.json", rep)
    (out / "verification_report.md").write_text(outputs.markdown(rep, "fab"), encoding="utf-8")
    ready, reasons = ship.verdict(rep, prof, "full")
    man = ship.manifest(pkg, rep, a.fab, prof, ready, reasons, "full")
    path = ship.write_manifest(out, man)
    print(json.dumps(man, indent=2, ensure_ascii=False) if a.json else ship.text(man) + f"\nManifest: {path}")
    return EXIT_OK if ready else EXIT_BLOCKED


def _vision_review(root, a):
    """The vision pass: renders the board layers, runs the reviewer or prepares the
    manual workspace, and records the findings PCB-VIS-001 verifies."""
    import shutil
    from .checks import vision as vmod
    root = Path(root)
    proj = config.load_project(root)
    kicads = config.discover(root)
    if len(kicads) != 1:
        print(_ambiguous(root), file=sys.stderr)
        return EXIT_CONFIG
    k = kicads[0]
    bdir = vmod.build_bundle(root, k)
    raw_path = bdir / "vision_raw.json"
    model = a.model or proj["project"].get("reviewer_model") or \
        (proj["params"].get("review") or {}).get("model", "opus")
    if raw_path.exists():
        raw = json.loads(raw_path.read_text(encoding="utf-8"))
        meta = {"model": model or "manual", "duration_s": None, "runner": "manual"}
    elif a.runner == "manual" or (a.runner is None and not shutil.which("claude")):
        print(f"vision workspace ready: {bdir}")
        print(f"prompt written: {bdir / 'prompt.md'}")
        print("run your reviewer on that prompt (it may only read the workspace), have it write "
              "vision_raw.json beside it (schema: kicadverify/checks/vision.py SCHEMA), then rerun "
              "this command to validate and record the findings")
        return EXIT_CONFIG
    else:
        raw, meta = vmod.run_vision(root, bdir, model, runner=a.runner)
    findings, notes = vmod.validate(raw)
    (bdir / "findings.json").write_text(json.dumps(findings, indent=1, ensure_ascii=False), encoding="utf-8")
    (bdir / "vision_raw.json").write_text(json.dumps(raw, indent=1, ensure_ascii=False), encoding="utf-8")
    (bdir / "review_meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    sev = {}
    for f in findings:
        sev[f["severity"]] = sev.get(f["severity"], 0) + 1
    parts = [f"{s2} {sev[s2]}" for s2 in ("critical", "functional", "quality", "advisory") if sev.get(s2)]
    summary = ", ".join(parts) if parts else "clean"
    print("vision review ({}): {}; findings.json written, PCB-VIS-001 verifies it".format(
          meta.get("model"), summary))
    return EXIT_OK


def _agent_review(root, a):
    """Deterministic verify, then the agent pass over its findings, with validated citations."""
    from . import agent
    root = Path(root)
    proj = config.load_project(root)
    model = a.model or proj["project"].get("reviewer_model") or \
        (proj["params"].get("review") or {}).get("model", "opus")
    timeout = int((proj["params"].get("review") or {}).get("timeout_s", 1800))
    runner = getattr(a, "runner", None) or (proj["params"].get("review") or {}).get("runner")
    det, designs, kh = checks(root, proj, "full")
    fnd = agent.findings(det)
    if not fnd:
        print("No findings to review: the deterministic pass came back clean.")
        return EXIT_OK
    bdir, fnd = agent.build_workspace(root, proj, designs, kh, det)
    if runner == "manual":
        # two-phase: prepare the review workspace and the exact prompt, let any agent do the
        # pass, then this same command validates the verdicts and writes the report
        raw_path = bdir / "agent_raw.json"
        if not raw_path.exists():
            prompt = (agent.DATA / "agent_prompt.md").read_text(encoding="utf-8").format(
                root=str(root), bundle=str(bdir.relative_to(Path(root)).as_posix()))
            (bdir / "agent_prompt.md").write_text(prompt, encoding="utf-8")
            print(f"review workspace ready: {bdir}")
            print(f"agent prompt written: {bdir / 'agent_prompt.md'}")
            print("run your agent on that prompt (it may only read the workspace), then have it "
                  "write agent_raw.json beside it (schema: kicadverify/agent.py SCHEMA) and rerun "
                  "the same command to validate the verdicts and write the report")
            return EXIT_CONFIG
        raw = json.loads(raw_path.read_text(encoding="utf-8"))
        meta = {"model": model or "manual", "duration_s": None, "runner": "manual"}
    else:
        try:
            raw, meta = agent.run_agent(root, bdir, model, timeout, runner=runner)
        except Exception as e:
            print(f"agent review failed: {e}", file=sys.stderr)
            return EXIT_CONFIG
    (bdir / "agent_raw.json").write_text(json.dumps(raw, indent=1, ensure_ascii=False), encoding="utf-8")
    verdicts, notes = agent.validate(raw, fnd, root, bdir)
    gate, fix_copy = None, None
    if a.fix:
        fix_copy, _applied, gate = agent.apply_fixes(root, fnd, verdicts)
    path = agent.write_report(proj, meta, fnd, verdicts, notes, gate, fix_copy)
    sev = {}
    for v in verdicts:
        k = v.get("severity") or "advisory"
        sev[k] = sev.get(k, 0) + 1
    print(f"agent review ({meta.get('model')}, {meta.get('duration_s')} s, ${meta.get('cost_usd')}, "
          f"{meta.get('num_turns')} turns): " + ", ".join(f"{k} {sev.get(k, 0)}" for k in agent.SEVERITY))
    if gate:
        print(f"fix gate: {gate['gate']} ({len(gate['applied'])} applied)"
              + ("" if gate["gate"] == "pass" else f"; new: {gate['new_findings'][:2]}"))
    print(f"Report: {path}")
    return EXIT_OK


def _attest(root, proj, rep, key=None):
    """Writes (and signs, with a key) the attestation of `rep`. Returns its path, or None on error."""
    try:
        stmt = attest.statement(rep)
        f = attest.write(stmt, proj["dir"] / "attestations")
        sig = attest.sign(f, key) if key else None
    except Exception as e:
        print(f"Attestation failed: {e}", file=sys.stderr)
        return None
    print(f"Attestation: {f}" + (f" (signed: {sig.name})" if sig else " (unsigned: pass --sign-key to sign it)"))
    return f


def _check_attestation(a):
    f = Path(a.attestation)
    root, _ = config.find_root(a.path)
    if root is None:
        print("No KiCad project found from", a.path, file=sys.stderr)
        return EXIT_NO_PROJECT
    try:
        res = attest.check(f, root, a.allowed_signers, a.identity)
    except (ValueError, json.JSONDecodeError) as e:
        print(f"{f}: {e}", file=sys.stderr)
        return EXIT_CONFIG
    p = res["predicate"]
    print(f"Attestation {f.name}: {p['project']}, design {p['design_hash'][:12]}, verified {p['verified_at']}")
    sig = res["signature"]
    print("  signature:  " + ("not signed" if sig is None and not Path(str(f) + '.sig').exists() else
                              f"VALID ({sig['signer']})" if sig and sig["valid"] else
                              f"NOT VERIFIED ({(sig or {}).get('error')})"))
    sub = res["subject"]
    print(f"  artifacts:  {len(sub['unchanged'])} unchanged, {len(sub['changed'])} changed, "
          f"{len(sub['missing'])} missing, {len(res['new'])} new design/fabrication files")
    for k in ("changed", "missing"):
        for x in sub[k]:
            print(f"    {k}: {x}")
    for x in res["new"]:
        print(f"    new: {x}")
    for k, same in res["same"].items():
        was, now = res["values"][k]
        line = f"  {k:<18}{'same' if same else 'DIFFERENT'}"
        if not same:
            line += f": attested {was}, now {now}"
            if k == "policy":
                line += f" (changed: {', '.join(res.get('policy_components_changed', []))})"
        print(line)
    s = p["summary"]["by_status"]
    print(f"  claimed:    {', '.join(f'{k} {v}' for k, v in s.items())}; gates "
          + ", ".join(f"{k} {'PASS' if g['pass'] else 'BLOCKED'}" for k, g in p["gates"].items()))
    print("The attestation " + ("HOLDS for the files on disk." if res["holds"] else
                                "does NOT hold for the files on disk (see above)."))
    return 0 if res["holds"] else EXIT_BLOCKED


def _last_report(proj):
    """The newest verify report of the project: `verify`'s or one of `ship`'s."""
    cands = [proj["dir"] / "reports" / "verify_report.json"]
    cands += sorted((proj["dir"] / "ship").glob("*/verify_report.json"))
    cands = [c for c in cands if c.exists()]
    if not cands:
        return None, None
    path = max(cands, key=lambda c: c.stat().st_mtime)
    return path, json.loads(path.read_text(encoding="utf-8"))


def acceptable(rep):
    """Every finding and unchecked item of the report as {check, key, text, status, req, warning}:
    `warning` marks a finding below FAIL in a requirement that blocks the fab gate through it."""
    cov_check = {}
    for r in rep.get("results") or []:
        for u in ((r.get("coverage") or {}).get("unchecked") or []):
            cov_check.setdefault(u.get("key"), r["check"])
    blocking = {b["id"] for b in rep["verification"]["gates"]["fab"]["blockers"]}
    out = []
    for v in rep["verification"]["requirements"]:
        soft = v["id"] in blocking and v["status"] == "FAILED" and v.get("severity") == "warning"
        seen = set()
        for f in v.get("findings") or []:
            if not f.get("key"):
                continue
            seen.add(f["key"])
            st = f.get("status") or "FAIL"
            out.append({"check": f.get("check") or v["id"], "key": f["key"], "text": f.get("text", ""),
                        "status": st, "req": v["id"], "warning": soft and st == "WARN"})
        for u in ((v.get("coverage") or {}).get("unchecked") or []):
            if u.get("key") and u["key"] not in seen:
                out.append({"check": cov_check.get(u["key"], v["id"]), "key": u["key"], "text": u.get("text", ""),
                            "status": "UNCHECKED", "req": v["id"], "warning": False})
    return out


def _accept(proj, a):
    """Append one waiver per accepted finding to waivers.yaml, keeping the file's comments."""
    import datetime
    if not a.reason.strip() or not a.by.strip():
        print("--reason and --by must say something", file=sys.stderr)
        return EXIT_CONFIG
    if not (a.keys or a.check or a.warnings):
        print("name the findings: their keys, --check ID, or --warnings", file=sys.stderr)
        return EXIT_CONFIG
    path, rep = _last_report(proj)
    if not rep or not rep.get("verification"):
        print("no verification report yet: run `kicadverify ship` or `kicadverify verify` first", file=sys.stderr)
        return EXIT_CONFIG
    if rep.get("design_hash") != config.design_hash(proj["root"]):
        print(f"the last report ({path}) is for an earlier version of the design: run ship or verify again, "
              "so the keys you accept are the board's current findings", file=sys.stderr)
        return EXIT_CONFIG
    items = acceptable(rep)
    by_key = {}
    for it in items:
        by_key.setdefault(it["key"], it)
    chosen, missing = [], []
    for k in a.keys:
        (chosen.append(by_key[k]) if k in by_key else missing.append(k))
    for rid in a.check:
        sel = [it for it in items if it["req"] == rid or it["check"] == rid]
        if not sel:
            missing.append(rid)
        chosen += sel
    if a.warnings:
        chosen += [it for it in items if it["warning"]]
    if missing:
        print(f"not in the last report ({path.name}): {', '.join(missing)}", file=sys.stderr)
        return EXIT_CONFIG
    have = {(w.get("check"), w.get("key")) for w in proj["waivers"]}
    uniq, seen = [], set()
    for it in chosen:
        if (it["check"], it["key"]) in have or (it["check"], it["key"]) in seen:
            continue
        seen.add((it["check"], it["key"]))
        uniq.append(it)
    if not uniq:
        print("nothing new to accept: every finding named is already in waivers.yaml")
        return 0
    f = Path(proj["dir"]) / "waivers.yaml"
    text = f.read_text(encoding="utf-8") if f.exists() else "waivers: []\n"
    today = datetime.date.today().isoformat()
    entries = []
    for it in uniq:
        w = {"check": it["check"], "key": it["key"], "reason": a.reason.strip(), "date": today, "by": a.by.strip()}
        if a.expires:
            w["expires"] = a.expires
        w["finding"] = it["text"][:200]
        entries.append("  - " + json.dumps(w, ensure_ascii=False))
    lines = text.splitlines()
    i = next((k for k, ln in enumerate(lines) if re.match(r"^waivers:", ln)), None)
    if i is None:
        lines += ["waivers:"] + entries
    elif lines[i].strip() == "waivers: []":
        lines[i:i + 1] = ["waivers:"] + entries
    else:
        j, last = i + 1, i
        while j < len(lines) and (lines[j].startswith(" ") or not lines[j].strip()):
            if lines[j].lstrip().startswith("- "):
                last = j
            j += 1
        lines[last + 1:last + 1] = entries
    new = "\n".join(lines) + "\n"
    got = (yaml.safe_load(new) or {}).get("waivers") or []
    if len(got) < len(proj["waivers"]) + len(uniq):
        print(f"could not add the waivers to {f}: edit its waivers: list by hand", file=sys.stderr)
        return EXIT_CONFIG
    f.write_text(new, encoding="utf-8")
    fails = [it for it in uniq if it["status"] == "FAIL"]
    print(f"Accepted {count(len(uniq), 'finding')} ({a.reason.strip()}, {a.by.strip()}) in {f}"
          + ("; 1 of them is a FAIL" if len(fails) == 1 else f"; {len(fails)} of them are FAILs" if fails else "")
          + ". Run ship or verify again to see the verdict.")
    return 0


def _exclude(proj, a):
    """Append {id, reason, by, date} to the project's `disable:` list, keeping the file's comments."""
    import datetime
    known = {r["id"] for r in proj["requirements"]}
    if a.id not in known:
        why = " (already excluded)" if a.id in proj["disabled"] else ""
        print(f"{a.id}: not a requirement of this project{why}", file=sys.stderr)
        return EXIT_CONFIG
    if not a.reason.strip() or not a.by.strip():
        print("--reason and --by must say something", file=sys.stderr)
        return EXIT_CONFIG
    f = Path(proj["dir"]) / "requirements.yaml"
    text = f.read_text(encoding="utf-8") if f.exists() else "requirements: []\ndisable: []\n"
    entry = "  - " + json.dumps({"id": a.id, "reason": a.reason.strip(), "by": a.by.strip(),
                                 "date": datetime.date.today().isoformat()}, ensure_ascii=False)
    lines = text.splitlines()
    i = next((k for k, ln in enumerate(lines) if re.match(r"^disable:", ln)), None)
    if i is None:
        lines += ["disable:", entry]
    elif lines[i].strip() == "disable: []":
        lines[i:i + 1] = ["disable:", entry]
    else:  # after the block's last list item (its commented examples stay where they are)
        j = i + 1
        last = i
        while j < len(lines) and (lines[j].startswith(" ") or not lines[j].strip()):
            if lines[j].lstrip().startswith("- "):
                last = j
            j += 1
        lines.insert(last + 1, entry)
    new = "\n".join(lines) + "\n"
    got = (yaml.safe_load(new) or {}).get("disable") or []
    if not any((d.get("id") if isinstance(d, dict) else d) == a.id for d in got):
        print(f"could not add {a.id} to {f}: edit its disable: list by hand", file=sys.stderr)
        return EXIT_CONFIG
    f.write_text(new, encoding="utf-8")
    print(f"{a.id} excluded: {a.reason.strip()} ({a.by.strip()}). Recorded in {f}; every report lists it.")
    return 0


def _explain(root, rid):
    f = Path(root) / config.DIRNAME / "reports" / "verify_report.json"
    if not f.exists():
        print("No verification report yet: run `kicadverify verify` first.", file=sys.stderr)
        return EXIT_BLOCKED
    rep = json.loads(f.read_text(encoding="utf-8"))
    v = next((x for x in rep["verification"]["requirements"] if x["id"] == rid), None)
    if v is None:
        ex = next((e for e in rep["verification"].get("excluded", []) if e["id"] == rid), None)
        print(f"{rid}: excluded ({ex.get('reason') or 'no reason given'})" if ex else f"{rid}: not in the report",
              file=sys.stderr)
        return EXIT_CONFIG
    prov = rep.get("provenance") or {}
    cur = config.design_hash(root) == rep["design_hash"]
    L = [f"{v['id']}: {v['status']}" + (f" ({v['severity']})" if v.get("severity") else ""),
         f"  requirement  {v['text']}",
         f"  source       {(v.get('source') or {}).get('kind')}: {(v.get('source') or {}).get('ref')}"
         + (" (UNCONFIRMED)" if (v.get("source") or {}).get("confirmed") is False else ""),
         f"  method       {v['method']} via {', '.join(v['verified_by'])}; "
         f"acceptance {v['acceptance']}; gate {v['gate']}",
         f"  reason       {v['reason']}"]
    c = v.get("coverage")
    if c:
        L.append(f"  coverage     {c['checked']}/{c['total']} {c['scope']}")
        L += [f"    not checked [{u['key']}] {u['text']}" for u in c.get("unchecked", [])]
    L += [f"  finding      [{x['key']}] {x['text']}" for x in v.get("findings", [])]
    L += [f"  deviation    [{d['key']}] {d['text']} - waived: {d['reason']} ({d.get('by') or 'unnamed'}, {d['date']})"
          for d in v.get("deviations", [])]
    for e in v.get("evidence", []):
        L.append(f"  evidence     {e['check']}: {e['status']} -> {e.get('outcome') or '-'}: {e['detail'][:120]}")
        for art in e["artifacts"]:
            if art.get("sha256"):
                q = f" \"{art['quote'][:80]}\"" if art.get("quote") else ""
                L.append(f"               {art['path']} sha256:{art['sha256'][:16]}{q}")
    if v.get("limits"):
        L.append(f"  not covered  {v['limits']}")
    if prov:
        t = prov["tools"]
        L += [f"  verified at  {rep['time']} ({rep['mode']} mode) on design {rep['design_hash'][:12]}"
              + ("" if cur else " - the design has CHANGED since"),
              f"  policy       {prov['policy']['digest'][:23]} ({prov['policy']['requirements']} requirements, "
              f"{prov['policy']['waivers']} waivers, fab profile {prov['policy']['fab_profile']})",
              f"  intent       {prov['intent']['digest'][:23]} ({len(prov['intent']['declared'])} fields declared, "
              f"{len(prov['intent']['missing'])} missing)",
              f"  tools        kicad-verify {t['kicad-verify']['version']} {t['kicad-verify']['code_digest'][:23]}, "
              f"{t['kicad-cli']['version']}, kicad-happy {t['kicad-happy']['pinned']}"]
        rp = rep.get("review_provenance")
        if v["method"] == "model" and rp:
            who = rp.get("reviewer") or {}
            L.append(f"  reviewer     {who.get('models') or who.get('model')}, "
                     f"bundle {rp.get('bundle_digest', '')[:23]}, claude {rp.get('claude_cli')}")
    print("\n".join(L))
    return 0


def requirements_table(proj, md=False):
    rows = []
    for r in sorted(proj["requirements"], key=lambda r: r["id"]):
        src = r.get("source") or {}
        cite = f"{src.get('kind', '-')}: {src.get('ref', '-')}"
        if src.get("confirmed") is False:
            cite += " (unconfirmed)"
        rows.append((r["id"], r["method"], r["gate"], ", ".join(r["verified_by"]), r["acceptance"], cite,
                     r.get("text", "")))
    if md:
        out = ["| Requirement | Method | Gate | Verified by | Acceptance | Source | Text |",
               "|---|---|---|---|---|---|---|"]
        out += ["| " + " | ".join(str(c).replace("|", "\\|") for c in row) + " |" for row in rows]
        out += [f"| ~~{e['id']}~~ | excluded | | | | | {e.get('reason') or 'no reason'} |" for e in proj["excluded"]]
        return "\n".join(out)
    out = [f"{r[0]:<16} {r[1]:<6} {r[2]:<8} {r[3]:<18} {r[6]}\n{'':<16} source: {r[5]}" for r in rows]
    out += [f"{e['id']:<16} EXCLUDED: {e.get('reason') or 'no reason given'}" for e in proj["excluded"]]
    return "\n".join(out)


def checks_markdown():
    """docs/COVERAGE.md, generated from data/checks.yaml."""
    reg = requirements.registry()
    layers = {"kicad": "KiCad checks", "board": "Board checks (direct `.kicad_pcb` parse)",
              "circuit": "Circuit checks (schematic netlist)", "fab": "Fabrication and manufacturability",
              "project": "Project assertions", "review": "Independent reviewer", "human": "Human sign-off",
              "interface": "Outputs"}
    L = ["# Coverage: what each verifier catches and what it does not", "",
         "Generated by `kicadverify checks --markdown` from `kicadverify/data/checks.yaml`; do not edit by hand.", "",
         "A requirement is VERIFIED only when every verifier behind it ran, found nothing outside its acceptance "
         "criterion and covered its whole scope. Even then it means \"this kind of defect was not detected within "
         "this coverage\", never \"the board is correct\". The limits below are printed next to each requirement "
         "in every report. Measured detection rates: [RESULTS.md](RESULTS.md).", ""]
    for layer, title in layers.items():
        items = [(cid, c) for cid, c in reg.items() if c.get("layer") == layer]
        if not items:
            continue
        L += [f"## {title}", "", "| Verifier | Modes | Inputs | Covers | Does not cover |", "|---|---|---|---|---|"]
        for cid, c in items:
            L.append(f"| {cid} | {', '.join(c.get('modes', []))} | {', '.join(c.get('inputs', []))} | "
                     f"{c['covers']} | {c['limits']} |")
        L.append("")
    L += ["## Statuses", "",
          "| Status | Meaning |", "|---|---|",
          "| VERIFIED | Every verifier ran, found no defect beyond the acceptance criterion and checked its whole "
          "scope (unchecked items waived one by one by a person) |",
          "| FAILED | A verifier found a defect that is not waived |",
          "| NOT_VERIFIABLE | A verifier ran but could not decide: missing input, partial coverage, unconfirmed "
          "reviewer claim |",
          "| NOT_RUN | No verifier produced a result for the current design (fast mode, review not run, no valid "
          "sign-off) |", "",
          "## General limits", "",
          "- kicad-cli reads the saved file, not what is on screen in KiCad.",
          "- `kicad-cli pcb drc --schematic-parity` hangs on KiCad 10.0.5 with at least one real project; parity "
          "is computed by kicad-verify instead.",
          "- The checks and the reviewer can share blind spots with the tools that generated the design; the human "
          "sign-offs exist for that reason.", ""]
    return "\n".join(L)


def _set_release(root, proj):
    import yaml
    f = proj["dir"] / "project.yaml"
    data = config.load_yaml(f, {}) or {}
    data["status"] = "release"
    data["release_design_hash"] = config.design_hash(root)
    f.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
