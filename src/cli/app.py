"""CLI entry point — Click commands for the Design-Code-RAG system."""

from __future__ import annotations

import shlex
from pathlib import Path

import click

from src.cli.display import (
    console,
    print_answer,
    print_banner,
    print_documents,
    print_error,
    print_info,
    print_stats,
    print_success,
)
from src.config import load_settings


# ── Session REPL ────────────────────────────────────

_HELP_TEXT = """\
[bold]슬래시 커맨드:[/]
  [cyan]/ingest <경로> [--force][/]  문서(PDF/디렉토리) 인덱싱
  [cyan]/list[/]                     인덱싱된 문서 목록
  [cyan]/stats[/]                    인덱스 통계
  [cyan]/delete <문서명>[/]          인덱싱된 문서 삭제
  [cyan]/sources[/]                  이전 답변의 출처 보기
  [cyan]/clear[/]                    대화 초기화
  [cyan]/help[/]                     이 도움말 표시
  [cyan]/quit[/]                     세션 종료
  그 외 입력은 질문으로 처리됩니다."""


def _run_session(settings) -> None:
    """Interactive REPL session — shared by main() and chat()."""
    from src.query.pipeline import QueryPipeline

    pipeline = QueryPipeline(settings)
    console.print()

    last_sources: list[dict] = []

    while True:
        try:
            question = console.input("[bold cyan]질문>[/bold cyan] ").strip()
        except (EOFError, KeyboardInterrupt):
            console.print("\n[dim]종료합니다.[/dim]")
            break

        if not question:
            continue

        # ── Slash commands ──────────────────────────
        if question.startswith("/"):
            try:
                parts = shlex.split(question)
            except ValueError:
                parts = question.split()
            cmd = parts[0].lower()

            if cmd == "/quit":
                console.print("[dim]종료합니다.[/dim]")
                break

            elif cmd == "/clear":
                pipeline.clear_history()
                console.print("[dim]대화가 초기화되었습니다.[/dim]")
                continue

            elif cmd == "/help":
                console.print(_HELP_TEXT)
                continue

            elif cmd == "/sources":
                if last_sources:
                    print_answer("(이전 답변의 출처)", last_sources)
                else:
                    print_info("아직 출처가 없습니다.")
                continue

            elif cmd in ("/list", "/docs"):
                from src.store.es_store import ESStore

                store = ESStore(settings)
                store.ensure_index()
                print_documents(store.list_documents())
                continue

            elif cmd == "/stats":
                from src.store.es_store import ESStore

                store = ESStore(settings)
                print_stats(store.stats())
                continue

            elif cmd == "/ingest":
                if len(parts) < 2:
                    print_error("/ingest <경로> [--force]  — 경로를 지정하세요.")
                    continue
                target = Path(parts[1])
                force = "--force" in parts[2:]
                if not target.exists():
                    print_error(f"경로를 찾을 수 없습니다: {target}")
                    continue

                from src.ingest.pipeline import IngestPipeline

                ing = IngestPipeline(settings)
                if target.is_file():
                    count = ing.ingest_document(target, force=force)
                    if count == 0:
                        print_info(f"{target.name}은 이미 인덱싱되어 있습니다. (--force 옵션으로 재인덱싱)")
                    else:
                        print_success(f"{target.name}: {count}개 청크 인덱싱 완료")
                elif target.is_dir():
                    results = ing.ingest_directory(target, force=force)
                    for name, count in results.items():
                        if count == 0:
                            print_info(f"{name}: 이미 인덱싱됨 (건너뜀)")
                        else:
                            print_success(f"{name}: {count}개 청크 인덱싱 완료")
                    if not results:
                        print_info("디렉토리에 PDF 파일이 없습니다.")
                else:
                    print_error("유효한 파일 또는 디렉토리 경로가 아닙니다.")
                continue

            elif cmd == "/delete":
                if len(parts) < 2:
                    print_error("/delete <문서명>  — 문서명을 지정하세요.")
                    continue
                doc_name = parts[1]
                from src.store.es_store import ESStore

                store = ESStore(settings)
                deleted = store.delete_by_doc_name(doc_name)
                if deleted:
                    print_success(f"{doc_name}: {deleted}개 청크 삭제 완료")
                else:
                    print_info(f"{doc_name}: 해당 문서를 찾을 수 없습니다.")
                continue

            else:
                print_error(f"알 수 없는 커맨드: {cmd}  (/help 로 도움말 확인)")
                continue

        # ── Regular question ────────────────────────
        result = pipeline.chat(question)
        last_sources = result.sources
        print_answer(result.answer, result.sources)


