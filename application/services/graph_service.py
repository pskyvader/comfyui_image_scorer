"""Application service owning graph-level selection memory accessors."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import cast
import time


from ...core.observability.logger import get_logger, ModuleLogger

from ...domain.ports.repository import (
    ComparisonRow,
    ImageRepository,
    ComparisonRepository,
    ImageRow,
    ImageRowForInsert,
    ParameterLink,
    ParameterRepository,
    ParameterRow,
    ParameterType,
    RatingStateUpdate,
)
from ...domain.graph.chain_manager import ChainManager
from ...domain.graph.node_proxy import NodeProxy
from ...domain.graph.chain_proxy import ChainProxy
from ...domain.graph.component_proxy import ComponentProxy
from ...domain.graph.link_proxy import LinkProxy, LinkRecord
from ...domain.ports.cache import CacheProvider
from ...domain.ports.graph import GraphStructure

logger: ModuleLogger = get_logger(__name__)


class CrystalGraph:
    """Main graph API. All access through get_* methods returning proxy objects."""

    def __init__(
        self,
        image_repo: ImageRepository | None = None,
        comparison_repo: ComparisonRepository | None = None,
        parameter_repo: ParameterRepository | None = None,
        cache: CacheProvider | None = None,
    ) -> None:
        self._chain: ChainManager = ChainManager()
        self._node_data: dict[str, ImageRow] = {}
        self._rebuilding: bool = False
        self._image_repo = image_repo
        self._comparison_repo = comparison_repo
        self._parameter_repo = parameter_repo
        self._cache = cache
        self._loaded: bool = False
        # Selection working memory (#49/#50): replaces the former module-level
        # _skip_before/_existing_pairs/_last_chains_index globals.
        self._skip_before: int = 0
        self._existing_pairs: set[tuple[str, str]] = set()

    def _make_node(self, node_id: str) -> NodeProxy:
        return NodeProxy(self._chain, node_id, self._node_data.get(node_id))

    def _make_chain(self, chain_id: int, nodes: list[str]) -> ChainProxy:
        return ChainProxy(self._chain, chain_id, nodes)

    def _make_component(self, component_id: int) -> ComponentProxy:
        return ComponentProxy(self._chain, component_id)

    def _make_link(self, record: LinkRecord) -> LinkProxy:
        return LinkProxy(self._chain, record)

    def get_chain_manager(self) -> ChainManager:
        """Return the chain manager for graph algorithms that need raw reachability."""
        return self._chain

    # -- Lifecycle ------------------------------------------------------
    def is_loaded(self) -> bool:
        """Return whether this graph has been explicitly built from data."""
        return self._loaded

    def get_main_chain_member_count(self, chain_id: int) -> int:
        """Return how many nodes have ``chain_id`` as their main chain."""
        return self._chain.get_main_chain_member_count(chain_id)

    def rebuild_from_database(
        self,
        images: list[ImageRow] | None = None,
        comparisons: list[ComparisonRow] | None = None,
    ) -> None:
        """Replace the loaded graph from the repositories.

        A rebuild discards the in-memory node map and rebuilds it from the rows
        handed in, so the map is intentionally left stale for callers that add
        rows without rebuilding. Callers that mutate rows directly must
        invalidate the map themselves.
        """
        _start = time.perf_counter()
        if self._rebuilding:
            logger.warning("Already rebuilding, skipping nested call")
            return
        self._rebuilding = True
        logger.info("Rebuilding chain from database...", start_timer=_start)

        if images is None:
            if self._image_repo is None:
                self._rebuilding = False
                raise RuntimeError("No ImageRepository provided and no images passed")
            images = self._image_repo.list_nodes()
        if comparisons is None:
            if self._comparison_repo is None:
                self._rebuilding = False
                raise RuntimeError(
                    "No ComparisonRepository provided and no comparisons passed"
                )
            comparisons = self._comparison_repo.list_links()

        self._node_data = {img["filename"]: img for img in images}
        self._chain.set_built_at(datetime.now(timezone.utc))

        all_filenames: set[str] = set(self._node_data.keys())
        comp: ComparisonRow
        for comp in comparisons:
            all_filenames.add(comp["filename_a"])
            all_filenames.add(comp["filename_b"])

        self._chain.build(comparisons, all_filenames=all_filenames)
        self._loaded = True
        self._rebuilding = False
        logger.info("rebuild from database complete", start_timer=_start)

    def apply_link(self, winner: str, loser: str) -> LinkProxy | None:
        return LinkProxy(self._chain, self._chain.apply_link(winner, loser))

    def add_link(
        self,
        filename_a: str,
        filename_b: str,
        winner: str,
        timestamp: str,
    ) -> int:
        if self._comparison_repo is None:
            raise RuntimeError("No ComparisonRepository provided")
        link_id = self._comparison_repo.add_comparison(
            filename_a=filename_a,
            filename_b=filename_b,
            winner=winner,
            timestamp=timestamp,
        )
        loser = filename_b if winner == filename_a else filename_a
        record = self._chain.apply_link(winner, loser)
        record.id = link_id
        record.timestamp = timestamp
        return link_id

    def add_comparisons_bulk(self, rows: list[ComparisonRow]) -> list[int]:
        """Record many comparisons, one transaction per call, and update the chain.

        The in-memory graph is updated exactly as add_link would, so callers see
        a consistent chain as soon as the call returns.
        """
        if self._comparison_repo is None:
            raise RuntimeError("No ComparisonRepository provided")
        link_ids = self._comparison_repo.add_comparisons_bulk(rows)
        for row, link_id in zip(rows, link_ids):
            filename_a = str(row["filename_a"])
            filename_b = str(row["filename_b"])
            winner = str(row["winner"])
            timestamp = str(row.get("timestamp") or "")
            loser = filename_b if winner == filename_a else filename_a
            record = self._chain.apply_link(winner, loser)
            record.id = link_id
            record.timestamp = timestamp
        return link_ids

    # -- Selection working memory (#49/#50) ------------------------------

    def reset_selection_state(self) -> None:
        self._skip_before = 0
        self._existing_pairs = set()

    def get_skip_before(self) -> int:
        return self._skip_before

    def set_skip_before(self, value: int) -> None:
        self._skip_before = value

    def get_existing_pairs(self) -> set[tuple[str, str]]:
        return self._existing_pairs

    def set_existing_pairs(self, pairs: set[tuple[str, str]]) -> None:
        self._existing_pairs = pairs

    # -- Images snapshot cache (replaces domain/comparison/state.py) -----

    def get_images_snapshot(self) -> list[ImageRow] | None:
        if self._cache is None:
            return None
        cached = self._cache.get("images")
        if not isinstance(cached, list):
            return None
        return cast(list[ImageRow], cached)

    def set_images_snapshot(self, images: list[ImageRow]) -> None:
        assert self._cache is not None
        self._cache.set("images", images)

    def invalidate_images_snapshot(self) -> None:
        if self._cache is not None:
            self._cache.invalidate("images")

    # -- Cache ----------------------------------------------------------

    def is_cache_stale(self) -> bool:
        if self._chain.get_built_at() is None:
            return True
        if self._comparison_repo is not None:
            if (
                self._comparison_repo.get_total_comparisons()
                != self._chain.get_link_count()
            ):
                return True
        return False

    # -- Node lookups ---------------------------------------------------

    def get_node(self, node_id: str | None) -> NodeProxy | None:
        if node_id is None or node_id not in self._chain.get_all_filenames():
            return None
        return self._make_node(node_id)

    def get_all_nodes(
        self, only_top: bool = False, only_bottom: bool = False
    ) -> list[NodeProxy]:
        if only_top and only_bottom:
            raise ValueError("only_top and only_bottom cannot both be True")
        if only_top:
            return [self._make_node(n) for n in self._chain.get_top_nodes()]
        if only_bottom:
            return [self._make_node(n) for n in self._chain.get_bottom_nodes()]
        return [self._make_node(n) for n in self._chain.get_all_filenames()]

    # -- Chain lookups --------------------------------------------------

    def get_chain(
        self, node_id: str | None = None, chain_id: int | None = None
    ) -> ChainProxy | None:
        if (node_id is None) == (chain_id is None):
            raise ValueError("Exactly one of node_id or chain_id is required")
        if node_id is not None:
            if node_id not in self._chain.get_all_filenames():
                return None
            main: tuple[int, list[str]] | None = self._chain.get_node_main_chain(
                node_id
            )
            if main is None:
                return None
            return self._make_chain(main[0], main[1])
        if chain_id is not None:
            chains: dict[int, list[str]] = self._chain.get_chains()
            if chain_id < 0 or chain_id not in chains:
                return None
            return self._make_chain(chain_id, chains[chain_id])
        return None

    def get_all_chains(
        self,
        min_length: int = 0,
        sort_order: str = "desc",
    ) -> list[ChainProxy]:
        result = [
            self._make_chain(chain_id, nodes)
            for chain_id, nodes in self._chain.get_chains().items()
        ]
        if min_length > 0:
            result = [chain for chain in result if min_length <= chain.length]
        result.sort(key=lambda chain: chain.length, reverse=(sort_order != "asc"))
        return result

    def get_component(
        self,
        node_id: str | None = None,
        component_id: int | None = None,
        chain_id: int | None = None,
    ) -> ComponentProxy | None:
        n_specified: int = sum(
            1 for x in (node_id, component_id, chain_id) if x is not None
        )
        if n_specified != 1:
            raise ValueError(
                "Exactly one of node_id, component_id, or chain_id is required"
            )
        if node_id is not None:
            cid = self._chain.get_component_id(node_id)
            if cid is None:
                return None
            return self._make_component(cid)
        if component_id is not None:
            if component_id not in self._chain.get_component_ids():
                return None
            return self._make_component(component_id)
        if chain_id is not None:
            chain: ChainProxy | None = self.get_chain(chain_id=chain_id)
            if chain is None or not chain.nodes:
                return None
            component_id = self._chain.get_component_id(chain.nodes[0].filename)
            if component_id is None:
                return None
            return self._make_component(component_id)
        return None

    def get_all_components(self) -> list[ComponentProxy]:
        return [
            self._make_component(component_id)
            for component_id in self._chain.get_component_ids()
        ]

    # -- Links ----------------------------------------------------------

    def get_all_links(self) -> list[LinkProxy]:
        _start = time.perf_counter()
        records = self._chain.get_link_history()
        logger.debug(f"records: {len(records)}", start_timer=_start)
        return [self._make_link(record) for record in records]

    def get_link_count(self) -> int:
        return self._chain.get_link_count()

    def get_node_count(self) -> int:
        return len(self._chain.get_all_filenames())

    # -- Stats ----------------------------------------------------------

    def get_graph_stats(self) -> GraphStructure:
        chains: list[list[str]] = list((self._chain.get_chains()).values())
        built_at: datetime | None = self._chain.get_built_at()
        return {
            "total_nodes": len(self._chain.get_all_filenames()),
            "total_links": self._chain.get_link_count(),
            "total_components": self._chain.get_component_count(),
            "total_chains": len(chains),
            "longest_chain_depth": max((len(c) for c in chains), default=0),
            "top_nodes_count": len(self._chain.get_top_nodes()),
            "bottom_nodes_count": len(self._chain.get_bottom_nodes()),
            "built_at": built_at.isoformat() if built_at is not None else None,
        }

    def are_in_same_path(self, img1: str, img2: str) -> bool:
        return self._chain.are_in_same_path(img1, img2)

    def get_cascade_score(self, first: str, second: str) -> int:
        return self._chain.get_cascade_score(first, second)

    def get_cascade_range(self, first: str, second: str) -> tuple[int, int]:
        return self._chain.get_cascade_range(first, second)

    # -- Repository facade (#47): the single DB-facing surface ----------

    def add_image(
        self,
        filename: str,
        score: float,
        comparison_count: int,
        prompt_tags: str | None,
        rating_mu: float,
        rating_sigma: float,
        added_at: float,
    ) -> bool:
        """Insert one image row into the repository.

        The in-memory node map is intentionally not updated here. Rows are
        inserted in bulk during a scan and the map is replaced wholesale by the
        next rebuild, so mutating it per row would only cost lookups.
        """
        assert self._image_repo is not None
        return self._image_repo.add_image(
            filename=filename,
            score=score,
            comparison_count=comparison_count,
            prompt_tags=prompt_tags,
            rating_mu=rating_mu,
            rating_sigma=rating_sigma,
            added_at=added_at,
        )

    def add_images_bulk(self, rows: list[ImageRowForInsert]) -> int:
        """Insert image rows in bulk, leaving the in-memory node map stale.

        Same reasoning as ``add_image``: the map is rebuilt wholesale rather
        than patched row by row.
        """
        assert self._image_repo is not None
        return self._image_repo.add_images_bulk(rows)

    def update_image_rating_states_bulk(
        self, rows: list[RatingStateUpdate]
    ) -> int:
        """Apply rating updates to the repository and the in-memory map.

        ``rows`` must name images already present in the map. A missing
        filename raises ``KeyError`` on purpose: the ranking pipeline only
        updates rows it has already loaded, so a miss means the caller and the
        map disagree about what exists, and silently skipping the map update
        would leave the proxy reporting a stale rating.
        """
        assert self._image_repo is not None
        for filename, score, rating_mu, rating_sigma, comparison_count in rows:
            image = self._node_data[filename]
            image["score"] = score
            image["rating_mu"] = rating_mu
            image["rating_sigma"] = rating_sigma
            image["comparison_count"] = comparison_count
        return self._image_repo.update_image_rating_states_bulk(rows)

    def update_image_rating_state(
        self,
        filename: str,
        score: float,
        rating_mu: float,
        rating_sigma: float,
        comparison_count: int,
        touch_timestamp: bool,
    ) -> bool:
        """Update one image's rating in the repository and the in-memory map.

        Raises ``KeyError`` for an unknown filename for the same reason as
        ``update_image_rating_states_bulk``.
        """
        assert self._image_repo is not None

        image = self._node_data[filename]
        image["score"] = score
        image["rating_mu"] = rating_mu
        image["rating_sigma"] = rating_sigma
        image["comparison_count"] = comparison_count
        image["last_compared_at"] = (
            datetime.now(timezone.utc).isoformat()
            if touch_timestamp
            else image["last_compared_at"]
        )

        return self._image_repo.update_image_rating_state(
            filename=filename,
            score=score,
            rating_mu=rating_mu,
            rating_sigma=rating_sigma,
            comparison_count=comparison_count,
            touch_timestamp=touch_timestamp,
        )

    def update_image_tags(self, filename: str, prompt_tags: str) -> None:
        assert self._image_repo is not None
        self._image_repo.update_image_tags(filename, prompt_tags)

    def set_image_parameters(
        self, filename: str, parameters: list[ParameterLink]
    ) -> None:
        assert self._parameter_repo is not None
        self._parameter_repo.set_image_parameters(filename, parameters)

    def list_parameters(
        self, parameter_type: ParameterType | None = None, prefix: str = ""
    ) -> list[ParameterRow]:
        assert self._parameter_repo is not None
        return self._parameter_repo.list_parameters(parameter_type, prefix)

    def list_image_parameters(self, filename: str) -> list[ParameterLink]:
        assert self._parameter_repo is not None
        return self._parameter_repo.list_image_parameters(filename)

    def find_images_for_parameter(
        self,
        name: str,
        parameter_type: ParameterType,
        min_weight: float,
        max_weight: float,
    ) -> set[str]:
        assert self._parameter_repo is not None
        return self._parameter_repo.find_images_for_parameter(
            name, parameter_type, min_weight, max_weight
        )

    def clear_all_images(self) -> None:
        assert self._image_repo is not None
        self._image_repo.clear_all_images()

    def reset_all_image_ratings(self, score: float) -> bool:
        assert self._image_repo is not None
        return self._image_repo.reset_all_image_ratings(score)

    def comparison_exists_for_pair(self, filename_a: str, filename_b: str) -> bool:
        assert self._comparison_repo is not None
        return self._comparison_repo.comparison_exists_for_pair(filename_a, filename_b)

    def clean_comparisons(self) -> dict[str, int]:
        assert self._comparison_repo is not None
        return self._comparison_repo.clean_comparisons()

    def clear_all_comparisons(self) -> None:
        assert self._comparison_repo is not None
        self._comparison_repo.clear_all_comparisons()
        self._chain.build([], all_filenames=set())
        self._node_data.clear()
        self._chain.clear_link_history()
        self._loaded = False
