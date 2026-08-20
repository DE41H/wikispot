from django.shortcuts import render

from finder.models import Page
from finder.utils import shortest_path


def _resolve(title: str) -> Page | None:
    """Resolve a user-typed title to a Page, tolerant of spaces vs underscores."""
    title = title.strip()
    if not title:
        return None
    return (
        Page.objects.filter(page_title__iexact=title).first()
        or Page.objects.filter(page_title__iexact=title.replace(" ", "_")).first()
    )


def search(request):
    from_title = request.GET.get("from", "").strip()
    to_title = request.GET.get("to", "").strip()

    context = {"from_title": from_title, "to_title": to_title}

    if from_title and to_title:
        from_page = _resolve(from_title)
        to_page = _resolve(to_title)

        if from_page is None:
            context["error"] = f'Couldn\'t find a page called "{from_title}".'
        elif to_page is None:
            context["error"] = f'Couldn\'t find a page called "{to_title}".'
        else:
            ids = shortest_path(from_page.page_id, to_page.page_id)
            if not ids:
                context["error"] = "No path found between these pages."
            else:
                titles_by_id = dict(
                    Page.objects.filter(page_id__in=ids).values_list("page_id", "page_title")
                )
                context["path"] = [titles_by_id[i] for i in ids]

    return render(request, "finder/search.html", context)
