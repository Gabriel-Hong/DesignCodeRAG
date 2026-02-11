"""Rich-based terminal display helpers."""

from __future__ import annotations

import sys
import io

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table

if sys.platform == "win32":
    for stream_name in ("stdout", "stderr", "stdin"):
        stream = getattr(sys, stream_name)
        if hasattr(stream, "buffer"):
            mode = "r" if stream_name == "stdin" else "w"
            wrapped = io.TextIOWrapper(stream.buffer, encoding="utf-8", errors="replace")
            setattr(sys, stream_name, wrapped)

console = Console(force_terminal=True)


def print_answer(answer: str, sources: list[dict]) -> None:
    """Display an answer with source citations."""
    console.print()
    console.print(Panel(Markdown(answer), title="답변", border_style="green"))

    if sources:
        table = Table(title="출처", show_lines=True)
        table.add_column("#", style="dim", width=3)
        table.add_column("문서", style="cyan")
        table.add_column("페이지", justify="center")
        table.add_column("절/항", style="green")

        for i, src in enumerate(sources, 1):
            table.add_row(
                str(i),
                src.get("doc_name", ""),
                str(src.get("page_start", "?")),
                src.get("section_title", ""),
            )

        console.print(table)
    console.print()


def print_documents(documents: list[dict]) -> None:
    """Display a list of ingested documents."""
    if not documents:
        console.print("[yellow]인덱싱된 문서가 없습니다.[/yellow]")
        return

    table = Table(title="인덱싱된 문서 목록")
    table.add_column("문서명", style="cyan")
    table.add_column("청크 수", justify="right", style="green")

    for doc in documents:
        table.add_row(doc["name"], str(doc["chunks"]))

    console.print(table)


def print_stats(stats: dict) -> None:
    """Display index statistics."""
    if not stats.get("exists"):
        console.print("[yellow]인덱스가 존재하지 않습니다.[/yellow]")
        return

    console.print(f"[bold]총 청크 수:[/bold] {stats['doc_count']}")
    console.print(f"[bold]문서 수:[/bold]   {len(stats['documents'])}")
    print_documents(stats["documents"])


def print_error(message: str) -> None:
    console.print(f"[bold red]오류:[/bold red] {message}")


def print_success(message: str) -> None:
    console.print(f"[bold green]완료:[/bold green] {message}")


def print_info(message: str) -> None:
    console.print(f"[bold blue]정보:[/bold blue] {message}")


# ── Welcome Banner ──────────────────────────────────

RACCOON_LINES: list[str] = [
    "         [#8B7355]▄[/][#8B7355 on #6B5344]▀▀▀[/][#8B7355]▄[/]     [#8B7355]▄[/][#8B7355 on #6B5344]▀▀▀[/][#8B7355]▄[/]",
    "         [#8B7355]█[/][#6B5344 on #C4A882]▀[/][#DCCBB0 on #C4A882]▀[/][#6B5344 on #C4A882]▀[/][#8B7355 on #C4A882]▀[/][#8B7355]▄▄▄▄▄[/][#8B7355 on #C4A882]▀[/][#6B5344 on #C4A882]▀[/][#DCCBB0 on #C4A882]▀[/][#6B5344 on #C4A882]▀[/][#8B7355]█[/]",
    "        [#8B7355]▄[/][#8B7355 on #C4A882]▀[/][#C4A882 on #3d3028]▀▀▀[/][#FFFFFF]█[/][#C4A882 on #3d3028]▀▀[/][#C4A882 on #DCCBB0]▀[/][#C4A882 on #3d3028]▀▀[/][#FFFFFF]█[/][#C4A882 on #3d3028]▀▀▀[/][#8B7355 on #C4A882]▀[/][#8B7355]▄[/]",
    "        [#8B7355]█[/][#3d3028]██[/][#FFFFFF]██[/][#1a1a1a]██[/][#3d3028 on #C4A882]▀[/][#C4A882]█[/][#3d3028 on #C4A882]▀[/][#1a1a1a]██[/][#FFFFFF]██[/][#3d3028]██[/][#8B7355]█[/]",
    "       [#8B7355]▄[/][#8B7355 on #C4A882]▀[/][#C4A882]█[/][#3d3028 on #C4A882]▀▀▀[/][#3d3028 on #EDE3D4]▀[/][#C4A882 on #EDE3D4]▀▀[/][#C4A882 on #1a1a1a]▀[/][#C4A882 on #EDE3D4]▀▀[/][#3d3028 on #EDE3D4]▀[/][#3d3028 on #C4A882]▀▀▀[/][#C4A882]█[/][#8B7355 on #C4A882]▀[/][#8B7355]▄[/]",
    "       [#8B7355]█[/][#C4A882]██████[/][#EDE3D4 on #C4A882]▀▀▀▀▀[/][#C4A882]██████[/][#8B7355]█[/]",
    "        [#8B7355]▀[/][#C4A882 on #8B7355]▀▀[/][#C4A882]███████████[/][#C4A882 on #8B7355]▀▀[/][#8B7355]▀[/]",
    "           [#8B7355]▄▄▄▄▄▄▄▄▄▄▄[/]",
]


def print_banner(
    version: str,
    es_connected: bool,
    es_url: str,
    doc_count: int,
    chunk_count: int,
    llm_model: str,
    embed_model: str,
    python_version: str,
) -> None:
    """Display the welcome banner with raccoon art and system status."""
    console.print()
    for line in RACCOON_LINES:
        console.print(line)
    console.print()
    console.print(f"  [bold cyan]Design-Code-RAG[/]  [dim]v{version}[/]")
    console.print("  [dim]한국 건축구조기준 RAG 시스템[/]")
    console.print("  [dim]─────────────────────────────[/]")
    es_label = "[green]● 정상[/]" if es_connected else "[red]● 연결 안됨[/]"
    console.print(f"  ES 연결:      {es_label} [dim]({es_url})[/]")
    if es_connected:
        console.print(f"  인덱스 문서:  [cyan]{doc_count}[/]개 ([green]{chunk_count}[/] chunks)")
    else:
        console.print("  인덱스 문서:  [dim]확인 불가[/]")
    console.print(f"  LLM 모델:     [yellow]{llm_model}[/]")
    console.print(f"  임베딩 모델:  [yellow]{embed_model}[/]")
    console.print(f"  Python:       [dim]{python_version}[/]")
    console.print("  [dim]─────────────────────────────[/]")
    console.print("  [cyan]/ingest[/] │ [cyan]/list[/] │ [cyan]/stats[/] │ [cyan]/delete[/] │ [cyan]/clear[/] │ [cyan]/help[/] │ [cyan]/quit[/]")
    console.print()
