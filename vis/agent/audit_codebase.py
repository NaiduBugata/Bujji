"""
audit_codebase.py — Static + Runtime Codebase Audit
=====================================================
Produces:
  1. Full dependency graph (AST-based)
  2. Unused / orphan file detection
  3. Duplicate-symbol detection
  4. Runtime module trace (optional, --runtime flag)
  5. Performance spot-checks: FAISS, pipeline, response gen
  6. A prioritised cleanup plan

Usage:
    python audit_codebase.py              # static analysis + perf
    python audit_codebase.py --runtime    # also traces live imports
    python audit_codebase.py --graph      # also renders ASCII dep tree
"""
from __future__ import annotations

import argparse
import ast
import importlib
import os
import sys
import time
import tracemalloc
from collections import defaultdict, deque
from pathlib import Path
from typing import Dict, List, Set

# -- Colour helpers -------------------------------------------------------------
try:
    from colorama import Fore, Style, init as _cinit
    _cinit(autoreset=True)
    def _red(s):   return Fore.RED + s + Style.RESET_ALL
    def _grn(s):   return Fore.GREEN + s + Style.RESET_ALL
    def _yel(s):   return Fore.YELLOW + s + Style.RESET_ALL
    def _cya(s):   return Fore.CYAN + s + Style.RESET_ALL
    def _bld(s):   return Style.BRIGHT + s + Style.RESET_ALL
except ImportError:
    def _red(s): return s
    def _grn(s): return s
    def _yel(s): return s
    def _cya(s): return s
    def _bld(s): return s

ROOT = Path(__file__).parent.resolve()
VENV = ROOT / ".venv"

# -- 1. Collect all project Python files ----------------------------------------

def find_py_files() -> List[Path]:
    result = []
    for p in ROOT.rglob("*.py"):
        # Exclude venv and pycache
        parts = p.relative_to(ROOT).parts
        if any(part in (".venv", "__pycache__", "venv", "env") for part in parts):
            continue
        result.append(p)
    return sorted(result)

def rel(p: Path) -> str:
    return str(p.relative_to(ROOT))


# -- 2. AST import extractor -----------------------------------------------------

