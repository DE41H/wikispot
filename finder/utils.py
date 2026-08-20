"""Graph utilities for the finder app."""

from itertools import islice

from finder.models import Page

# Stay under SQLite's per-query parameter limit.
_CHUNK_SIZE = 500


def _batched(iterable, size):
    it = iter(iterable)
    while chunk := list(islice(it, size)):
        yield chunk


def _neighbors(frontier, *, forward):
    """Yield (source_id, neighbor_id) pairs one step out from `frontier`."""
    field, other = ("from_page_id", "to_page_id") if forward else ("to_page_id", "from_page_id")
    for chunk in _batched(frontier, _CHUNK_SIZE):
        qs = Page.links.through.objects.filter(**{f"{field}__in": chunk}).values_list(field, other)
        # .iterator() avoids buffering the whole result set for hub pages
        # with huge fan-out.
        yield from qs.iterator()


def shortest_path(start_id: int, end_id: int) -> list[int]:
    """Bidirectional BFS for the shortest wikilink path between two page ids.

    Returns the path as a list of page ids from start_id to end_id
    (inclusive), or an empty list if no path exists.
    """
    if start_id == end_id:
        return [start_id]

    # id -> id of the node one step closer to start_id (None at start_id)
    forward_parent = {start_id: None}
    # id -> id of the node one step closer to end_id (None at end_id)
    backward_parent = {end_id: None}
    forward_frontier = {start_id}
    backward_frontier = {end_id}

    meeting_node = None

    while forward_frontier and backward_frontier and meeting_node is None:
        if len(forward_frontier) <= len(backward_frontier):
            next_frontier = set()
            for src, dst in _neighbors(forward_frontier, forward=True):
                if dst not in forward_parent:
                    forward_parent[dst] = src
                    next_frontier.add(dst)
                if meeting_node is None and dst in backward_parent:
                    meeting_node = dst
            forward_frontier = next_frontier
        else:
            next_frontier = set()
            for dst, src in _neighbors(backward_frontier, forward=False):
                if src not in backward_parent:
                    backward_parent[src] = dst
                    next_frontier.add(src)
                if meeting_node is None and src in forward_parent:
                    meeting_node = src
            backward_frontier = next_frontier

    if meeting_node is None:
        return []

    path = []
    node = meeting_node
    while node is not None:
        path.append(node)
        node = forward_parent[node]
    path.reverse()

    node = backward_parent[meeting_node]
    while node is not None:
        path.append(node)
        node = backward_parent[node]

    return path
