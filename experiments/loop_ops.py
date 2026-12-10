from collections.abc import Mapping, Sequence

from tqdm import tqdm

from comfyui_image_scorer.domain.comparison.algorithm.loop_detection import (
    CutEntry,
    cycles_after_removal,
)
from comfyui_image_scorer.domain.graph.chain_manager import ChainManager
from comfyui_image_scorer.infrastructure.persistence.comparisons_repository import (
    remove_comparison,
)

SIDE_STYLES: tuple[tuple[str, str], tuple[str, str]] = (
    ("WINNER", "tab:green"),
    ("LOSER", "tab:red"),
)


def cut_filenames_and_titles(
    entries: Sequence[CutEntry],
    show_top: int,
    max_removals: int,
    public_scores: Mapping[str, float],
    db_scores: Mapping[str, float],
    score_form: str = "",
) -> tuple[list[str], list[str]]:
    shown = entries[:show_top] if show_top > 0 else entries
    apply_count = len(entries) if max_removals <= 0 else min(max_removals, len(entries))
    filenames: list[str] = []
    titles: list[str] = []
    for row_index, cut in enumerate(shown):
        link = cut.link
        winner = link.winner
        loser = link.loser
        header = (
            f"Cut {row_index + 1}/{len(entries)}"
            f"{'  [WILL REMOVE]' if row_index < apply_count else '  [LATER PASS]'}\n"
            f"{winner[:40]} -> {loser[:40]}\n"
            f"gap={cut.gap:+.3f}  id={link.id}  ts={link.timestamp}\n"
            f"SCC {cut.scc_id} (size {cut.scc_size})  cycle length {cut.cycle_length}"
        )
        for column, filename in enumerate((winner, loser)):
            label, _color = SIDE_STYLES[column]
            title = (
                f"{label} | {score_form} Score={public_scores.get(filename, 0.0):.3f} "
                f"(db={db_scores.get(filename, 0.0):.3f})\n{filename}"
            )
            filenames.append(filename)
            titles.append(f"{header}\n{title}" if column == 0 else title)
    return filenames, titles


def apply_cut_entries(
    entries: Sequence[CutEntry],
    max_removals: int,
    preview: bool,
    complete: bool,
    chain: ChainManager,
) -> None:
    applied = entries if max_removals <= 0 else entries[:max_removals]
    if not entries:
        print("Nothing to remove - the cut list is empty")
        return
    if not complete:
        print("Refusing removal: cut set incomplete")
        return
    if preview:
        print(f"Preview: {len(applied)} of {len(entries)} cuts would be applied")
        return

    ok_pairs: set[tuple[str, str]] = set()
    with tqdm(
        total=len(applied), desc="Removing comparisons", unit="cut", delay=3
    ) as bar:
        for cut in applied:
            if remove_comparison(filename_a=cut.canon[0], filename_b=cut.canon[1]):
                ok_pairs.add(cut.canon)
            else:
                print(f"No comparison rows found for pair {cut.canon}")
            bar.update(1)

    post_cyclic = cycles_after_removal(chain, ok_pairs)
    if not post_cyclic:
        print(f"Graph clean: 0 cycles after removing {len(ok_pairs)} pairs")
    elif len(applied) < len(entries):
        sizes = sorted((len(m) for m in post_cyclic), reverse=True)[:20]
        print(
            f"Staged pass: applied {len(ok_pairs)} of {len(entries)} cuts; "
            f"{len(post_cyclic)} SCC(s) still cyclic (top sizes {sizes})"
        )
    else:
        sizes = sorted((len(m) for m in post_cyclic), reverse=True)[:20]
        print(
            f"Unexpected: {len(post_cyclic)} cyclic SCC(s) remain after the "
            f"complete cut set (top sizes {sizes})"
        )
    print("Run 'scorer.py database sync' so the changes persist")
