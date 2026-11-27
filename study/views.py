from django.conf import settings
from django.db import DatabaseError, transaction
from django.shortcuts import render, redirect, get_object_or_404

from .forms import SourceForm
from .demo import DEMO_TITLE, DEMO_TEXT
from .models import Source, Flashcard
from .services import generate_cards, GenerationError


def home(request):
    mode = settings.TEACHME_MODE
    form = SourceForm(initial={
        "title": DEMO_TITLE,
        "text": DEMO_TEXT,
    })

    if request.method == "POST":
        form = SourceForm(request.POST)

        if form.is_valid():
            title = form.cleaned_data["title"]
            text = form.cleaned_data["text"]

            # Сначала полностью получаем и проверяем карточки.
            try:
                cards = generate_cards(text)

            except GenerationError as exc:
                form.add_error(None, str(exc))

            else:
                # Только после проверки начинаем сохранение.
                try:
                    with transaction.atomic():
                        source = Source.objects.create(
                            title=title,
                            text=text,
                            generation_mode=mode,
                        )

                        for position, card in enumerate(cards, 1):
                            Flashcard.objects.create(
                                source=source,
                                position=position,
                                question=card["question"],
                                answer=card["answer"],
                                source_quote=card["source_quote"],
                            )

                except DatabaseError:
                    form.add_error(
                        None,
                        "Не удалось сохранить конспект. Попробуйте ещё раз."
                    )

                else:
                    return redirect("source_detail", pk=source.pk)

    sources = Source.objects.order_by("-created_at", "-id")

    return render(request, "study/home.html", {
        "form": form,
        "mode": mode.upper(),
        "sources": sources,
    })


def source_detail(request, pk):
    source = get_object_or_404(Source, pk=pk)

    cards = source.cards.all()

    return render(request, "study/source_detail.html", {
        "source": source,
        "cards": cards,
    })