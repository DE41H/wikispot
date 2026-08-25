from django.http import JsonResponse
from django.shortcuts import render

from finder.models import Page
from finder.utils import shortest_path

_SUGGESTION_LIMIT = 8


def autocomplete(request):
    """Title prefix search for the searchable dropdowns.

    Uses a case-sensitive startswith (GLOB on sqlite) rather than
    istartswith (LIKE) - LIKE can't use the page_title index on sqlite and
    falls back to a full table scan, GLOB does use it. The query is
    capitalized to match Wikipedia's title convention since most searches
    will be lowercase-typed.
    """
    q = request.GET.get("q", "").strip()
    if len(q) < 2:
        return JsonResponse({"results": []})

    q = q[0].upper() + q[1:]
    results = list(
        Page.objects.filter(page_title__startswith=q)
        .order_by("page_title")
        .values("page_id", "page_title")[:_SUGGESTION_LIMIT]
    )
    return JsonResponse({"results": results})


def search(request):
    from_id = request.GET.get("from_id")
    to_id = request.GET.get("to_id")
    from_title = request.GET.get("from", "").strip()
    to_title = request.GET.get("to", "").strip()

    context = {
        "from_title": from_title,
        "to_title": to_title,
        "from_id": from_id or "",
        "to_id": to_id or "",
    }

    if from_id and to_id:
        try:
            from_id, to_id = int(from_id), int(to_id)
        except ValueError:
            context["error"] = "Invalid page selection."
        else:
            pages_by_id = dict(
                Page.objects.filter(page_id__in=[from_id, to_id]).values_list(
                    "page_id", "page_title"
                )
            )
            if from_id not in pages_by_id:
                context["error"] = "The 'from' page no longer exists."
            elif to_id not in pages_by_id:
                context["error"] = "The 'to' page no longer exists."
            else:
                ids = shortest_path(from_id, to_id)
                if not ids:
                    context["error"] = "No path found between these pages."
                else:
                    titles_by_id = dict(
                        Page.objects.filter(page_id__in=ids).values_list(
                            "page_id", "page_title"
                        )
                    )
                    context["path"] = [titles_by_id[i] for i in ids]

    return render(request, "finder/search.html", context)