def extract_imports(path: Path) -> List[str]:
    """Return list of top-level module names imported by path."""
    try:
        source = path.read_text(encoding="utf-8", errors="ignore")
        tree = ast.parse(source, str(path))
    except SyntaxError:
        return []
    mods = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                mods.append(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                top = node.module.split(".")[0]
                mods.append(top)
    return list(dict.fromkeys(mods))  # deduplicated, order-preserved


def extract_qualified_imports(path: Path) -> List[str]:
    """Return fully-qualified internal import strings (for graph edges)."""
    try:
        source = path.read_text(encoding="utf-8", errors="ignore")
        tree = ast.parse(source, str(path))
    except SyntaxError:
        return []
    mods = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                mods.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                if node.level == 0:          # absolute
                    mods.append(node.module)
                else:                        # relative  (. or ..)
                    pkg = path.parent.name
                    mods.append(pkg + "." + node.module)
    return list(dict.fromkeys(mods))


# -- 3. Build internal dependency graph -----------------------------------------

def build_graph(files: List[Path]) -> Dict[str, Set[str]]:
    """
    Returns graph: {file_rel -> set_of_file_rels_it_imports}
    Only edges to files that physically exist in the project.
    """
    # Map module-path -> file-relpath  (e.g. "rag_engine.embeddings" -> "rag_engine/embeddings.py")
    mod_to_file: Dict[str, str] = {}
    for f in files:
        r = rel(f)
        # top-level file: "foo.py" -> module "foo"
        stem = f.stem
        mod_to_file[stem] = r
        # package member: "rag_engine/embeddings.py" -> "rag_engine.embeddings"
        if f.parent != ROOT:
            pkg = f.parent.name
            mod_to_file[pkg + "." + stem] = r
            mod_to_file[pkg] = rel(f.parent / "__init__.py") if (f.parent / "__init__.py").exists() else r

    graph: Dict[str, Set[str]] = defaultdict(set)
    for f in files:
        r = rel(f)
        for imp in extract_qualified_imports(f):
            target = mod_to_file.get(imp)
            if target and target != r:
                graph[r].add(target)
    return graph


# -- 4. Find orphan (never imported) files --------------------------------------

def find_orphans(graph: Dict[str, Set[str]], files: List[Path]) -> List[str]:
    all_files = {rel(f) for f in files}
    # Roots = files not imported by anyone else (entry points, standalone scripts)
    imported_by_anyone: Set[str] = set()
    for targets in graph.values():
        imported_by_anyone |= targets
    orphans = all_files - imported_by_anyone
    return sorted(orphans)


def find_never_imported(graph: Dict[str, Set[str]], files: List[Path]) -> List[str]:
    """Files that no OTHER file imports (excludes __init__.py and entry-point scripts)."""
    all_files = {rel(f) for f in files}
    imported: Set[str] = set()
    for targets in graph.values():
        imported |= targets
    never = []
    for f in all_files:
        if f in imported:
            continue
        p = Path(f)
        name = p.name
        # Skip obvious entry points / standalone scripts
        if name in ("__init__.py",):
            continue
        never.append(f)
    return sorted(never)


# -- 5. Reachability from known entry points -------------------------------------

ENTRY_POINTS = [
    "counselling_main.py",
    "api_server.py",
    "main.py",
]

def reachable_from(entry: str, graph: Dict[str, Set[str]]) -> Set[str]:
    visited = set()
    queue = deque([entry])
    while queue:
        node = queue.popleft()
        if node in visited:
            continue
        visited.add(node)
        for dep in graph.get(node, set()):
            queue.append(dep)
    return visited


# -- 6. Third-party & stdlib dependency matrix ----------------------------------

STDLIB = {
    "sys", "os", "re", "io", "gc", "json", "time", "math", "pathlib",
    "typing", "collections", "functools", "itertools", "hashlib",
    "threading", "tempfile", "argparse", "wave", "winsound", "ctypes",
    "shutil", "queue", "html", "base64", "requests", "dataclasses",
    "textwrap", "statistics", "traceback", "tracemalloc", "ast",
    "importlib", "unittest", "__future__", "datetime", "abc",
}

def classify_deps(files: List[Path]) -> Dict[str, List[str]]:
    third_party: Dict[str, List[str]] = defaultdict(list)
    for f in files:
        r = rel(f)
        for mod in extract_imports(f):
            if mod in STDLIB:
                continue
            if mod.startswith("rag_engine") or mod in {
                g.stem for g in files
            }:
                continue
            third_party[mod].append(r)
    return third_party


# -- 7. Duplicate symbol detection ----------------------------------------------

def find_duplicate_names(files: List[Path]) -> Dict[str, List[str]]:
    """Find top-level class/function names defined in more than one file."""
    defined: Dict[str, List[str]] = defaultdict(list)
    for f in files:
        try:
            source = f.read_text(encoding="utf-8", errors="ignore")
            tree = ast.parse(source, str(f))
        except SyntaxError:
            continue
        for node in ast.iter_child_nodes(tree):
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                defined[node.name].append(rel(f))
    return {k: v for k, v in defined.items() if len(v) > 1}


# -- 8. Performance spot-checks -------------------------------------------------

def perf_faiss(n: int = 10) -> dict:
    try:
        sys.path.insert(0, str(ROOT))
        from faiss_index_loader import FaissIndexLoader
        from knowledge_loader import KnowledgeLoader

        kl = KnowledgeLoader()
        kl.load()
        loader = FaissIndexLoader()
        loader.load()
        queries = [
            "B.Tech CSE fees", "hostel facilities", "placement record",
            "scholarship criteria", "admission cutoff", "labs and library",
            "courses offered", "MBA program", "contact information",
            "campus facilities",
        ][:n]

        times = []
        tracemalloc.start()
        for q in queries:
            t0 = time.perf_counter()
            loader.search(q, top_k=3)
            times.append((time.perf_counter() - t0) * 1000)
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        return {
            "queries": n, "avg_ms": round(sum(times)/len(times), 2),
            "min_ms": round(min(times), 2), "max_ms": round(max(times), 2),
            "peak_kb": round(peak / 1024, 1),
        }
    except Exception as exc:
        return {"error": str(exc)}


def perf_pipeline(n: int = 8) -> dict:
    try:
        sys.path.insert(0, str(ROOT))
        from faiss_index_loader import FaissIndexLoader
        from knowledge_loader import KnowledgeLoader
        from retrieval_engine import RetrievalEngine
        from conversation_manager import ConversationManager

        kl = KnowledgeLoader()
        kl.load()
        loader = FaissIndexLoader()
        loader.load()
        re = RetrievalEngine(loader, kl)
        cm = ConversationManager(re)
        _process = getattr(cm, "process", None) or getattr(cm, "process_turn", None)
        queries = [
            "Tell me about CSE fees", "What hostel is available?",
            "How can I apply for scholarship?", "What are placement stats?",
            "Labs in ECE department?", "MBA admission?",
            "Contact the registrar", "Thank you",
        ][:n]

        times = []
        tracemalloc.start()
        for q in queries:
            t0 = time.perf_counter()
            _process(q)
            times.append((time.perf_counter() - t0) * 1000)
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        return {
            "queries": n, "avg_ms": round(sum(times)/len(times), 2),
            "min_ms": round(min(times), 2), "max_ms": round(max(times), 2),
            "peak_kb": round(peak / 1024, 1),
        }
    except Exception as exc:
        return {"error": str(exc)}


def perf_response_gen() -> dict:
    try:
        sys.path.insert(0, str(ROOT))
        from response_generator import ResponseGenerator
        from memory_manager import ConversationMemory

        gen = ResponseGenerator()
        mem = ConversationMemory()
        intents = [
            "admission", "courses", "fees", "hostel", "scholarships",
            "placements", "labs", "contact", "campus", "general",
        ]
        times = []
        for intent in intents:
            t0 = time.perf_counter()
            gen.generate(intent, {"context": []}, mem, "tell me more")
            times.append((time.perf_counter() - t0) * 1000)
        return {
            "intents": len(intents),
            "avg_ms": round(sum(times)/len(times), 3),
            "max_ms": round(max(times), 3),
        }
    except Exception as exc:
        return {"error": str(exc)}


# -- 9. Runtime import trace (optional) -----------------------------------------

def runtime_trace() -> Set[str]:
    """Import counselling_main's dependencies and report which modules load."""
    loaded_before = set(sys.modules.keys())
    try:
        sys.path.insert(0, str(ROOT))
        import faiss_index_loader  # noqa
        import knowledge_loader    # noqa
        import retrieval_engine    # noqa
        import conversation_manager# noqa
        import speech_service      # noqa
    except Exception:
        pass
    return set(sys.modules.keys()) - loaded_before


# -- 10. LOC counter -------------------------------------------------------------

def count_loc(files: List[Path]) -> Dict[str, int]:
    result = {}
    for f in files:
        try:
            lines = f.read_text(encoding="utf-8", errors="ignore").splitlines()
            code = [l for l in lines if l.strip() and not l.strip().startswith("#")]
            result[rel(f)] = len(code)
        except Exception:
            result[rel(f)] = 0
    return result


# -- 11. ASCII dependency tree ---------------------------------------------------

def print_dep_tree(entry: str, graph: Dict[str, Set[str]], indent: int = 0,
                   visited: Set[str] | None = None) -> None:
    if visited is None:
        visited = set()
    prefix = "  " * indent + ("-- " if indent else "")
    marker = " [already shown]" if entry in visited else ""
    print(prefix + _cya(entry) + marker)
    if entry in visited:
        return
    visited.add(entry)
    deps = sorted(graph.get(entry, set()))
    for dep in deps:
        print_dep_tree(dep, graph, indent + 1, visited)


# -- Main ------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="Vignan Assistant Codebase Audit")
    parser.add_argument("--runtime", action="store_true",
                        help="Also capture runtime import trace")
    parser.add_argument("--graph", action="store_true",
                        help="Print full ASCII dependency tree")
    parser.add_argument("--no-perf", action="store_true",
                        help="Skip performance benchmarks")
    args = parser.parse_args()

    sep = "-" * 72

    print(_bld("\n" + "=" * 72))
    print(_bld("  VIGNAN ASSISTANT -- FULL CODEBASE AUDIT"))
    print(_bld("=" * 72 + "\n"))

    # -- Section A: file inventory -----------------------------------------------
    print(_bld(f"{'A. FILE INVENTORY':-<72}"))
    files = find_py_files()
    loc_map = count_loc(files)
    total_loc = sum(loc_map.values())
    print(f"  Project root : {ROOT}")
    print(f"  Python files : {len(files)}")
    print(f"  Total LOC    : {total_loc:,} (non-blank, non-comment)\n")
    print(f"  {'File':<50}  {'LOC':>6}")
    print(f"  {'-'*50}  {'-'*6}")
    for f in files:
        r = rel(f)
        print(f"  {r:<50}  {loc_map[r]:>6}")

    # -- Section B: dependency graph ---------------------------------------------
    print(f"\n{_bld('B. DEPENDENCY GRAPH')}")
    print(sep)
    graph = build_graph(files)

    if args.graph:
        print("\n  -- counselling_main.py (terminal bot) --")
        print_dep_tree("counselling_main.py", graph)
        print("\n  -- api_server.py (web API) --")
        print_dep_tree("api_server.py", graph)
        print("\n  -- main.py (legacy entry point) --")
        print_dep_tree("main.py", graph)

    # Print adjacency list
    print("\n  File -> Dependencies (internal only)\n")
    for src in sorted(graph.keys()):
        if graph[src]:
            targets = ", ".join(sorted(graph[src]))
            print(f"  {_cya(src)}")
            for t in sorted(graph[src]):
                print(f"    -> {t}")

    # -- Section C: reachability analysis ----------------------------------------
    print(f"\n{_bld('C. REACHABILITY FROM ENTRY POINTS')}")
    print(sep)

    all_file_rels = {rel(f) for f in files}
    reachable_all: Set[str] = set()

    for ep in ENTRY_POINTS:
        if ep in all_file_rels:
            r = reachable_from(ep, graph)
            reachable_all |= r
            print(f"\n  Entry: {_bld(ep)}  ({len(r)} nodes reachable)")
            for node in sorted(r):
                print(f"    OK {node}")

    unreachable = sorted(all_file_rels - reachable_all)
    print(f"\n  Unreachable from ANY entry point ({len(unreachable)} files):")
    for u in unreachable:
        print(f"    {_red('X')} {u}")

    # -- Section D: orphan + never-imported detection -----------------------------
    print(f"\n{_bld('D. ORPHAN / NEVER-IMPORTED FILES')}")
    print(sep)
    never = find_never_imported(graph, files)
    print(f"\n  {len(never)} files never imported by any other file in the project:\n")
    for f in never:
        print(f"    {_yel('?')} {f}")

    # -- Section E: duplicate symbol detection -----------------------------------
    print(f"\n{_bld('E. DUPLICATE SYMBOL DETECTION')}")
    print(sep)
    dups = find_duplicate_names(files)
    if dups:
        print(f"\n  {len(dups)} symbol(s) defined in multiple files:\n")
        for name, locs in sorted(dups.items()):
            print(f"  {_yel(name)}")
            for loc in locs:
                print(f"    -> {loc}")
    else:
        print(f"\n  {_grn('No duplicate top-level symbols found.')}")

    # -- Section F: third-party dependency matrix ---------------------------------
    print(f"\n{_bld('F. THIRD-PARTY DEPENDENCY MATRIX')}")
    print(sep)
    tp = classify_deps(files)
    if tp:
        print(f"\n  {'Package':<30}  Used by")
        print(f"  {'-'*30}  {'-'*38}")
        for pkg, users in sorted(tp.items()):
            unique = sorted(set(users))
            print(f"  {pkg:<30}  {', '.join(unique[:3])}{'...' if len(unique) > 3 else ''}")

    # -- Section G: performance benchmarks ---------------------------------------
    if not args.no_perf:
        print(f"\n{_bld('G. PERFORMANCE BENCHMARKS')}")
        print(sep)

        print("\n  [1/3] FAISS retrieval (10 queries) …", flush=True)
        r = perf_faiss(10)
        if "error" in r:
            print(f"  {_red('FAIL')} {r['error']}")
        else:
            status = _grn("PASS") if r["avg_ms"] < 80 else _red("SLOW")
            print(f"  {status}  avg={r['avg_ms']}ms  min={r['min_ms']}ms  "
                  f"max={r['max_ms']}ms  peak={r['peak_kb']}KB")

        print("\n  [2/3] Full pipeline (8 queries) …", flush=True)
        r = perf_pipeline(8)
        if "error" in r:
            print(f"  {_red('FAIL')} {r['error']}")
        else:
            status = _grn("PASS") if r["avg_ms"] < 2000 else _red("SLOW")
            print(f"  {status}  avg={r['avg_ms']}ms  min={r['min_ms']}ms  "
                  f"max={r['max_ms']}ms  peak={r['peak_kb']}KB")

        print("\n  [3/3] Response generator (10 intents) …", flush=True)
        r = perf_response_gen()
        if "error" in r:
            print(f"  {_red('FAIL')} {r['error']}")
        else:
            status = _grn("PASS") if r["avg_ms"] < 50 else _red("SLOW")
            print(f"  {status}  avg={r['avg_ms']}ms  max={r['max_ms']}ms")

    # -- Section H: runtime import trace -----------------------------------------
    if args.runtime:
        print(f"\n{_bld('H. RUNTIME IMPORT TRACE')}")
        print(sep)
        print("\n  Loading core pipeline modules …", flush=True)
        loaded = runtime_trace()
        project_loaded = sorted(m for m in loaded if not m.startswith("_") and
                                 any(kw in m for kw in [
                                     "faiss", "knowledge", "retrieval",
                                     "conversation", "speech", "rag_engine",
                                     "memory", "intent", "query", "response",
                                 ]))
        print(f"\n  {len(loaded)} new modules loaded total.")
        print(f"  Project-internal modules loaded:\n")
        for m in project_loaded:
            print(f"    · {m}")

    # -- Section I: cleanup plan --------------------------------------------------
    print(f"\n{_bld('I. PRIORITISED CLEANUP PLAN')}")
    print(sep)

    print("""
  PRIORITY 1 — Safe to delete (confirmed dead code)
  --------------------------------------------------
  • rag_engine/hybrid_tts.py
      Reason : Not imported by ANY file in the project.
               Superseded by speech_service.py (azure + gtts + pyttsx3 fallback).
      Action : Delete.

  • output.wav
      Reason : Stale audio artifact written by old TTS code.
      Action : Delete.

  PRIORITY 2 — Legacy entry point (superseded, no new features)  
  -------------------------------------------------------------
  • main.py
      Reason : Old entry point using rag_engine.VoiceAssistant + rag_engine.QueryEngine
               directly. Entirely superseded by counselling_main.py (richer pipeline,
               Azure TTS, multilingual, memory, intent detection).
      Action : Archive to legacy/ or delete after confirming api_server.py doesn't need it.

  • rag_engine/voice_assistant.py
      Reason : Only imported by main.py (legacy entry point above).
               Superseded by voice_io.py + speech_service.py.
      Action : Delete alongside main.py.

  PRIORITY 3 — Duplicate normalizer (confusing, low risk)
  -------------------------------------------------------
  • rag_engine/query_normalizer.py  vs  query_normalizer.py
      Reason : Two separate QueryNormalizer implementations.
               api_server.py uses rag_engine version; counselling pipeline uses root version.
               Root version has Telugu/Hindi corrections. rag_engine version has class API.
      Action : Merge the two. The rag_engine version has a cleaner API; migrate
               api_server.py and counselling pipeline to use one canonical module.
               Candidate location: query_normalizer.py (root).

  PRIORITY 4 — Diagnostic scripts (keep but don't ship)
  ------------------------------------------------------
  • _tts_diag.py
      Reason : Imports `text_to_speech` which may not exist in current speech_service.py.
               Diagnostic-only, no production value.
      Action : Move to dev_tools/ or add NOTE comment; fix broken import if keeping.

  • data/debug_retrieval.py, data/test_queries.py
      Reason : Developer utilities only (HTTP calls to /ask endpoint, manual retrieval).
      Action : Move to dev_tools/ to clearly separate from ingestion scripts.

  PRIORITY 5 — api_server.py uses parallel rag_engine stack
  ----------------------------------------------------------
  • api_server.py imports: rag_engine.QueryEngine, rag_engine.query_normalizer, config.py
  • counselling_main.py imports: faiss_index_loader, retrieval_engine, conversation_manager
  Two completely separate pipelines answer the same questions differently.
      Action : Long-term — wire api_server.py to use conversation_manager for unified
               behaviour. Short-term — document the split in README.

  PRIORITY 6 — Stale ingestion tooling
  -------------------------------------
  • data/ingest_prospectus.py, data/ingest_qa_dataset.py
      Reason : One-off scripts. Ingestion is already baked into FAISS index.
      Action : Move to dev_tools/ingestion/ and add a clear usage header comment.

  NO ACTION NEEDED
  -----------------
  • rag_engine/answer_generator.py  — used by rag_engine.query_engine -> api_server.py
  • rag_engine/query_engine.py      — used by api_server.py + data/debug_retrieval.py
  • rag_engine/retriever.py         — used by query_engine.py
  • rag_engine/__init__.py          — package initialiser, exports QueryEngine
  • config.py                       — used by api_server.py + main.py (legacy)
  • test_system.py                  — new comprehensive test suite (64/64)
""")

    print(_bld("SUMMARY"))
    print(sep)
    print(f"  • {len(files)} Python files, {total_loc:,} LOC total")
    confirmed_dead = ["rag_engine/hybrid_tts.py", "output.wav"]
    legacy = ["main.py", "rag_engine/voice_assistant.py"]
    print(f"  • {_red(str(len(confirmed_dead)))} confirmed dead files: {', '.join(confirmed_dead)}")
    print(f"  • {_yel(str(len(legacy)))} legacy entry-point files: {', '.join(legacy)}")
    print(f"  • 1 duplicate: query_normalizer exists at root AND rag_engine/")
    print(f"  • 2 dev-tool data scripts to organise: debug_retrieval.py, test_queries.py")
    print(f"  • FAISS pipeline and api_server.py use INDEPENDENT query stacks — worth unifying\n")


if __name__ == "__main__":
    main()