# ── CLI Group & Commands ────────────────────────────

@click.group(invoke_without_command=True)
@click.pass_context
def main(ctx: click.Context) -> None:
    """Design-Code-RAG: 한국 건축구조기준 RAG 시스템"""
    if ctx.invoked_subcommand is not None:
        return

    import sys
    from importlib.metadata import version as pkg_version

    try:
        ver = pkg_version("design-code-rag")
    except Exception:
        ver = "0.1.0"

    settings = load_settings()

    es_connected, doc_count, chunk_count = False, 0, 0
    try:
        from src.store.es_store import ESStore

        store = ESStore(settings)
        stat = store.stats()
        if stat.get("exists"):
            es_connected = True
            doc_count = len(stat.get("documents", []))
            chunk_count = stat.get("doc_count", 0)
    except Exception:
        pass

    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    print_banner(
        version=ver,
        es_connected=es_connected,
        es_url=settings.elasticsearch.url,
        doc_count=doc_count,
        chunk_count=chunk_count,
        llm_model=settings.llm.model,
        embed_model=settings.embedding.model,
        python_version=py_ver,
    )

    _run_session(settings)


@main.command()
@click.argument("path", type=click.Path(exists=True))
@click.option("--force", is_flag=True, help="이미 인덱싱된 문서를 재인덱싱합니다.")
def ingest(path: str, force: bool) -> None:
    """PDF 파일 또는 디렉토리를 인덱싱합니다."""
    from src.ingest.pipeline import IngestPipeline

    settings = load_settings()
    pipeline = IngestPipeline(settings)
    target = Path(path)

    if target.is_file():
        count = pipeline.ingest_document(target, force=force)
        if count == 0:
            print_info(f"{target.name}은 이미 인덱싱되어 있습니다. (--force 옵션으로 재인덱싱)")
        else:
            print_success(f"{target.name}: {count}개 청크 인덱싱 완료")
    elif target.is_dir():
        results = pipeline.ingest_directory(target, force=force)
        for name, count in results.items():
            if count == 0:
                print_info(f"{name}: 이미 인덱싱됨 (건너뜀)")
            else:
                print_success(f"{name}: {count}개 청크 인덱싱 완료")
        if not results:
            print_info("디렉토리에 PDF 파일이 없습니다.")
    else:
        print_error("유효한 파일 또는 디렉토리 경로가 아닙니다.")


@main.command()
@click.argument("question")
def ask(question: str) -> None:
    """단일 질문에 답변합니다."""
    from src.query.pipeline import QueryPipeline

    settings = load_settings()
    pipeline = QueryPipeline(settings)
    result = pipeline.ask(question)
    print_answer(result.answer, result.sources)


@main.command()
def chat() -> None:
    """대화형 Q&A 모드를 시작합니다."""
    settings = load_settings()
    console.print("[bold green]Design-Code-RAG 대화형 모드[/bold green]")
    _run_session(settings)


@main.command("list")
def list_docs() -> None:
    """인덱싱된 문서 목록을 표시합니다."""
    from src.store.es_store import ESStore

    settings = load_settings()
    store = ESStore(settings)
    store.ensure_index()
    print_documents(store.list_documents())


@main.command()
@click.argument("doc_name")
def delete(doc_name: str) -> None:
    """인덱싱된 문서를 삭제합니다."""
    from src.store.es_store import ESStore

    settings = load_settings()
    store = ESStore(settings)
    deleted = store.delete_by_doc_name(doc_name)
    if deleted:
        print_success(f"{doc_name}: {deleted}개 청크 삭제 완료")
    else:
        print_info(f"{doc_name}: 해당 문서를 찾을 수 없습니다.")


@main.command()
def stats() -> None:
    """인덱스 통계를 표시합니다."""
    from src.store.es_store import ESStore

    settings = load_settings()
    store = ESStore(settings)
    print_stats(store.stats())


if __name__ == "__main__":
    main()
